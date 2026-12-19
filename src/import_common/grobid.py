"""Klient GROBID — metadane publikacji z pliku PDF.

GROBID (https://github.com/kermitt2/grobid, licencja Apache 2.0) to usługa
HTTP, która z PDF-a pracy naukowej wyciąga nagłówek: tytuł, autorów, DOI,
czasopismo, rok, streszczenie, słowa kluczowe. W BPP jest opcjonalnym
kontenerem obok appservera (profil ``grobid`` w docker-compose/bpp-deploy);
adres podaje ``DJANGO_BPP_GROBID_URL``. Brak adresu = funkcja wyłączona:
importer nie pokazuje dostawcy „Plik PDF”, a formularz zgłoszeń nie
proponuje uzupełniania danych z PDF.

Używamy wyłącznie ``/api/processHeaderDocument`` bez konsolidacji po stronie
GROBID-a (``consolidateHeader=0``) — dociągnięciem danych z CrossRef po DOI
zajmuje się już importer (łączenie źródeł, FD#512), z własnym cache.
"""

import logging
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import requests
from django.conf import settings
from django.utils.translation import gettext

from bpp.util import bezpieczny_http

logger = logging.getLogger(__name__)
#: Czasy odczytu PDF — wspólny logger z importerem i „Zgłoś publikację”.
logger_czasow = logging.getLogger("odczyt_pdf")

TEI = "{http://www.tei-c.org/ns/1.0}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"

#: Pierwsze bajty każdego pliku PDF (dopuszczamy śmieci przed nagłówkiem,
#: jak czytniki PDF — szukamy w pierwszym kilobajcie).
SYGNATURA_PDF = b"%PDF-"


class GrobidError(Exception):
    """GROBID nie przetworzył pliku. Komunikat nadaje się dla użytkownika."""


def grobid_url() -> str | None:
    url = getattr(settings, "GROBID_URL", None)
    return url.rstrip("/") if url else None


def grobid_dostepny() -> bool:
    """Czy GROBID jest skonfigurowany (nie: czy w tej chwili odpowiada)."""
    return bool(grobid_url())


def wyglada_na_pdf(poczatek: bytes) -> bool:
    return SYGNATURA_PDF in poczatek[:1024]


@dataclass
class OsobaPdf:
    family: str
    given: str = ""
    orcid: str = ""
    afiliacje: list[str] = field(default_factory=list)

    def jako_slownik(self) -> dict:
        """Format autora dostawców importera (patrz ``FetchedPublication``)."""
        ret = {"family": self.family, "given": self.given, "orcid": self.orcid}
        if self.afiliacje:
            ret["affiliation"] = "; ".join(self.afiliacje)
        return ret


@dataclass
class MetadanePdf:
    title: str = ""
    authors: list[OsobaPdf] = field(default_factory=list)
    doi: str | None = None
    year: int | None = None
    source_title: str | None = None
    source_abbreviation: str | None = None
    issn: str | None = None
    e_issn: str | None = None
    isbn: str | None = None
    publisher: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    abstract: str | None = None
    keywords: list[str] = field(default_factory=list)
    language: str | None = None

    @property
    def pusty(self) -> bool:
        return not (self.title or self.doi or self.authors)


def _tekst(el) -> str:
    if el is None:
        return ""
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def _osoba(author) -> OsobaPdf | None:
    pers = author.find(f"{TEI}persName")
    if pers is None:
        return None
    family = _tekst(pers.find(f"{TEI}surname"))
    given = " ".join(
        t for t in (_tekst(f) for f in pers.findall(f"{TEI}forename")) if t
    )
    if not family:
        return None
    orcid = ""
    for idno in author.findall(f"{TEI}idno"):
        if (idno.get("type") or "").upper() == "ORCID":
            orcid = _tekst(idno)
    afiliacje = []
    for aff in author.findall(f"{TEI}affiliation"):
        nazwy = [_tekst(o) for o in aff.findall(f"{TEI}orgName")]
        nazwa = ", ".join(n for n in nazwy if n)
        if nazwa and nazwa not in afiliacje:
            afiliacje.append(nazwa)
    return OsobaPdf(family=family, given=given, orcid=orcid, afiliacje=afiliacje)


def _rok(when: str | None) -> int | None:
    m = re.match(r"(\d{4})", when or "")
    return int(m.group(1)) if m else None


def _strony(imprint) -> str | None:
    for scope in imprint.findall(f"{TEI}biblScope"):
        if scope.get("unit") != "page":
            continue
        od, do = scope.get("from"), scope.get("to")
        if od and do:
            return f"{od}-{do}"
        return od or _tekst(scope) or None
    return None


