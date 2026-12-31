"""Dostawca DataCite: rekordy z DOI rejestrowanymi w DataCite, nie w CrossRef.

Przede wszystkim preprinty arXiv (każdy ma DOI ``10.48550/arXiv.<id>``), ale
też Zenodo, RepOD, Figshare, Dryad — zbiory danych, oprogramowanie, raporty.
Redaktor wpisuje DOI, identyfikator arXiv (``2401.12345``, ``2401.12345v2``,
stary format ``hep-th/9901001``, także z prefiksem ``arXiv:``) albo adres
``https://arxiv.org/abs/…``; identyfikator arXiv zamieniamy na DOI DataCite
(bez numeru wersji — DataCite rejestruje DOI pracy, nie wersji).

API: ``GET https://api.datacite.org/dois/<doi>`` (JSON:API, pola w
``data.attributes``). Adres serwera jest stały, więc zapytanie nie wymaga
strażnika SSRF jak dostawcy pobierający adresy podane przez użytkownika.
"""

import logging
import re
from urllib.parse import quote

import requests
from django.utils.translation import gettext as _

from bpp.util import bezpieczny_http
from bpp.util.bezpieczny_http import json_odpowiedzi
from import_common.normalization import (
    NiepoprawnyDOI,
    doi_do_zapytania,
    extract_doi_from_url,
)

from . import (
    DataProvider,
    FetchedPublication,
    dolacz_redaktorow,
    register_provider,
)
from .crossref import _extract_orcid, jest_licencja_cc

logger = logging.getLogger(__name__)

API_URL = "https://api.datacite.org/dois/"
FETCH_TIMEOUT = 15
ZRODLO = "DataCite"

PREFIKS_ARXIV = "10.48550"

#: Prefiksy DOI dużych repozytoriów rejestrujących w DataCite. Służą tylko do
#: podpowiedzi w komunikacie CrossRef („ten DOI jest w DataCite”), nie do
#: walidacji — DataCite przyjmuje każdy DOI.
PREFIKSY_DATACITE = {
    PREFIKS_ARXIV: "arXiv",
    "10.5281": "Zenodo",
    "10.6084": "Figshare",
    "10.18150": "RepOD",
    "10.5061": "Dryad",
}

# Nowy format arXiv (od 2007): RRMM.NNNN, od 2015 RRMM.NNNNN; opcjonalna wersja.
_ARXIV_NOWY = r"\d{4}\.\d{4,5}"
# Stary format: archiwum[.KLASA]/RRMMNNN, np. hep-th/9901001, math.GT/0309136.
_ARXIV_STARY = r"[a-z][a-z\-]*(?:\.[a-z]{2})?/\d{7}"
_ARXIV_ID_RE = re.compile(
    rf"^(?P<id>{_ARXIV_NOWY}|{_ARXIV_STARY})(?:v\d+)?$", re.IGNORECASE
)
_ARXIV_URL_RE = re.compile(
    rf"arxiv\.org/(?:abs|pdf|html)/(?P<id>{_ARXIV_NOWY}|{_ARXIV_STARY})"
    r"(?:v\d+)?(?:\.pdf)?/?(?:[?#].*)?$",
    re.IGNORECASE,
)
_WERSJA_W_DOI_ARXIV_RE = re.compile(r"v\d+$", re.IGNORECASE)

#: ``types.resourceTypeGeneral`` DataCite → typ ze słownika CrossRef, którym
#: posługuje się kreator (``Crossref_Mapper``). ``report`` nie ma odpowiednika
#: w ``Crossref_Mapper`` — tak jak dla BibTeX/DSpace charakter i rodzaj
#: rekordu wybiera wtedy redaktor.
TYPY_DATACITE = {
    "Preprint": "posted-content",
    "JournalArticle": "journal-article",
    "DataPaper": "journal-article",
    "Book": "book",
    "BookChapter": "book-chapter",
    "ConferencePaper": "proceedings-article",
    "ConferenceProceeding": "proceedings",
    "Dissertation": "dissertation",
    "Report": "report",
    "PeerReview": "peer-review",
}

