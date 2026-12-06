"""Uzupełnianie formularza zgłoszenia danymi z pliku PDF (GROBID).

Krok „Dane o publikacji” wysyła tu PDF upuszczony na okno albo wybrany
w polu „Pliki PDF”; odpowiedź (JSON) to wartości pól formularza. Sam plik
trafia do zgłoszenia zwykłą drogą — polem ``pliki`` kreatora — ten widok
go nie zapisuje.

Gdy w pliku jest DOI, dane uzupełniamy z PBN i CrossRef tą samą drogą, co
importer publikacji (``importer_publikacji.zrodla.polacz_zrodla``) — na
zewnątrz idzie wyłącznie DOI, nigdy plik. Listę autorów z pliku
(``pdf_autorzy``: autorzy uczelni rozpoznani w BPP i autorzy spoza BPP,
w kolejności z pliku) zapamiętujemy w danych kreatora; krok „Autorzy”
wpisze ich na start.

To publiczny endpoint, który obciąża GROBID-a, dlatego:

* działa tylko dla użytkownika, który ma prawo do formularza zgłoszeń
  (``UczelniaSettingRequiredMixin``) i — gdy anonimowi rozwiązują captchę —
  przeszedł krok 0 kreatora w tej sesji,
* ma limit odczytów na sesję i limit rozmiaru pliku (jak pole ``pliki``).
"""

import logging
from types import SimpleNamespace

from django.conf import settings
from django.http import JsonResponse
from django.views import View

from bpp.models import Autor, Uczelnia
from bpp.views.mixins import UczelniaSettingRequiredMixin
from import_common.grobid import (
    GrobidError,
    grobid_dostepny,
    metadane_z_pdf,
    wyglada_na_pdf,
)
from import_common.normalization import normalize_doi

from . import const
from .pdf_autorzy import pozycje_autorow
from .validators import MAX_ROZMIAR_PLIKU

logger = logging.getLogger(__name__)

#: Ile plików jedna sesja przeglądarki może dać do odczytu.
LIMIT_ODCZYTOW_NA_SESJE = 20
KLUCZ_LICZNIKA = "zglos_publikacje_pdf_odczyty"

MAX_DLUGOSC_TYTULU = 300
MAX_DLUGOSC_WYD_NADRZEDNEGO = 512


def _blad(komunikat, status=400):
    return JsonResponse({"ok": False, "blad": komunikat}, status=status)


def _klucz_kreatora() -> str:
    from formtools.wizard.views import normalize_name

    from .views import Zgloszenie_PublikacjiWizard

    # Klucz sesji jak w formtools: SessionStorage "wizard_<prefix>", gdzie
    # prefix to ``get_prefix`` kreatora = znormalizowana nazwa klasy.
    return f"wizard_{normalize_name(Zgloszenie_PublikacjiWizard.__name__)}"


def _dane_kreatora(request) -> dict:
    return request.session.get(_klucz_kreatora()) or {}


def _krok_0_zaliczony(request) -> bool:
    from .views import ZGLOS_CAPTCHA_OK_KEY

    dane = _dane_kreatora(request)
    return bool((dane.get("extra_data") or {}).get(ZGLOS_CAPTCHA_OK_KEY))


def _rodzaj_z_kreatora(request) -> str | None:
    """Rodzaj pracy wybrany w kroku 0 (``ROZDZIAL``, ``ARTYKUL``…)."""
    krok_0 = (_dane_kreatora(request).get("step_data") or {}).get("0") or {}
    wartosci = krok_0.get("0-rodzaj") or []
    return wartosci[0] if wartosci else None


def _zapamietaj_autorow(request, pozycje) -> None:
    """Zapisz autorów z pliku (``pdf_autorzy.pozycje_autorow``) w danych
    bieżącego przebiegu kreatora.

    Dane kreatora zeruje każde rozpoczęcie zgłoszenia od nowa, więc autorzy
    z pliku nie przejdą do następnego zgłoszenia. Bez rozpoczętego kreatora
    nie ma gdzie ich zapisać — wtedy nic nie robimy.
    """
    klucz = _klucz_kreatora()
    dane = request.session.get(klucz)
    if not isinstance(dane, dict):
        return
    extra = dict(dane.get("extra_data") or {})
    extra[const.PDF_AUTORZY_KEY] = pozycje
    dane["extra_data"] = extra
    request.session[klucz] = dane


def _odmowa_dostepu(request):
    """Odpowiedź z błędem, gdy ten użytkownik nie może teraz czytać PDF-ów."""
    if not grobid_dostepny():
        return _blad("Odczyt danych z PDF nie jest włączony.", status=404)

    uczelnia = Uczelnia.objects.get_for_request(request)
    anonim = not request.user.is_authenticated
    if uczelnia and uczelnia.wymagaj_logowania_zglos_publikacje and anonim:
        return _blad("Zaloguj się, aby zgłosić publikację.", status=403)

    if settings.ZGLOS_CAPTCHA_ENABLED and anonim and not _krok_0_zaliczony(request):
        return _blad("Najpierw przejdź pierwszy krok formularza.", status=403)

    if request.session.get(KLUCZ_LICZNIKA, 0) >= LIMIT_ODCZYTOW_NA_SESJE:
        return _blad(
            "Przekroczono limit odczytów plików PDF. Uzupełnij dane ręcznie.",
            status=429,
        )
    return None