def _zakres(imprint, unit) -> str | None:
    for scope in imprint.findall(f"{TEI}biblScope"):
        if scope.get("unit") == unit:
            return _tekst(scope) or None
    return None


#: Typ ``<idno>`` w TEI → pole :class:`MetadanePdf` (pierwsza wartość wygrywa).
_POLA_IDNO = {"DOI": "doi", "ISSN": "issn", "EISSN": "e_issn", "ISBN": "isbn"}


def _data(el) -> int | None:
    date = el.find(f"{TEI}date") if el is not None else None
    if date is None:
        return None
    return _rok(date.get("when")) or _rok(_tekst(date))


def _analytic(wynik: MetadanePdf, analytic) -> None:
    # GROBID łączy ikonki ORCID z nazwiskami po położeniu na stronie
    # i potrafi dać ORCID sąsiada także osobie bez ORCID-u (BPP-3V,
    # grobidOrg/grobid#1695). Jeden ORCID = jedna osoba: zostaje przy
    # pierwszej, z kolejnych go usuwamy.
    widziane = set()
    for author in analytic.findall(f"{TEI}author"):
        osoba = _osoba(author)
        if osoba is None:
            continue
        klucz = osoba.orcid.upper()
        if klucz in widziane:
            osoba.orcid = ""
        elif klucz:
            widziane.add(klucz)
        wynik.authors.append(osoba)
    if not wynik.title:
        wynik.title = _tekst(analytic.find(f"{TEI}title"))


def _identyfikatory(wynik: MetadanePdf, bibl) -> None:
    for idno in bibl.iter(f"{TEI}idno"):
        pole = _POLA_IDNO.get((idno.get("type") or "").upper())
        wartosc = _tekst(idno)
        if pole and wartosc and not getattr(wynik, pole):
            setattr(wynik, pole, wartosc)


def _monogr(wynik: MetadanePdf, monogr) -> None:
    for title in monogr.findall(f"{TEI}title"):
        if title.get("type") == "abbrev":
            wynik.source_abbreviation = _tekst(title) or None
        elif not wynik.source_title:
            wynik.source_title = _tekst(title) or None
    imprint = monogr.find(f"{TEI}imprint")
    if imprint is None:
        return
    wynik.publisher = _tekst(imprint.find(f"{TEI}publisher")) or None
    wynik.volume = _zakres(imprint, "volume")
    wynik.issue = _zakres(imprint, "issue")
    wynik.pages = _strony(imprint)
    wynik.year = _data(imprint)


def _bibl(wynik: MetadanePdf, bibl) -> None:
    analytic = bibl.find(f"{TEI}analytic")
    if analytic is not None:
        _analytic(wynik, analytic)
    _identyfikatory(wynik, bibl)
    monogr = bibl.find(f"{TEI}monogr")
    if monogr is not None:
        _monogr(wynik, monogr)


def _publication_stmt(wynik: MetadanePdf, stmt) -> None:
    if not wynik.publisher:
        wynik.publisher = _tekst(stmt.find(f"{TEI}publisher")) or None
    if wynik.year is None:
        wynik.year = _data(stmt)


def _profile(wynik: MetadanePdf, profile) -> None:
    akapity = [_tekst(p) for p in profile.findall(f"{TEI}abstract//{TEI}p")]
    abstract = "\n\n".join(a for a in akapity if a)
    if not abstract:
        abstract = _tekst(profile.find(f"{TEI}abstract"))
    wynik.abstract = abstract or None
    wynik.keywords = [
        t for t in (_tekst(term) for term in profile.iter(f"{TEI}term")) if t
    ]


def parsuj_tei(xml: str | bytes) -> MetadanePdf:
    """Zamień nagłówek TEI z GROBID-a na :class:`MetadanePdf`."""
    try:
        # TEI z GROBID-a nie używa DTD ani encji; odrzucamy je przed
        # parserem (XXE, „billion laughs”) — treść pochodzi z pliku
        # przesłanego przez użytkownika.
        bezpieczny_http.odrzuc_dtd(xml)
    except ValueError as e:
        raise GrobidError(gettext("GROBID zwrócił nieczytelną odpowiedź.")) from e
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise GrobidError(gettext("GROBID zwrócił nieczytelną odpowiedź.")) from e

    wynik = MetadanePdf()
    header = root.find(f"{TEI}teiHeader")
    if header is None:
        return wynik

    wynik.language = header.get(XML_LANG) or None
    wynik.title = _tekst(header.find(f"{TEI}fileDesc/{TEI}titleStmt/{TEI}title"))

    for sciezka, funkcja in (
        (f"{TEI}fileDesc/{TEI}sourceDesc/{TEI}biblStruct", _bibl),
        (f"{TEI}fileDesc/{TEI}publicationStmt", _publication_stmt),
        (f"{TEI}profileDesc", _profile),
    ):
        el = header.find(sciezka)
        if el is not None:
            funkcja(wynik, el)

    return wynik