#: Dla ``resourceTypeGeneral`` = ``Text`` decyduje opis ``resourceType``
#: (wolny tekst). Kolejność ma znaczenie — pierwsze trafienie wygrywa.
TYPY_TEXT = (
    ("preprint", "posted-content"),
    ("chapter", "book-chapter"),
    ("conference", "proceedings-article"),
    ("thesis", "dissertation"),
    ("dissertation", "dissertation"),
    ("report", "report"),
    ("book", "book"),
    ("article", "journal-article"),
)

#: Typy, które nie są publikacjami (zbiory danych, oprogramowanie, obrazy…).
#: BPP nie ma dla nich charakteru formalnego ani modelu; import jest możliwy,
#: ale z ostrzeżeniem — charakter wybiera redaktor (typ CrossRef ``other``).
TYPY_NIEPUBLIKACYJNE = {
    "Dataset": "zbiór danych",
    "Software": "oprogramowanie",
    "ComputationalNotebook": "notatnik obliczeniowy",
    "Model": "model",
    "Workflow": "przepływ pracy (workflow)",
    "Image": "obraz",
    "Audiovisual": "materiał audiowizualny",
    "Sound": "nagranie dźwiękowe",
    "Collection": "kolekcja",
    "PhysicalObject": "obiekt fizyczny",
    "Instrument": "instrument badawczy",
    "Service": "usługa",
    "InteractiveResource": "zasób interaktywny",
    "Event": "wydarzenie",
    "StudyRegistration": "rejestracja badania",
    "OutputManagementPlan": "plan zarządzania danymi",
}

#: Relacje wskazujące inną wersję tej samej pracy (np. wersję wydawniczą
#: preprintu arXiv: ``IsVersionOf`` → DOI artykułu w czasopiśmie).
RELACJE_WERSJI = {"IsVersionOf", "IsPreviousVersionOf", "IsIdenticalTo"}


def doi_z_arxiv(arxiv_id: str) -> str:
    """DOI DataCite dla identyfikatora arXiv (bez wersji, małe litery).

    Klasa tematyczna starego formatu (``math.GT/0309136``) nie należy do
    identyfikatora — kanoniczny jest ``math/0309136``.
    """
    arxiv_id = arxiv_id.lower()
    if "/" in arxiv_id:
        archiwum, numer = arxiv_id.split("/", 1)
        arxiv_id = f"{archiwum.split('.', 1)[0]}/{numer}"
    return f"{PREFIKS_ARXIV}/arxiv.{arxiv_id}"


def rozpoznaj_arxiv(tekst: str | None) -> str | None:
    """Identyfikator arXiv (bez wersji) z tekstu albo ``None``.

    Przyjmuje ``2401.12345``, ``2401.12345v2``, ``hep-th/9901001``, prefiks
    ``arXiv:`` oraz adresy ``https://arxiv.org/abs|pdf/…``.
    """
    if not tekst:
        return None
    tekst = tekst.strip()
    if tekst.lower().startswith("arxiv:"):
        tekst = tekst[len("arxiv:") :].strip()
    m = _ARXIV_ID_RE.match(tekst) or _ARXIV_URL_RE.search(tekst)
    return m.group("id") if m else None


def normalizuj_identyfikator(tekst: str | None) -> str | None:
    """DOI do zapytania DataCite albo ``None``, gdy tekst nie jest ani DOI,
    ani identyfikatorem arXiv."""
    arxiv_id = rozpoznaj_arxiv(tekst)
    if arxiv_id:
        return doi_z_arxiv(arxiv_id)
    doi = extract_doi_from_url(tekst)
    if not doi:
        return None
    if doi.startswith(f"{PREFIKS_ARXIV}/arxiv."):
        # DOI arXiv z doklejoną wersją (10.48550/arXiv.2401.12345v2) —
        # DataCite zna tylko DOI bez wersji.
        doi = _WERSJA_W_DOI_ARXIV_RE.sub("", doi)
    return doi


def repozytorium_datacite(doi: str | None) -> str | None:
    """Nazwa repozytorium DataCite po prefiksie DOI (``None`` = nieznany)."""
    if not doi:
        return None
    return PREFIKSY_DATACITE.get(doi.split("/", 1)[0])