def _blad_pliku(plik, dane):
    if plik is None:
        return _blad("Nie przesłano pliku.")
    if plik.size > MAX_ROZMIAR_PLIKU:
        return _blad(
            f"Plik jest za duży (maks. {MAX_ROZMIAR_PLIKU // (1024 * 1024)} MB)."
        )
    if not wyglada_na_pdf(dane):
        return _blad(f"Plik „{plik.name}” nie jest plikiem PDF.")
    return None


def _uzupelnij_po_doi(meta, nazwa_pliku, uczelnia):
    """Dane z pliku uzupełnione po DOI z PBN i CrossRef.

    Zwraca ``(publikacja, tytuł z innego źródła, nazwy źródeł)``. Logika
    łączenia jest wspólna z importerem: z PBN i CrossRef bierzemy tylko to,
    czego w pliku nie było (tytułu ``polacz_zrodla`` nie przenosi — gdy
    GROBID go nie odczytał, bierzemy tytuł ze znalezionego źródła).
    """
    from importer_publikacji.providers.pdf import (
        NAZWA,
        publikacja_z_metadanych_pdf,
    )
    from importer_publikacji.zrodla import STAN_ZNALEZIONO, polacz_zrodla

    publikacja = publikacja_z_metadanych_pdf(meta, nazwa_pliku)
    if not publikacja.doi:
        return publikacja, "", []

    # ``polacz_zrodla`` pracuje na sesji importu; potrzebuje z niej tylko
    # dostawcy, uczelni (klient PBN) i słownika na odpowiednik w PBN.
    sesja = SimpleNamespace(
        pk=None, provider_name=NAZWA, uczelnia=uczelnia, matched_data={}
    )
    znalezione = [
        w for w in polacz_zrodla(sesja, publikacja) if w["stan"] == STAN_ZNALEZIONO
    ]
    tytul = next((w["tytul"] for w in znalezione if w.get("tytul")), "")
    return publikacja, tytul, [w["zrodlo"] for w in znalezione]


def _pola_formularza(publikacja, tytul_zapasowy="", rodzaj=None) -> dict:
    """Wartości pól kroku „Dane o publikacji” (nazwy bez prefiksu kreatora)."""
    pola = {}
    tytul = publikacja.title or tytul_zapasowy
    if tytul:
        pola["tytul_oryginalny"] = tytul[:MAX_DLUGOSC_TYTULU]
    if publikacja.year:
        pola["rok"] = publikacja.year
    doi = normalize_doi(publikacja.doi) if publikacja.doi else None
    if doi:
        pola["strona_www"] = f"https://doi.org/{doi}"
    # Przy rozdziale źródłem jest książka — jej tytuł trafia do pola
    # „Wydawnictwo nadrzędne (wpisz ręcznie)”. Przy innych rodzajach to
    # czasopismo, dla którego formularz nie ma pola.
    if rodzaj == "ROZDZIAL" and publikacja.source_title:
        pola["wydawnictwo_nadrzedne_tekst"] = publikacja.source_title[
            :MAX_DLUGOSC_WYD_NADRZEDNEGO
        ]
    return pola


def _nazwa_osoby(osoba) -> str:
    return f"{osoba.get('given') or ''} {osoba.get('family') or ''}".strip()


class PdfMetadaneView(UczelniaSettingRequiredMixin, View):
    uczelnia_attr = "pokazuj_formularz_zglaszania_publikacji"
    http_method_names = ["post"]

    def post(self, request):
        odmowa = _odmowa_dostepu(request)
        if odmowa is not None:
            return odmowa

        plik = request.FILES.get("plik")
        # Rozmiar sprawdza _blad_pliku przed użyciem danych; czytamy najwyżej
        # limit + 1 bajt, żeby za duży plik nie lądował cały w pamięci.
        dane = plik.read(MAX_ROZMIAR_PLIKU + 1) if plik is not None else b""
        blad = _blad_pliku(plik, dane)
        if blad is not None:
            return blad

        request.session[KLUCZ_LICZNIKA] = request.session.get(KLUCZ_LICZNIKA, 0) + 1

        try:
            meta = metadane_z_pdf(dane, plik.name)
        except GrobidError as e:
            return _blad(str(e), status=502)

        if meta is None:
            return JsonResponse({"ok": True, "pola": {}, "autorzy": []})

        uczelnia = Uczelnia.objects.get_for_request(request)
        publikacja, tytul, zrodla = _uzupelnij_po_doi(meta, plik.name, uczelnia)
        pozycje = pozycje_autorow(publikacja.authors, uczelnia)
        _zapamietaj_autorow(request, pozycje)
        autorzy_bpp = Autor.objects.in_bulk(
            [p["autor"] for p in pozycje if "autor" in p]
        )

        return JsonResponse(
            {
                "ok": True,
                "pola": _pola_formularza(
                    publikacja, tytul, _rodzaj_z_kreatora(request)
                ),
                "autorzy": [_nazwa_osoby(o) for o in publikacja.authors],
                "autorzy_bpp": [
                    str(autorzy_bpp[p["autor"]])
                    for p in pozycje
                    if p.get("autor") in autorzy_bpp
                ],
                "autorzy_spoza_bpp": [
                    f"{p['imiona']} {p['nazwisko']}".strip()
                    for p in pozycje
                    if "autor" not in p
                ],
                "zrodla": zrodla,
            }
        )