def _bezpieczna_nazwa_pliku(nazwa: str) -> str:
    """Nazwa pliku do nagłówka ``Content-Disposition`` zapytania do GROBID-a:
    bez ścieżki, cudzysłowów, znaków sterujących i spoza ASCII, najwyżej
    100 znaków. GROBID-owi nazwa nie jest potrzebna do niczego poza logiem."""
    nazwa = (nazwa or "").replace("\\", "/").rsplit("/", 1)[-1]
    nazwa = "".join(
        z for z in nazwa if z.isascii() and z.isprintable() and z not in "\"';"
    ).strip()[:100]
    return nazwa or "plik.pdf"


def metadane_z_pdf(dane: bytes, nazwa: str = "plik.pdf") -> MetadanePdf | None:
    """Wyślij PDF do GROBID-a; ``None``, gdy nie rozpoznał żadnego nagłówka.

    :raises GrobidError: GROBID nie skonfigurowany, nie odpowiada albo zwrócił
        błąd — komunikat wyjątku można pokazać użytkownikowi.
    """
    url = grobid_url()
    if not url:
        raise GrobidError(
            gettext("Odczyt danych z PDF nie jest włączony na tym serwerze.")
        )

    nazwa = _bezpieczna_nazwa_pliku(nazwa)
    start = time.monotonic()
    try:
        # GROBID to usługa w sieci wewnętrznej z adresu w ustawieniach, więc
        # bez wymogu publicznego adresu — ale bez proxy ze środowiska, bez
        # automatycznych przekierowań i z limitem rozmiaru odpowiedzi.
        res = bezpieczny_http.post(
            f"{url}/api/processHeaderDocument",
            files={"input": (nazwa, dane, "application/pdf")},
            data={"consolidateHeader": "0"},
            headers={"Accept": "application/xml"},
            timeout=settings.GROBID_TIMEOUT,
            deadline=settings.GROBID_TIMEOUT + 10,
            tylko_publiczne=False,
        )
    except requests.Timeout as e:
        logger_czasow.warning(
            "GROBID: %s (%d kB) — brak odpowiedzi po %.1f s",
            nazwa,
            len(dane) // 1024,
            time.monotonic() - start,
        )
        raise GrobidError(
            gettext("Usługa odczytu PDF (GROBID) nie odpowiedziała na czas.")
        ) from e
    except requests.ConnectionError as e:
        logger.warning("GROBID niedostępny pod %s: %s", url, e)
        raise GrobidError(
            gettext("Usługa odczytu PDF (GROBID) jest niedostępna. Spróbuj później.")
        ) from e
    except requests.RequestException as e:
        # Za duża odpowiedź albo adres GROBID-a odrzucony przez walidację.
        logger.warning("GROBID pod %s: odrzucona odpowiedź: %s", url, e)
        raise GrobidError(
            gettext("Usługa odczytu PDF (GROBID) zwróciła nieprawidłową odpowiedź.")
        ) from e

    logger_czasow.info(
        "GROBID: %s (%d kB) — HTTP %s w %.2f s",
        nazwa,
        len(dane) // 1024,
        res.status_code,
        time.monotonic() - start,
    )

    # 204: GROBID przetworzył plik, ale nie znalazł nagłówka pracy.
    if res.status_code == 204:
        return None
    # 503: wszystkie wątki GROBID-a zajęte — zalecane ponowienie.
    if res.status_code == 503:
        raise GrobidError(
            gettext(
                "Usługa odczytu PDF (GROBID) jest w tej chwili zajęta. "
                "Spróbuj ponownie za chwilę."
            )
        )
    if res.status_code != 200:
        logger.warning("GROBID zwrócił HTTP %s: %s", res.status_code, res.text[:500])
        raise GrobidError(
            gettext(
                "Usługa odczytu PDF (GROBID) zwróciła błąd (HTTP %(kod)s). "
                "Plik może być uszkodzony albo zabezpieczony."
            )
            % {"kod": res.status_code}
        )

    wynik = parsuj_tei(res.content)
    return None if wynik.pusty else wynik
