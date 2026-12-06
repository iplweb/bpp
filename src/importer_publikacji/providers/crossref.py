from urllib.parse import urlsplit

from crossref_bpp.models import CrossrefAPICache
from import_common.normalization import normalize_doi

from . import (
    DataProvider,
    FetchedPublication,
    dolacz_redaktorow,
    register_provider,
)

CC_HOST = "creativecommons.org"


def _wybierz_licencje(licencje) -> str | None:
    """Adres licencji: Creative Commons, a gdy jej nie ma — pierwszy podany.

    Wydawcy podają w CrossRef także warunki eksploracji tekstu (TDM), często
    przed właściwą licencją pracy."""
    adresy = [lic["URL"] for lic in licencje if lic.get("URL")]
    for adres in adresy:
        if (urlsplit(adres).hostname or "").removeprefix("www.") == CC_HOST:
            return adres
    return adresy[0] if adresy else None


@register_provider
class CrossRefProvider(DataProvider):
    #: Timeout zapytania do CrossRef; ``None`` = domyślny z ustawień. Łączenie
    #: źródeł (FD#512) ustawia tu krótszy — CrossRef jest wtedy dodatkiem.
    timeout = None

    @property
    def name(self) -> str:
        return "CrossRef"

    @property
    def choice_label(self) -> str:
        return "CrossRef — wyszukiwanie po numerze DOI"

    @property
    def identifier_label(self) -> str:
        return "Identyfikator DOI"

    @property
    def icon(self) -> str:
        return "fi-link"

    @property
    def landing_caption(self) -> str:
        return "Pobierz metadane po numerze DOI z bazy CrossRef."

    def validate_identifier(self, identifier: str) -> str | None:
        return normalize_doi(identifier)

    def fetch(self, identifier: str) -> FetchedPublication | None:
        doi = self.validate_identifier(identifier)
        if doi is None:
            self.komunikat_braku = (
                f"„{identifier.strip()[:100]}” nie wygląda na numer DOI. "
                "Wklej DOI w postaci 10.xxxx/… albo adres https://doi.org/…"
            )
            return None

        if self.timeout is None:
            data = CrossrefAPICache.objects.get_by_doi(doi)
        else:
            data = CrossrefAPICache.objects.get_by_doi(doi, timeout=self.timeout)
        if data is None:
            self.komunikat_braku = (
                f"CrossRef nie zna numeru DOI „{doi[:120]}”. Sprawdź, czy jest "
                "wpisany w całości — często brakuje ostatniego znaku."
            )
            return None

        return publikacja_z_danych_crossref(data)


def publikacja_z_danych_crossref(data: dict) -> FetchedPublication:
    """Zamień rekord CrossRef (``message``) na dane importera.

    Wydzielone z ``CrossRefProvider.fetch``: wzbogacanie rekordu (FD#517)
    konwertuje dane już pobrane, bez ponownego pytania CrossRef."""
    title = data.get("title", [])
    if isinstance(title, list):
        title = ". ".join(title) if title else ""

    # Redaktorzy (CrossRef ``editor``) idą do kroku „Autorzy" z rolą
    # „redaktor" — ale tylko dla książek/monografii; w rozdziale
    # ``editor`` to redaktorzy książki nadrzędnej (FD#619).
    authors = dolacz_redaktorow(
        _parse_persons(data.get("author", [])),
        _parse_persons(data.get("editor", [])),
        data.get("type"),
    )

    container_title = data.get("container-title", [])
    source_title = container_title[0] if container_title else None

    short_container = data.get("short-container-title", [])
    source_abbr = short_container[0] if short_container else None

    issn, e_issn = _extract_issn(data)
    isbn, e_isbn = _extract_isbn(data)

    year = data.get("published", {}).get("date-parts", [[None]])[0][0]

    license_url = _wybierz_licencje(data.get("license", []))

    extra = _build_extra(data, title)

    return FetchedPublication(
        raw_data=data,
        title=title,
        doi=data.get("DOI"),
        year=year,
        authors=authors,
        source_title=source_title,
        source_abbreviation=source_abbr,
        issn=issn,
        e_issn=e_issn,
        isbn=isbn,
        e_isbn=e_isbn,
        publisher=data.get("publisher"),
        publication_type=data.get("type"),
        language=data.get("language"),
        abstract=data.get("abstract"),
        volume=data.get("volume"),
        issue=data.get("issue"),
        pages=data.get("page"),
        url=(data.get("resource", {}).get("primary", {}).get("URL")),
        license_url=license_url,
        keywords=data.get("subject", []),
        extra=extra,
    )


def _parse_persons(persons: list) -> list[dict]:
    """Zamień listę osób CrossRef (``author``/``editor``) na format dostawcy."""
    result = []
    for person in persons or []:
        family = person.get("family", "")
        given = person.get("given", "")
        # CrossRef czasami zwraca instytucje jako "autorów" — wtedy
        # ma tylko klucz "name" bez "family"/"given". Pomijamy takie
        # wpisy, bo nie sa to osoby (np. "Katedra Ekonomiki..." w
        # DOI 10.17306/j.afw.2021.4.23 jako pierwszy autor).
        if not family and not given:
            continue
        result.append(
            {
                "family": family,
                "given": given,
                "orcid": _extract_orcid(person.get("ORCID", "")),
            }
        )
    return result


def _build_extra(data: dict, title: str) -> dict:
    """Zbuduj slownik z dodatkowymi polami z danych CrossRef."""
    extra = {}

    article_number = data.get("article-number")
    if article_number:
        extra["article_number"] = article_number

    original_title = data.get("original-title", [])
    if isinstance(original_title, list) and original_title:
        original_title = ". ".join(original_title)
    elif isinstance(original_title, list):
        original_title = None
    if original_title and original_title != title:
        extra["original_title"] = original_title

    return extra


def _extract_orcid(orcid_url: str) -> str:
    """Wyciągnij ORCID z URL lub zwróć jak jest."""
    if not orcid_url:
        return ""
    orcid_url = orcid_url.strip()
    for prefix in [
        "https://orcid.org/",
        "http://orcid.org/",
    ]:
        if orcid_url.lower().startswith(prefix.lower()):
            return orcid_url[len(prefix) :]
    return orcid_url


def _extract_issn(data: dict) -> tuple[str | None, str | None]:
    issn = None
    e_issn = None
    for item in data.get("issn-type", []):
        if item.get("type") == "electronic":
            e_issn = item.get("value")
        else:
            issn = item.get("value")

    if issn is None and data.get("ISSN"):
        try:
            issn = data["ISSN"][0]
        except IndexError:
            pass
        if issn and issn == e_issn:
            issn = None

    return issn, e_issn


def _extract_isbn(data: dict) -> tuple[str | None, str | None]:
    isbn = None
    e_isbn = None
    for item in data.get("isbn-type", []):
        if item.get("type") == "electronic":
            e_isbn = item.get("value")
        else:
            isbn = item.get("value")

    if isbn is None and data.get("ISBN"):
        try:
            isbn = data["ISBN"][0]
        except IndexError:
            pass
        if isbn and isbn == e_isbn:
            isbn = None

    return isbn, e_isbn
