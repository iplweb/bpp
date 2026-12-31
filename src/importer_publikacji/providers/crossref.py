from datetime import date
from urllib.parse import urlsplit

from django.utils.translation import gettext as _

from crossref_bpp.models import CrossrefAPICache
from import_common.normalization import normalize_doi, normalize_numer_zeszytu

from . import (
    DataProvider,
    FetchedPublication,
    dolacz_redaktorow,
    register_provider,
)
from .rejestr_doi import NIE_ISTNIEJE, agencja_doi

CC_HOST = "creativecommons.org"

#: Daty publikacji CrossRef, z których bierzemy rok — w tej kolejności.
#: ``published`` to najwcześniejsza z dat wydania (druk/online); gdy jej brak,
#: ``issued`` i dalej (FD#638).
POLA_ROKU = ("published", "issued", "published-online", "published-print")


def jest_licencja_cc(adres: str | None) -> bool:
    """Czy adres licencji to licencja Creative Commons (wolny dostęp)."""
    if not adres:
        return False
    return (urlsplit(adres).hostname or "").removeprefix("www.") == CC_HOST


def _wybierz_licencje(licencje) -> str | None:
    """Adres licencji: Creative Commons, a gdy jej nie ma — pierwszy podany.

    Wydawcy podają w CrossRef także warunki eksploracji tekstu (TDM), często
    przed właściwą licencją pracy."""
    adresy = [lic["URL"] for lic in licencje if lic.get("URL")]
    for adres in adresy:
        if jest_licencja_cc(adres):
            return adres
    return adresy[0] if adresy else None


def _czesci_daty(wartosc) -> list:
    """Pierwsza data z pola daty CrossRef (``{"date-parts": [[r, m, d]]}``).

    Zwraca listę liczb (rok, ewentualnie miesiąc i dzień) albo pustą listę.
    """
    if not isinstance(wartosc, dict):
        return []
    try:
        czesci = wartosc["date-parts"][0]
    except (KeyError, IndexError, TypeError):
        return []
    if not isinstance(czesci, list) or not czesci or czesci[0] is None:
        return []
    return czesci


def _rok_publikacji(data: dict) -> int | None:
    for pole in POLA_ROKU:
        czesci = _czesci_daty(data.get(pole))
        if czesci:
            return czesci[0]
    return None


def _pelna_data(wartosc) -> str | None:
    """Data ISO (RRRR-MM-DD) z pola daty CrossRef albo ``None``, gdy niepełna."""
    czesci = _czesci_daty(wartosc)
    if len(czesci) < 3:
        return None
    try:
        return date(*(int(x) for x in czesci[:3])).isoformat()
    except (TypeError, ValueError):
        return None


def _doi_nadrzednego(data: dict) -> str | None:
    """DOI pracy nadrzędnej z ``relation.is-part-of`` (np. książki rozdziału)."""
    relacje = data.get("relation")
    if not isinstance(relacje, dict):
        return None
    for wpis in relacje.get("is-part-of") or []:
        if isinstance(wpis, dict) and wpis.get("id-type") == "doi":
            doi = normalize_doi(wpis.get("id") or "")
            if doi:
                return doi
    return None


