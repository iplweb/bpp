"""Uzupełnianie formularza zgłoszenia danymi z pliku PDF (GROBID).

Krok „Dane o publikacji” wysyła tu PDF upuszczony na okno albo wybrany
w polu „Pliki PDF”; odpowiedź (JSON) to wartości pól formularza. Sam plik
trafia do zgłoszenia zwykłą drogą — polem ``pliki`` kreatora — ten widok
niczego nie zapisuje.

To publiczny endpoint, który obciąża GROBID-a, dlatego:

* działa tylko dla użytkownika, który ma prawo do formularza zgłoszeń
  (``UczelniaSettingRequiredMixin``) i — gdy anonimowi rozwiązują captchę —
  przeszedł krok 0 kreatora w tej sesji,
* ma limit odczytów na sesję i limit rozmiaru pliku (jak pole ``pliki``).
"""

import logging

from django.conf import settings
from django.http import JsonResponse
from django.views import View

from bpp.models import Uczelnia
from bpp.views.mixins import UczelniaSettingRequiredMixin
from import_common.grobid import (
    GrobidError,
    grobid_dostepny,
    metadane_z_pdf,
    wyglada_na_pdf,
)
from import_common.normalization import normalize_doi

from .validators import MAX_ROZMIAR_PLIKU

logger = logging.getLogger(__name__)

#: Ile plików jedna sesja przeglądarki może dać do odczytu.
LIMIT_ODCZYTOW_NA_SESJE = 20
KLUCZ_LICZNIKA = "zglos_publikacje_pdf_odczyty"

MAX_DLUGOSC_TYTULU = 300


def _blad(komunikat, status=400):
    return JsonResponse({"ok": False, "blad": komunikat}, status=status)


def _krok_0_zaliczony(request) -> bool:
    from formtools.wizard.views import normalize_name

    from .views import ZGLOS_CAPTCHA_OK_KEY, Zgloszenie_PublikacjiWizard

    # Klucz sesji jak w formtools: SessionStorage "wizard_<prefix>", gdzie
    # prefix to ``get_prefix`` kreatora = znormalizowana nazwa klasy.
    prefix = normalize_name(Zgloszenie_PublikacjiWizard.__name__)
    dane = request.session.get(f"wizard_{prefix}") or {}
    return bool((dane.get("extra_data") or {}).get(ZGLOS_CAPTCHA_OK_KEY))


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


def _pola_formularza(meta) -> dict:
    """Wartości pól kroku „Dane o publikacji” (nazwy bez prefiksu kreatora)."""
    pola = {}
    if meta.title:
        pola["tytul_oryginalny"] = meta.title[:MAX_DLUGOSC_TYTULU]
    if meta.year:
        pola["rok"] = meta.year
    doi = normalize_doi(meta.doi) if meta.doi else None
    if doi:
        pola["strona_www"] = f"https://doi.org/{doi}"
    return pola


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

        return JsonResponse(
            {
                "ok": True,
                "pola": _pola_formularza(meta),
                "autorzy": [f"{o.given} {o.family}".strip() for o in meta.authors],
            }
        )