def _prefiks(doi: str) -> str:
    return doi.split("/", 1)[0].lower()


def _tekst(wartosc) -> str:
    """Wartość tekstowa pola, które bywa napisem albo obiektem ``{"name": …}``
    (np. ``publisher`` przy ``?publisher=true``)."""
    if isinstance(wartosc, dict):
        wartosc = wartosc.get("name")
    return wartosc.strip() if isinstance(wartosc, str) else ""


def _tytul(attrs: dict) -> str:
    """Tytuł główny (wpis bez ``titleType``) z dołączonym podtytułem."""
    tytuly = [t for t in attrs.get("titles") or [] if isinstance(t, dict)]
    glowne = [_tekst(t.get("title")) for t in tytuly if not t.get("titleType")]
    podtytuly = [
        _tekst(t.get("title")) for t in tytuly if t.get("titleType") == "Subtitle"
    ]
    tytul = next((t for t in glowne if t), "")
    if not tytul:
        tytul = next((_tekst(t.get("title")) for t in tytuly if t.get("title")), "")
    podtytul = next((p for p in podtytuly if p), "")
    if podtytul and podtytul.lower() not in tytul.lower():
        tytul = f"{tytul}: {podtytul}" if tytul else podtytul
    return tytul


def _orcid(osoba: dict) -> str:
    for ident in osoba.get("nameIdentifiers") or []:
        if not isinstance(ident, dict):
            continue
        if (ident.get("nameIdentifierScheme") or "").upper() == "ORCID":
            return _extract_orcid(ident.get("nameIdentifier") or "")
    return ""


def _osoba(wpis: dict) -> dict | None:
    """Osoba DataCite → słownik dostawcy (``family``, ``given``, ``orcid``).

    Instytucje (``nameType`` = ``Organizational``) pomijamy — jak w CrossRef.
    Bez rozbitego imienia i nazwiska bierzemy ``name`` w postaci
    „Nazwisko, Imię”; nazwę bez przecinka uznajemy za osobę tylko wtedy,
    gdy DataCite wprost mówi ``Personal`` (inaczej to zwykle instytucja).
    """
    if not isinstance(wpis, dict):
        return None
    rodzaj = wpis.get("nameType")
    if rodzaj == "Organizational":
        return None
    family = _tekst(wpis.get("familyName"))
    given = _tekst(wpis.get("givenName"))
    if not family and not given:
        nazwa = _tekst(wpis.get("name"))
        if "," in nazwa:
            family, given = (c.strip() for c in nazwa.split(",", 1))
        elif rodzaj == "Personal" and nazwa:
            czesci = nazwa.rsplit(" ", 1)
            family = czesci[-1]
            given = czesci[0] if len(czesci) == 2 else ""
    if not family and not given:
        return None
    return {"family": family, "given": given, "orcid": _orcid(wpis)}


def _osoby(wpisy) -> list[dict]:
    return [o for o in (_osoba(w) for w in wpisy or []) if o]


def _typ_publikacji(attrs: dict, doi: str) -> tuple[str, str | None]:
    """(typ ze słownika CrossRef, nazwa typu niepublikacyjnego albo ``None``)."""
    typy = attrs.get("types") or {}
    ogolny = typy.get("resourceTypeGeneral") or ""
    if ogolny in TYPY_NIEPUBLIKACYJNE:
        return "other", TYPY_NIEPUBLIKACYJNE[ogolny]
    if _prefiks(doi) == PREFIKS_ARXIV:
        # arXiv: starsze rekordy mają ``Text``/``Article`` — to też preprinty.
        return "posted-content", None
    if ogolny in TYPY_DATACITE:
        return TYPY_DATACITE[ogolny], None
    if ogolny == "Text":
        opis = (typy.get("resourceType") or "").lower()
        for fragment, typ in TYPY_TEXT:
            if fragment in opis:
                return typ, None
    return "other", None