def _dolacz_podtytul(title: str, data: dict) -> str:
    """Dołącz podtytuł CrossRef (``subtitle``) do tytułu, jeśli go tam nie ma."""
    podtytul = data.get("subtitle") or []
    if isinstance(podtytul, list):
        podtytul = ". ".join(p for p in podtytul if p)
    podtytul = (podtytul or "").strip()
    if not podtytul or podtytul.lower() in title.lower():
        return title
    if not title:
        return podtytul
    return f"{title}: {podtytul}"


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
        return _("CrossRef — wyszukiwanie po numerze DOI")

    @property
    def identifier_label(self) -> str:
        return _("Identyfikator DOI")

    @property
    def icon(self) -> str:
        return "fi-link"

    @property
    def landing_caption(self) -> str:
        return _("Pobierz metadane po numerze DOI z bazy CrossRef.")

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

        from .datacite import rozpoznaj_arxiv

        if rozpoznaj_arxiv(identifier):
            # Identyfikator arXiv to nie DOI — CrossRef go nie zna, a pytanie
            # o niego kosztowałoby tylko czas.
            self.komunikat_braku = (
                f"„{identifier.strip()[:100]}” to identyfikator arXiv, a nie "
                "DOI z CrossRef. Wybierz źródło DataCite — pobierze preprint "
                "z arXiv."
            )
            return None

        if self.timeout is None:
            data = CrossrefAPICache.objects.get_by_doi(doi)
        else:
            data = CrossrefAPICache.objects.get_by_doi(doi, timeout=self.timeout)
        if data is None:
            self.nieznany_identyfikator = True
            # Rejestr DOI pytamy tylko, gdy CrossRef jest źródłem importu;
            # jako dodatek do innego źródła (krótki limit czasu) komunikat
            # i tak nie trafia do redaktora.
            agencja = agencja_doi(doi) if self.timeout is None else None
            self.komunikat_braku = _komunikat_nieznanego_doi(doi, agencja)
            return None

        return publikacja_z_danych_crossref(data)


def _komunikat_nieznanego_doi(doi: str, agencja: str | None = None) -> str:
    """Komunikat „CrossRef nie zna DOI”. Dla DOI z prefiksu repozytorium
    rejestrującego w DataCite (arXiv, Zenodo, RepOD…) — takich CrossRef nie
    zna nigdy — podpowiada źródło DataCite zamiast szukania literówki.

    ``agencja`` to odpowiedź rejestru doi.org (``rejestr_doi.agencja_doi``):
    numer spoza rejestru albo nadany przez inną agencję nie jest literówką.
    Komunikaty mieszczą się w 255 znakach pola sesji."""
    from .datacite import repozytorium_datacite

    repozytorium = repozytorium_datacite(doi)
    if repozytorium:
        return (
            f"CrossRef nie zna numeru DOI „{doi[:120]}”. Ten DOI nadało "
            f"repozytorium {repozytorium}, które rejestruje numery w DataCite "
            "— wybierz źródło DataCite."
        )
    if agencja == NIE_ISTNIEJE:
        return (
            f"Numer DOI „{doi[:80]}” nie jest zarejestrowany w systemie DOI — "
            "wydawca mógł podać go na stronie, ale nie zgłosić. Zaimportuj "
            "pracę ze strony WWW albo z BibTeX-a."
        )
    if agencja and agencja.lower() == "datacite":
        return (
            f"CrossRef nie zna numeru DOI „{doi[:120]}”. Ten DOI "
            "zarejestrowano w DataCite — wybierz źródło DataCite."
        )
    if agencja and agencja.lower() != "crossref":
        return (
            f"CrossRef nie zna numeru DOI „{doi[:80]}”. Zarejestrowała go "
            f"agencja {agencja[:40]}, której BPP nie odpytuje — zaimportuj "
            "pracę ze strony WWW albo z BibTeX-a."
        )
    return (
        f"CrossRef nie zna numeru DOI „{doi[:120]}”. Sprawdź, czy jest "
        "wpisany w całości — często brakuje ostatniego znaku."
    )


def publikacja_z_danych_crossref(data: dict) -> FetchedPublication:
    """Zamień rekord CrossRef (``message``) na dane importera.

    Wydzielone z ``CrossRefProvider.fetch``: wzbogacanie rekordu (FD#517)
    konwertuje dane już pobrane, bez ponownego pytania CrossRef."""
    title = data.get("title", [])
    if isinstance(title, list):
        title = ". ".join(title) if title else ""
    title = _dolacz_podtytul(title, data)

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

    year = _rok_publikacji(data)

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
        issue=normalize_numer_zeszytu(data.get("issue")),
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

    # FD#638: data utworzenia rekordu w CrossRef → „Dostęp dnia”; DOI pracy
    # nadrzędnej → podpowiedź wydawnictwa nadrzędnego w kroku „Źródło”.
    dostep_dnia = _pelna_data(data.get("created"))
    if dostep_dnia:
        extra["dostep_dnia"] = dostep_dnia

    doi_nadrzednego = _doi_nadrzednego(data)
    if doi_nadrzednego:
        extra["doi_nadrzednego"] = doi_nadrzednego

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
