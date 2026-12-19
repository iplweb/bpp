"""Rozpoznanie rodzaju pracy i formy dostępu dla zgłoszenia zaczętego od PDF.

Zgłoszenie zaczęte od pliku PDF (``pdf_metadane.PdfStartView``) pokazuje
rodzaj publikacji i formę dostępu już zaznaczone — ale zawsze do
potwierdzenia przez zgłaszającego, nigdy ustawione po cichu. Źródła, od
najpewniejszego:

1. typ pracy z CrossRef albo PBN (po DOI z pliku albo po DOI znalezionym
   po tytule) — ``rodzaj_z_typu``,
2. podpowiedź z samego pliku: czasopismo/ISSN → artykuł; sam ISBN →
   książka albo rozdział (nierozstrzygnięte, nic nie zaznaczamy),
3. nic — zgłaszający wybiera kafelek jak w zwykłym kreatorze.

Licencja Creative Commons (z CrossRef/PBN) podpowiada otwarty dostęp.

Gdy w pliku nie ma DOI, ``doi_po_tytule`` szuka go po tytule: najpierw
w kopii danych PBN w bazie BPP, potem w CrossRef (``query.bibliographic``:
tytuł i nazwiska — nigdy plik). Przyjmujemy tylko pewne trafienie: ten sam
tytuł po normalizacji, ten sam rok i jeden numer DOI.
"""

import logging
from dataclasses import asdict, dataclass, field

import requests
from django.utils.translation import gettext

from import_common.normalization import normalize_doi

logger = logging.getLogger(__name__)

ARTYKUL = "ARTYKUL"
MONOGRAFIA = "MONOGRAFIA"
ROZDZIAL = "ROZDZIAL"
POZOSTALE = "POZOSTALE"

#: Typ pracy w CrossRef (PBN mapuje swoje typy na te same nazwy —
#: ``importer_publikacji.providers.pbn.PBN_TYPE_MAP``) → kafelek kroku
#: „Rodzaj”. ``proceedings-article`` rozstrzyga ``rodzaj_z_typu``.
RODZAJ_Z_TYPU = {
    "journal-article": ARTYKUL,
    "book": MONOGRAFIA,
    "monograph": MONOGRAFIA,
    "edited-book": MONOGRAFIA,
    "reference-book": MONOGRAFIA,
    "book-set": MONOGRAFIA,
    "book-series": MONOGRAFIA,
    "proceedings": MONOGRAFIA,
    "book-chapter": ROZDZIAL,
    "book-section": ROZDZIAL,
    "book-part": ROZDZIAL,
    "reference-entry": ROZDZIAL,
    "dissertation": POZOSTALE,
    "posted-content": POZOSTALE,
    "report": POZOSTALE,
    "report-component": POZOSTALE,
    "dataset": POZOSTALE,
    "standard": POZOSTALE,
    "peer-review": POZOSTALE,
    "other": POZOSTALE,
}

MATERIAL_KONFERENCYJNY = "proceedings-article"

#: Adres wyszukiwarki CrossRef (REST API ``/works``).
CROSSREF_WORKS_URL = "https://api.crossref.org/works"
#: Ile wyników CrossRef przeglądamy przy szukaniu po tytule.
CROSSREF_WIERSZY = 5


def rodzaj_z_typu(typ, *, issn=None, isbn=None) -> str | None:
    """Kafelek kroku „Rodzaj” dla typu pracy z CrossRef/PBN.

    Materiał konferencyjny (``proceedings-article``) w tomie z ISBN to
    rozdział, w serii wydawniczej z samym ISSN — artykuł; bez obu nie
    zgadujemy.
    """
    if not typ:
        return None
    if typ == MATERIAL_KONFERENCYJNY:
        if isbn:
            return ROZDZIAL
        if issn:
            return ARTYKUL
        return None
    return RODZAJ_Z_TYPU.get(typ)


def forma_z_licencji(adres_licencji) -> str | None:
    """Licencja Creative Commons → otwarty dostęp. Inna licencja albo jej
    brak niczego nie przesądza (``None``)."""
    from importer_publikacji.providers.crossref import jest_licencja_cc

    return "OTWARTY" if jest_licencja_cc(adres_licencji) else None


@dataclass
class Rozpoznanie:
    #: Kafelek zaznaczony na start (``None`` = nic nie zaznaczamy).
    rodzaj: str | None = None
    #: Skąd wiemy — pokazywane zgłaszającemu przy kafelkach.
    rodzaj_powod: str = ""
    #: Kafelki pasujące do pliku, gdy nie da się wybrać jednego.
    rodzaje_pasujace: list[str] = field(default_factory=list)
    forma: str | None = None
    forma_powod: str = ""

    def jako_slownik(self) -> dict:
        return asdict(self)