def _rok(attrs: dict) -> int | None:
    rok = attrs.get("publicationYear")
    try:
        return int(rok) if rok not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _streszczenie(attrs: dict) -> str | None:
    teksty = [
        _tekst(d.get("description"))
        for d in attrs.get("descriptions") or []
        if isinstance(d, dict) and d.get("descriptionType") == "Abstract"
    ]
    teksty = [t for t in teksty if t]
    return "\n\n".join(teksty) or None


def _slowa_kluczowe(attrs: dict) -> list[str]:
    """Słowa kluczowe bez klasyfikacji dziedzin OECD (FOS) i bez powtórzeń."""
    wynik = []
    for s in attrs.get("subjects") or []:
        if not isinstance(s, dict):
            continue
        slowo = _tekst(s.get("subject"))
        schemat = s.get("subjectScheme") or ""
        if not slowo or "FOS" in schemat or slowo.startswith("FOS:"):
            continue
        if slowo not in wynik:
            wynik.append(slowo)
    return wynik


def _licencja(attrs: dict) -> str | None:
    """Adres licencji: Creative Commons, a gdy jej nie ma — pierwszy adres
    http(s) (pomijamy np. ``info:eu-repo/semantics/openAccess``)."""
    adresy = [
        (r.get("rightsUri") or "").strip()
        for r in attrs.get("rightsList") or []
        if isinstance(r, dict)
    ]
    adresy = [a for a in adresy if a.lower().startswith(("http://", "https://"))]
    for adres in adresy:
        if jest_licencja_cc(adres):
            return adres
    return adresy[0] if adresy else None


def _powiazane(attrs: dict, relacje, typ="DOI") -> list[str]:
    wynik = []
    for r in attrs.get("relatedIdentifiers") or []:
        if not isinstance(r, dict):
            continue
        if r.get("relationType") not in relacje:
            continue
        if (r.get("relatedIdentifierType") or "").upper() != typ:
            continue
        wartosc = (r.get("relatedIdentifier") or "").strip()
        if typ == "DOI":
            wartosc = extract_doi_from_url(wartosc) or ""
        if wartosc and wartosc not in wynik:
            wynik.append(wartosc)
    return wynik


def _zrodlo(attrs: dict) -> dict:
    """Czasopismo/seria/książka nadrzędna: tytuł, tom, numer, strony, ISSN."""
    kontener = attrs.get("container") or {}
    if not isinstance(kontener, dict):
        kontener = {}
    pierwsza = _tekst(kontener.get("firstPage"))
    ostatnia = _tekst(kontener.get("lastPage"))
    strony = f"{pierwsza}-{ostatnia}" if pierwsza and ostatnia else pierwsza
    rodzaj_id = (kontener.get("identifierType") or "").upper()
    issn = kontener.get("identifier") if rodzaj_id == "ISSN" else None
    isbn = kontener.get("identifier") if rodzaj_id == "ISBN" else None
    nadrzedne = {"IsPublishedIn", "IsPartOf"}
    issn = issn or next(iter(_powiazane(attrs, nadrzedne, "ISSN")), None)
    isbn = isbn or next(iter(_powiazane(attrs, nadrzedne, "ISBN")), None)
    return {
        "source_title": _tekst(kontener.get("title")) or None,
        "volume": _tekst(kontener.get("volume")) or None,
        "issue": _tekst(kontener.get("issue")) or None,
        "pages": strony or None,
        "issn": issn,
        "isbn": isbn,
    }


