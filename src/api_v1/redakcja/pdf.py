"""Analiza PDF-a przez GROBID (``POST redakcja/pdf/``) — bez zapisu.

Asystent AI (narzędzie MCP ``analizuj_pdf`` z bpp-mcp) wysyła PDF pracy,
a dostaje metadane odczytane przez GROBID-a w nazwach pól redakcji
(``tytul_oryginalny``, ``tom``, ``nr_zeszytu``…) oraz — opcjonalnie — od
razu wynik dopasowania autorów, źródła i duplikatów (jak ``dopasuj/``).
Dzięki temu nie przepisuje danych z PDF-a „na oko” i nie robi drugiego
wywołania przed ``utworz_prace``.

Działa tylko na instalacjach z GROBID-em (``DJANGO_BPP_GROBID_URL``).
"""

from django.conf import settings

from import_common.grobid import (
    GrobidError,
    MetadanePdf,
    grobid_dostepny,
    metadane_z_pdf,
    wyglada_na_pdf,
)

from . import dopasowanie
from .operacje import MAKS_ROZMIAR_PLIKU

BRAK_GROBIDA = (
    "Odczyt danych z PDF (GROBID) nie jest włączony na tym serwerze BPP — "
    "przepisz metadane z treści PDF-a samodzielnie."
)


class BladAnalizy(Exception):
    """Pliku nie da się przeanalizować.

    ``komunikat`` to stały tekst dla użytkownika (i asystenta AI): mówi, co
    poprawić — „to nie PDF”, „GROBID zajęty, spróbuj za chwilę”. Nie zawiera
    adresów ani szczegółów technicznych; te idą tylko do logów (grobid.py).
    """

    def __init__(self, komunikat: str):
        super().__init__(komunikat)
        self.komunikat = komunikat


def _autor(osoba) -> dict:
    wynik = {"nazwisko": osoba.family, "imiona": osoba.given}
    if osoba.orcid:
        wynik["orcid"] = osoba.orcid
    if osoba.afiliacje:
        wynik["afiliacje"] = osoba.afiliacje
    return wynik


def _bez_pustych(slownik: dict) -> dict:
    return {k: v for k, v in slownik.items() if v not in (None, "", [])}


def jako_dane_redakcji(m: MetadanePdf) -> dict:
    """Metadane GROBID-a w nazwach pól redakcji; puste pola pominięte."""
    return {
        "dane": _bez_pustych(
            {
                "tytul_oryginalny": m.title,
                "rok": m.year,
                "doi": m.doi,
                "isbn": m.isbn,
                "wydawca_opis": m.publisher,
                "tom": m.volume,
                "nr_zeszytu": m.issue,
                "strony": m.pages,
                "slowa_kluczowe": m.keywords,
            }
        ),
        "autorzy": [_autor(o) for o in m.authors],
        "zrodlo": _bez_pustych(
            {
                "tytul": m.source_title,
                "skrot": m.source_abbreviation,
                "issn": m.issn,
                "e_issn": m.e_issn,
            }
        ),
        "streszczenie": m.abstract,
        "jezyk": m.language,
    }


def _dopasowanie(wynik: dict) -> dict:
    tresc = {"autorzy": wynik["autorzy"]}
    if wynik["zrodlo"].get("tytul") or wynik["zrodlo"].get("issn"):
        tresc["zrodlo"] = wynik["zrodlo"]
    dane = wynik["dane"]
    if dane.get("tytul_oryginalny") and dane.get("rok"):
        tresc["praca"] = {
            "tytul": dane["tytul_oryginalny"],
            "rok": dane["rok"],
            "doi": dane.get("doi"),
            "isbn": dane.get("isbn"),
        }
    return dopasowanie.dopasuj(tresc)


def analizuj(bajty: bytes, nazwa: str, *, dopasuj: bool) -> dict:
    """Odczytaj PDF GROBID-em; :class:`BladAnalizy` z komunikatem dla modelu."""
    if not grobid_dostepny():
        raise BladAnalizy(BRAK_GROBIDA)
    if not bajty:
        raise BladAnalizy("Plik jest pusty.")
    maks = getattr(settings, "REDAKCJA_MAKS_ROZMIAR_PLIKU", MAKS_ROZMIAR_PLIKU)
    if len(bajty) > maks:
        raise BladAnalizy(f"Plik jest za duży — limit to {maks // (1024 * 1024)} MB.")
    if not wyglada_na_pdf(bajty):
        raise BladAnalizy("To nie jest plik PDF.")
    try:
        metadane = metadane_z_pdf(bajty, nazwa)
    except GrobidError as e:
        # Komunikaty GrobidError to stałe teksty dla użytkownika (kontrakt
        # klasy w import_common/grobid.py); szczegóły są tylko w logach.
        raise BladAnalizy(e.args[0]) from e

    if metadane is None:
        return {
            "rozpoznano": False,
            "ostrzezenia": [
                "GROBID nie rozpoznał w tym PDF-ie nagłówka pracy (tytułu, "
                "autorów, DOI) — to może być skan bez warstwy tekstowej albo "
                "dokument innego rodzaju. Odczytaj dane z treści PDF-a."
            ],
        }

    wynik = {"rozpoznano": True, **jako_dane_redakcji(metadane)}
    wynik["ostrzezenia"] = [
        "Dane odczytał automat (GROBID) — porównaj je z PDF-em przed zapisem. "
        "GROBID nie rozpoznaje typu pracy ani charakteru formalnego; język "
        "podaje jako kod (np. „en”) — dobierz wartość ze slownik(...)."
    ]
    if dopasuj:
        wynik["dopasowanie"] = _dopasowanie(wynik)
    return wynik