def rozpoznaj(publikacja, typ_zrodlo="") -> Rozpoznanie:
    """Rodzaj i forma dostępu dla danych pracy (``FetchedPublication``).

    ``publikacja.publication_type`` ma tu pochodzić wyłącznie z CrossRef/PBN
    (``typ_zrodlo`` — nazwa źródła); zgadywanie z pliku robi ta funkcja
    sama, z czasopisma, ISSN i ISBN.
    """
    wynik = Rozpoznanie()
    issn = publikacja.issn or publikacja.e_issn
    isbn = publikacja.isbn or getattr(publikacja, "e_isbn", None)

    rodzaj = rodzaj_z_typu(publikacja.publication_type, issn=issn, isbn=isbn)
    if rodzaj:
        wynik.rodzaj = rodzaj
        wynik.rodzaj_powod = gettext("typ pracy w %(zrodlo)s: %(typ)s") % {
            "zrodlo": typ_zrodlo or "CrossRef",
            "typ": publikacja.publication_type,
        }
    elif (publikacja.source_title or issn) and not isbn:
        wynik.rodzaj = ARTYKUL
        wynik.rodzaj_powod = (
            gettext("w pliku jest czasopismo „%(tytul)s”")
            % {"tytul": publikacja.source_title}
            if publikacja.source_title
            else gettext("w pliku jest numer ISSN %(issn)s") % {"issn": issn}
        )
    elif isbn:
        wynik.rodzaje_pasujace = [MONOGRAFIA, ROZDZIAL]
        wynik.rodzaj_powod = gettext(
            "w pliku jest numer ISBN %(isbn)s — to książka albo rozdział w książce"
        ) % {"isbn": isbn}

    forma = forma_z_licencji(publikacja.license_url)
    if forma:
        wynik.forma = forma
        wynik.forma_powod = gettext("licencja Creative Commons (%(url)s)") % {
            "url": publikacja.license_url
        }
    return wynik


# --- DOI po tytule ------------------------------------------------------------


def _klucz_tytulu(tytul) -> str:
    from importer_publikacji.zrodla import _uproszczony_tytul

    return _uproszczony_tytul(tytul)


def _doi_z_kopii_pbn(tytul, rok) -> str | None:
    """DOI pracy o tym samym tytule i roku z kopii danych PBN w bazie BPP."""
    from pbn_api.models import Publication

    klucz = _klucz_tytulu(tytul)
    poczatek = " ".join(tytul.split())[:15]
    if not klucz or not poczatek:
        return None
    kandydaci = (
        Publication.objects.filter(year=rok, title__istartswith=poczatek)
        .exclude(doi="")
        .values_list("title", "doi")[:50]
    )
    numery = {
        normalize_doi(doi)
        for tytul_pbn, doi in kandydaci
        if _klucz_tytulu(tytul_pbn) == klucz and normalize_doi(doi)
    }
    return numery.pop() if len(numery) == 1 else None


def _szukaj_w_crossref(tytul, nazwiska) -> list[dict]:
    """Wyniki wyszukiwania CrossRef dla tytułu i nazwisk autorów.

    Osobna funkcja, żeby testy mogły podstawić odpowiedź bez sieci.
    """
    from bpp.util import bezpieczny_http
    from importer_publikacji.zrodla import timeout_drugiego_zrodla

    # Tytuł i nazwiska pochodzą z przesłanego PDF-a — przycinamy.
    zapytanie = " ".join([tytul[:500], *(n[:100] for n in nazwiska[:5])])
    odp = bezpieczny_http.get(
        CROSSREF_WORKS_URL,
        params={
            "query.bibliographic": zapytanie,
            "rows": CROSSREF_WIERSZY,
            "select": "DOI,title,subtitle,issued,published,"
            "published-print,published-online",
        },
        headers={"User-Agent": "BPP (https://github.com/iplweb/bpp)"},
        timeout=timeout_drugiego_zrodla(),
    )
    odp.raise_for_status()
    dane = bezpieczny_http.json_odpowiedzi(odp)
    if not isinstance(dane, dict):
        return []
    return (dane.get("message") or {}).get("items") or []


def _tytuly_crossref(wpis) -> list[str]:
    tytul = ". ".join(t for t in wpis.get("title") or [] if t)
    podtytul = ". ".join(t for t in wpis.get("subtitle") or [] if t)
    return [tytul, f"{tytul}. {podtytul}"] if podtytul else [tytul]


def _doi_z_crossref(tytul, rok, nazwiska) -> str | None:
    from importer_publikacji.providers.crossref import _rok_publikacji

    try:
        wyniki = _szukaj_w_crossref(tytul, nazwiska)
    except (requests.RequestException, ValueError) as e:
        logger.warning("CrossRef: błąd wyszukiwania po tytule: %s", e)
        return None

    klucz = _klucz_tytulu(tytul)
    numery = {
        normalize_doi(wpis.get("DOI") or "")
        for wpis in wyniki
        if isinstance(wpis, dict)
        and _rok_publikacji(wpis) == rok
        and any(_klucz_tytulu(t) == klucz for t in _tytuly_crossref(wpis))
    }
    numery.discard(None)
    return numery.pop() if len(numery) == 1 else None


def doi_po_tytule(tytul, rok, nazwiska) -> tuple[str, str] | None:
    """``(DOI, skąd)`` dla pracy bez DOI w pliku albo ``None``.

    Bez tytułu albo roku nie szukamy — nie byłoby czym potwierdzić trafienia.
    """
    if not tytul or not rok or not _klucz_tytulu(tytul):
        return None
    doi = _doi_z_kopii_pbn(tytul, rok)
    if doi:
        return doi, "PBN"
    doi = _doi_z_crossref(tytul, rok, [n for n in nazwiska if n])
    if doi:
        return doi, "CrossRef"
    return None