def _extra(attrs: dict, doi: str, typ: str, niepublikacyjny: str | None) -> dict:
    """Dodatkowe dane i uwagi dla redaktora (``uwagi_dostawcy``)."""
    extra = {}
    uwagi = []

    for ident in attrs.get("identifiers") or []:
        if isinstance(ident, dict) and ident.get("identifierType") == "arXiv":
            extra["arxiv_id"] = ident.get("identifier")
            break

    # Wersja wydawnicza: inny DOI tej samej pracy. DOI z tym samym prefiksem
    # pomijamy — w Zenodo ``IsVersionOf`` wskazuje „wszystkie wersje” tego
    # samego rekordu (concept DOI), a nie publikację w czasopiśmie.
    wersje = [
        w
        for w in _powiazane(attrs, RELACJE_WERSJI)
        if w != doi and _prefiks(w) != _prefiks(doi)
    ]
    if wersje:
        extra["wersje_wydawnicze"] = wersje
        uwagi.append(
            "Ta praca ma też wersję wydawniczą (DOI: "
            + ", ".join(wersje)
            + "). Jeśli uczelnia wykazuje wersję opublikowaną w czasopiśmie "
            "lub książce, zaimportuj ją ze źródła CrossRef zamiast preprintu."
        )

    uzupelnia = [w for w in _powiazane(attrs, {"IsSupplementTo"}) if w != doi]
    if uzupelnia:
        extra["uzupelnia"] = uzupelnia
        uwagi.append(
            "Ten zasób uzupełnia publikację (DOI: " + ", ".join(uzupelnia) + ")."
        )

    if typ in ("book-chapter", "proceedings-article"):
        nadrzedne = _powiazane(attrs, {"IsPartOf", "IsPublishedIn"})
        if nadrzedne:
            # FD#638: DOI pracy nadrzędnej podpowiada wydawnictwo nadrzędne.
            extra["doi_nadrzednego"] = nadrzedne[0]

    if niepublikacyjny:
        uwagi.append(
            f"DataCite opisuje ten rekord jako „{niepublikacyjny}”, a nie "
            "publikację. BPP nie ma dla takich zasobów osobnego charakteru "
            "formalnego — jeśli mimo to chcesz go zarejestrować, wybierz "
            "charakter ręcznie (np. „Dokument elektroniczny” albo „inne”). "
            "Zasób tego typu nie jest publikacją w rozumieniu ewaluacji."
        )

    if uwagi:
        extra["uwagi_dostawcy"] = uwagi
    return extra


def publikacja_z_danych_datacite(dane: dict) -> FetchedPublication | None:
    """Zamień odpowiedź DataCite (cały dokument JSON:API) na dane importera.

    ``raw_data`` to cała odpowiedź (klucz ``data``) — celowo nie same
    ``attributes``, żeby heurystyka „czy to rekord CrossRef” w kroku
    weryfikacji (klucze ``DOI``/``type``) się nie myliła.
    """
    rekord = dane.get("data") if isinstance(dane, dict) else None
    attrs = rekord.get("attributes") if isinstance(rekord, dict) else None
    if not isinstance(attrs, dict):
        return None

    doi = (attrs.get("doi") or rekord.get("id") or "").lower() or None
    title = _tytul(attrs)
    if not title:
        return None

    typ, niepublikacyjny = _typ_publikacji(attrs, doi or "")
    redaktorzy = [
        c
        for c in attrs.get("contributors") or []
        if isinstance(c, dict) and c.get("contributorType") == "Editor"
    ]
    authors = dolacz_redaktorow(_osoby(attrs.get("creators")), _osoby(redaktorzy), typ)
    zrodlo = _zrodlo(attrs)

    return FetchedPublication(
        raw_data=dane,
        title=title,
        doi=doi,
        year=_rok(attrs),
        authors=authors,
        source_title=zrodlo["source_title"],
        issn=zrodlo["issn"],
        isbn=zrodlo["isbn"],
        publisher=_tekst(attrs.get("publisher")) or None,
        publication_type=typ,
        language=_tekst(attrs.get("language")) or None,
        abstract=_streszczenie(attrs),
        volume=zrodlo["volume"],
        issue=zrodlo["issue"],
        pages=zrodlo["pages"],
        url=_tekst(attrs.get("url")) or None,
        license_url=_licencja(attrs),
        keywords=_slowa_kluczowe(attrs),
        extra=_extra(attrs, doi or "", typ, niepublikacyjny),
    )


