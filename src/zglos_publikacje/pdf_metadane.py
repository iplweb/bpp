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

* działa tylko dla zalogowanego użytkownika, który ma prawo do formularza
  zgłoszeń (``UczelniaSettingRequiredMixin``) — anonim, nawet gdy uczelnia
  przyjmuje zgłoszenia bez logowania, wypełnia formularz ręcznie,
* ma limit odczytów na sesję i limit rozmiaru pliku (jak pole ``pliki``).

``PdfStartView`` obsługuje zgłoszenie zaczęte od pliku PDF (pierwszy ekran
kreatora dla zalogowanego, gdy GROBID jest włączony): odczytuje plik,
zachowuje go jako załącznik i rozpoznaje rodzaj publikacji i formę dostępu
(``rozpoznanie``) do pokazania na ekranie „Sprawdź dane”.
"""

import logging
import time
from types import SimpleNamespace

from django.http import JsonResponse
from django.utils.translation import gettext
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
logger_czasow = logging.getLogger("odczyt_pdf")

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
        return _blad(gettext("Odczyt danych z PDF nie jest włączony."), status=404)

    # Odczyt PDF obciąża GROBID-a i odpytuje CrossRef/PBN — tylko dla
    # zalogowanych, także gdy uczelnia przyjmuje zgłoszenia od anonimów.
    if not request.user.is_authenticated:
        return _blad(gettext("Odczyt danych z PDF jest dostępny po zalogowaniu."), 403)

    if request.session.get(KLUCZ_LICZNIKA, 0) >= LIMIT_ODCZYTOW_NA_SESJE:
        return _blad(
            gettext("Przekroczono limit odczytów plików PDF. Uzupełnij dane ręcznie."),
            status=429,
        )
    return None


def _blad_pliku(plik, dane):
    if plik is None:
        return _blad(gettext("Nie przesłano pliku."))
    if plik.size > MAX_ROZMIAR_PLIKU:
        return _blad(
            gettext("Plik jest za duży (maks. %(mb)s MB).")
            % {"mb": MAX_ROZMIAR_PLIKU // (1024 * 1024)}
        )
    if not wyglada_na_pdf(dane):
        return _blad(
            gettext("Plik „%(plik)s” nie jest plikiem PDF.") % {"plik": plik.name}
        )
    return None


def _polacz_po_doi(publikacja, uczelnia):
    """Uzupełnij ``publikacja`` (dane z pliku) po DOI z PBN i CrossRef.

    Zwraca ``(tytuł z innego źródła, znalezione wpisy)``. Logika łączenia
    jest wspólna z importerem: z PBN i CrossRef bierzemy tylko to, czego
    w pliku nie było (tytułu ``polacz_zrodla`` nie przenosi — gdy GROBID go
    nie odczytał, bierzemy tytuł ze znalezionego źródła).
    """
    from importer_publikacji.providers.pdf import NAZWA
    from importer_publikacji.zrodla import STAN_ZNALEZIONO, polacz_zrodla

    if not publikacja.doi:
        return "", []

    # ``polacz_zrodla`` pracuje na sesji importu; potrzebuje z niej tylko
    # dostawcy, uczelni (klient PBN) i słownika na odpowiednik w PBN.
    sesja = SimpleNamespace(
        pk=None, provider_name=NAZWA, uczelnia=uczelnia, matched_data={}
    )
    znalezione = [
        w for w in polacz_zrodla(sesja, publikacja) if w["stan"] == STAN_ZNALEZIONO
    ]
    tytul = next((w["tytul"] for w in znalezione if w.get("tytul")), "")
    return tytul, znalezione


def _uzupelnij_po_doi(meta, nazwa_pliku, uczelnia):
    """Dane z pliku uzupełnione po DOI z PBN i CrossRef.

    Zwraca ``(publikacja, tytuł z innego źródła, nazwy źródeł)``.
    """
    from importer_publikacji.providers.pdf import publikacja_z_metadanych_pdf

    publikacja = publikacja_z_metadanych_pdf(meta, nazwa_pliku)
    tytul, znalezione = _polacz_po_doi(publikacja, uczelnia)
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
        start = time.monotonic()
        publikacja, tytul, zrodla = _uzupelnij_po_doi(meta, plik.name, uczelnia)
        czas_zrodel = time.monotonic() - start
        pozycje = pozycje_autorow(publikacja.authors, uczelnia)
        _zapamietaj_autorow(request, pozycje)
        autorzy_bpp = Autor.objects.in_bulk(
            [p["autor"] for p in pozycje if "autor" in p]
        )
        logger_czasow.info(
            "Zgłoś publikację: %s — CrossRef/PBN %.2f s (%s), dopasowanie "
            "autorów %.2f s (%d z %d)",
            plik.name,
            czas_zrodel,
            ", ".join(zrodla) or "brak",
            time.monotonic() - start - czas_zrodel,
            len(autorzy_bpp),
            len(publikacja.authors),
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


# --- Zgłoszenie zaczęte od pliku PDF ------------------------------------------


def _nazwy_autorow_bpp(pozycje) -> list[str]:
    autorzy_bpp = Autor.objects.in_bulk([p["autor"] for p in pozycje if "autor" in p])
    return [
        str(autorzy_bpp[p["autor"]]) for p in pozycje if p.get("autor") in autorzy_bpp
    ]


def odczytaj_prace(meta, nazwa_pliku, uczelnia) -> tuple[dict, list]:
    """Dane pracy z pliku do zgłoszenia zaczętego od PDF.

    Zwraca ``(dane do extra_data kreatora, pozycje autorów z pliku)``.
    Gdy w pliku nie ma DOI, szukamy go po tytule (``rozpoznanie``); po DOI
    dane uzupełniają PBN i CrossRef, a ich typ pracy i licencja podpowiadają
    rodzaj publikacji i formę dostępu.
    """
    from importer_publikacji.providers.pdf import publikacja_z_metadanych_pdf

    from .rozpoznanie import Rozpoznanie, doi_po_tytule, rozpoznaj

    dane = {"plik": nazwa_pliku, "odczytano": False}
    if meta is None or meta.pusty:
        dane.update(pola={}, rozpoznanie=Rozpoznanie().jako_slownik())
        return dane, []

    publikacja = publikacja_z_metadanych_pdf(meta, nazwa_pliku)
    # Typ pracy przyjmujemy tylko z CrossRef/PBN; podpowiedź z samego pliku
    # (czasopismo, ISSN, ISBN) liczy ``rozpoznaj``.
    publikacja.publication_type = None

    doi_skad = "plik" if publikacja.doi else ""
    if not publikacja.doi:
        znaleziony = doi_po_tytule(
            publikacja.title,
            publikacja.year,
            [o.get("family") or "" for o in publikacja.authors],
        )
        if znaleziony:
            publikacja.doi, doi_skad = znaleziony

    tytul, znalezione = _polacz_po_doi(publikacja, uczelnia)
    typ_zrodlo = next(
        (w["zrodlo"] for w in znalezione if "publication_type" in w["klucze"]), ""
    )
    pozycje = pozycje_autorow(publikacja.authors, uczelnia)

    dane.update(
        odczytano=True,
        pola=_pola_formularza(publikacja, tytul),
        tytul_zrodla=(publikacja.source_title or "")[:MAX_DLUGOSC_WYD_NADRZEDNEGO],
        doi=normalize_doi(publikacja.doi) if publikacja.doi else "",
        doi_skad=doi_skad,
        zrodla=[w["zrodlo"] for w in znalezione],
        autorzy=[_nazwa_osoby(o) for o in publikacja.authors],
        autorzy_bpp=_nazwy_autorow_bpp(pozycje),
        rozpoznanie=rozpoznaj(publikacja, typ_zrodlo).jako_slownik(),
    )
    return dane, pozycje


def _zapisz_plik_startowy(request, plik, dane_pliku, dane_pracy, pozycje) -> None:
    """Zachowaj plik jako załącznik zgłoszenia i zapamiętaj dane z pliku
    w danych bieżącego przebiegu kreatora (zaczętego ekranem „Masz plik
    PDF?”).

    Plik trafia do katalogu tymczasowego kreatora i na listę plików
    (``PLIKI_EXTRA_KEY``) z oznaczeniem ``z_pdf`` — tak jak pliki z kroku
    „Dane”, więc przy wysłaniu zgłoszenia staje się załącznikiem, przy każdej
    formie dostępu.
    """
    from django.core.files.base import ContentFile
    from django.core.files.storage import FileSystemStorage

    from .storage import zglos_tmp_dir

    klucz = _klucz_kreatora()
    stan = request.session[klucz]
    extra = dict(stan.get("extra_data") or {})
    magazyn = FileSystemStorage(location=zglos_tmp_dir())
    # Drugi plik wskazany na tym samym ekranie zastępuje pierwszy.
    for info in extra.get(const.PLIKI_EXTRA_KEY) or []:
        try:
            magazyn.delete(info["tmp_name"])
        except FileNotFoundError:
            pass  # Już usunięty — nie problem
    tmp_name = magazyn.save(plik.name, ContentFile(dane_pliku))
    extra[const.PLIKI_EXTRA_KEY] = [
        {
            "tmp_name": tmp_name,
            "name": plik.name,
            "content_type": "application/pdf",
            "size": len(dane_pliku),
            "z_pdf": True,
        }
    ]
    extra[const.PDF_AUTORZY_KEY] = pozycje
    extra[const.PDF_START_KEY] = dane_pracy
    stan["extra_data"] = extra
    request.session[klucz] = stan


class PdfStartView(UczelniaSettingRequiredMixin, View):
    """Pierwszy ekran kreatora zalogowanego zgłaszającego: plik PDF pracy.

    Odczytuje plik (GROBID, potem PBN/CrossRef), zachowuje go jako
    załącznik zgłoszenia i zwraca adres ekranu „Sprawdź dane” kreatora.
    Te same ograniczenia co ``PdfMetadaneView`` (zalogowani, limit odczytów
    na sesję, rozmiar pliku), a do tego limit zgłoszeń na godzinę — gdy jest
    wyczerpany, pliku nie zapisujemy.
    """

    uczelnia_attr = "pokazuj_formularz_zglaszania_publikacji"
    http_method_names = ["post"]

    def post(self, request):
        from django.urls import reverse

        from .limity import KOMUNIKAT_LIMIT_ZGLOSZEN, limit_wyczerpany

        odmowa = _odmowa_dostepu(request)
        if odmowa is not None:
            return odmowa
        if not isinstance(request.session.get(_klucz_kreatora()), dict):
            return _blad(
                gettext(
                    "Formularz zgłoszenia wygasł — odśwież stronę i wskaż plik "
                    "ponownie."
                ),
                status=409,
            )
        if limit_wyczerpany(request):
            return _blad(KOMUNIKAT_LIMIT_ZGLOSZEN, status=429)

        plik = request.FILES.get("plik")
        dane = plik.read(MAX_ROZMIAR_PLIKU + 1) if plik is not None else b""
        blad = _blad_pliku(plik, dane)
        if blad is not None:
            return blad

        request.session[KLUCZ_LICZNIKA] = request.session.get(KLUCZ_LICZNIKA, 0) + 1

        try:
            meta = metadane_z_pdf(dane, plik.name)
        except GrobidError as e:
            return _blad(
                gettext(
                    "%(blad)s Spróbuj ponownie za chwilę albo wypełnij "
                    "zgłoszenie ręcznie."
                )
                % {"blad": e},
                status=502,
            )

        uczelnia = Uczelnia.objects.get_for_request(request)
        dane_pracy, pozycje = odczytaj_prace(meta, plik.name, uczelnia)
        _zapisz_plik_startowy(request, plik, dane, dane_pracy, pozycje)
        return JsonResponse(
            {
                "ok": True,
                "dalej": reverse("zglos_publikacje:nowe_zgloszenie") + "?z_pdf=1",
            }
        )