def _pobierz_z_datacite(doi: str, timeout) -> dict | None:
    """Odpowiedź DataCite dla DOI albo ``None`` (HTTP 404 — nieznany DOI).

    Inne błędy HTTP i sieci podnoszą ``requests.RequestException``.
    """
    try:
        doi = doi_do_zapytania(doi)
    except NiepoprawnyDOI:
        # DOI, który wyszedłby poza ``/dois/`` (``..``) albo zmienił
        # zapytanie — traktujemy jak nieznany.
        return None
    resp = bezpieczny_http.get(
        API_URL + quote(doi, safe="/"),
        headers={
            "Accept": "application/vnd.api+json",
            "User-Agent": "BPP-Importer/1.0",
        },
        timeout=timeout,
    )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return json_odpowiedzi(resp)


@register_provider
class DataCiteProvider(DataProvider):
    timeout = FETCH_TIMEOUT

    @property
    def name(self) -> str:
        return ZRODLO

    @property
    def choice_label(self) -> str:
        return _("DataCite — preprinty arXiv, Zenodo, RepOD (DOI lub numer arXiv)")

    @property
    def identifier_label(self) -> str:
        return _("DOI albo identyfikator arXiv")

    @property
    def icon(self) -> str:
        return "fi-archive"

    @property
    def input_placeholder(self) -> str:
        return _("2401.12345 lub https://arxiv.org/abs/2401.12345 lub 10.5281/zenodo.…")

    @property
    def input_help_text(self) -> str:
        return _(
            "DOI zarejestrowany w DataCite (arXiv, Zenodo, RepOD, Figshare…) "
            "albo identyfikator arXiv: 2401.12345, 2401.12345v2, "
            "hep-th/9901001, arXiv:2401.12345 lub adres https://arxiv.org/abs/…"
        )

    @property
    def landing_caption(self) -> str:
        return _(
            "Preprinty arXiv i rekordy repozytoriów (Zenodo, RepOD) po DOI "
            "z bazy DataCite."
        )

    def validate_identifier(self, identifier: str) -> str | None:
        return normalizuj_identyfikator(identifier)

    def identifier_error(self, identifier: str) -> str | None:
        return _(
            "„%(identyfikator)s” nie wygląda ani na numer DOI, "
            "ani na identyfikator arXiv. Wklej DOI w postaci 10.xxxx/…, "
            "identyfikator arXiv (np. 2401.12345) albo adres "
            "https://arxiv.org/abs/…"
        ) % {"identyfikator": (identifier or "").strip()[:100]}

    def fetch(self, identifier: str) -> FetchedPublication | None:
        doi = normalizuj_identyfikator(identifier)
        if doi is None:
            self.komunikat_braku = self.identifier_error(identifier)
            return None

        try:
            dane = _pobierz_z_datacite(doi, self.timeout)
        except requests.RequestException as e:
            # Także ``requests.JSONDecodeError`` (odpowiedź, która nie jest
            # JSON-em) — dziedziczy po ``RequestException``.
            from ..bledy_polaczenia import zglos_blad_polaczenia

            self.komunikat_braku = zglos_blad_polaczenia(ZRODLO, e, doi=doi)
            return None

        if dane is None:
            self.nieznany_identyfikator = True
            self.komunikat_braku = self._komunikat_nieznany(identifier, doi)
            return None

        wynik = publikacja_z_danych_datacite(dane)
        if wynik is None:
            logger.warning("DataCite: rekord %s bez tytułu albo atrybutów", doi)
            self.komunikat_braku = (
                f"DataCite zwrócił dla DOI „{doi[:120]}” rekord bez tytułu — "
                "nie da się go zaimportować."
            )
        return wynik

    @staticmethod
    def _komunikat_nieznany(identifier: str, doi: str) -> str:
        arxiv_id = rozpoznaj_arxiv(identifier)
        if arxiv_id:
            return (
                f"DataCite nie zna pracy arXiv „{arxiv_id[:60]}” (DOI {doi[:80]}). "
                "Sprawdź numer — świeżo zgłoszona praca dostaje DOI dopiero "
                "po ogłoszeniu w arXiv."
            )
        return (
            f"DataCite nie zna numeru DOI „{doi[:120]}”. Sprawdź, czy jest "
            "wpisany w całości. DOI artykułów z czasopism i książek zwykle "
            "rejestruje CrossRef — wtedy wybierz źródło CrossRef."
        )
