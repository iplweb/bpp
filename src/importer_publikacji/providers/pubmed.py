"""Dostawca PubMed — metadane z NCBI E-utilities.

Redaktor wpisuje PMID, DOI albo PMCID. DOI zamieniamy na PMID zapytaniem
``esearch`` (``"<doi>"[doi]``), PMCID — przez ``esummary`` w bazie PMC; potem
``efetch`` zwraca rekord PubMed w XML, który mapujemy na
``FetchedPublication``.

NCBI prosi, by każde zapytanie miało parametr ``tool`` (u nas ``bpp``);
``email`` i ``api_key`` dokładamy tylko, gdy administrator je ustawił
(``NCBI_EUTILS_EMAIL``, ``NCBI_EUTILS_API_KEY``). Bez klucza NCBI pozwala
na 3 zapytania na sekundę — import jednej pracy robi najwyżej dwa.
"""

import re

import requests
from django.conf import settings
from django.utils.translation import gettext as _
from lxml import etree

from bpp.util import bezpieczny_http
from bpp.util.bezpieczny_http import json_odpowiedzi
from import_common.normalization import (
    NiepoprawnyDOI,
    doi_do_zapytania,
    normalize_doi,
)

from . import DataProvider, FetchedPublication, register_provider

EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
ESEARCH_URL = f"{EUTILS_BASE}/esearch.fcgi"
EFETCH_URL = f"{EUTILS_BASE}/efetch.fcgi"
ESUMMARY_URL = f"{EUTILS_BASE}/esummary.fcgi"

PUBMED_URL = "https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
PMC_URL = "https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"

NAZWA = "PubMed"

#: Timeout (połączenie, odczyt) w sekundach dla zapytań do NCBI.
TIMEOUT = (5, 20)

_PMID_RE = re.compile(r"^(?:pmid\s*:?\s*)?(\d{1,10})$", re.IGNORECASE)
_PMCID_RE = re.compile(r"^(?:pmcid\s*:?\s*)?pmc\s*(\d{1,10})$", re.IGNORECASE)
_PUBMED_URL_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?(?:pubmed\.ncbi\.nlm\.nih\.gov|"
    r"ncbi\.nlm\.nih\.gov/pubmed)/(\d{1,10})/?(?:[?#].*)?$",
    re.IGNORECASE,
)
_PMC_URL_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?(?:pmc\.ncbi\.nlm\.nih\.gov|"
    r"ncbi\.nlm\.nih\.gov/pmc)/articles/(pmc\d{1,10})/?(?:[?#].*)?$",
    re.IGNORECASE,
)
_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_ROK_RE = re.compile(r"\b(1[89]\d\d|2\d\d\d)\b")

#: Typy PubMed (``PublicationType``) → słownik typów CrossRef, którym
#: posługuje się reszta importera (mapowanie typów CrossRef na BPP).
#: Rekord ma zwykle kilka typów (np. „Journal Article” + „Review”) — o typie
#: decyduje pierwszy, który jest w tej tabeli, w kolejności z ``_PRIORYTET``.
#:
#: - Preprint → ``posted-content`` (tak CrossRef opisuje preprinty).
#: - Wszystko, co PubMed indeksuje jako tekst w czasopiśmie (artykuł,
#:   przegląd, opis przypadku, list, komentarz, erratum, wytyczne…) →
#:   ``journal-article``: w PubMed to zawsze praca opublikowana w czasopiśmie,
#:   a podtyp (np. „Review”) i tak nie zmienia charakteru rekordu w BPP.
#: - Rekordy z NCBI Bookshelf (``PubmedBookArticle``) dostają ``book`` albo
#:   ``book-chapter`` w ``_typ_ksiazki`` — po tym, czy mają tytuł rozdziału.
#: - Typy nieznane (np. „Dataset”) też dają ``journal-article`` — rekord
#:   ``PubmedArticle`` zawsze ma czasopismo; redaktor może typ zmienić
#:   w kroku weryfikacji.
TYPY_PUBMED = {
    "preprint": "posted-content",
    "journal article": "journal-article",
    "review": "journal-article",
    "systematic review": "journal-article",
    "meta-analysis": "journal-article",
    "case reports": "journal-article",
    "clinical trial": "journal-article",
    "randomized controlled trial": "journal-article",
    "letter": "journal-article",
    "editorial": "journal-article",
    "comment": "journal-article",
    "published erratum": "journal-article",
    "practice guideline": "journal-article",
    "guideline": "journal-article",
    "news": "journal-article",
}

#: Preprint wygrywa z „Journal Article” — PubMed oznacza preprinty oboma.
_PRIORYTET = ("preprint",)

#: Kody języków PubMed (ISO 639-2/B) → ISO 639-1, które rozumie
#: ``Jezyk.dla_kodu`` (pole „Skrót CrossRef” / „Kod BCP 47”). Kod spoza
#: tabeli przekazujemy bez zmian — może go jeszcze dopasować język PBN.
JEZYKI_PUBMED = {
    "eng": "en",
    "pol": "pl",
    "ger": "de",
    "fre": "fr",
    "spa": "es",
    "ita": "it",
    "rus": "ru",
    "ukr": "uk",
    "cze": "cs",
    "slo": "sk",
    "por": "pt",
    "dut": "nl",
    "swe": "sv",
    "nor": "no",
    "dan": "da",
    "fin": "fi",
    "hun": "hu",
    "tur": "tr",
    "chi": "zh",
    "jpn": "ja",
    "kor": "ko",
    "gre": "el",
    "lit": "lt",
    "lav": "lv",
    "est": "et",
    "rum": "ro",
    "bul": "bg",
    "hrv": "hr",
    "scr": "hr",
    "srp": "sr",
    "slv": "sl",
    "heb": "he",
    "ara": "ar",
    "per": "fa",
}


class BladPubMed(Exception):
    """NCBI odpowiedział, ale nie da się z tego zrobić rekordu (komunikat
    po polsku w ``args[0]``)."""


# --- Identyfikatory -----------------------------------------------------------


def rozpoznaj_identyfikator(identifier: str) -> tuple[str, str] | None:
    """Zwróć ``(rodzaj, wartość)``: ``("pmid", "38123456")``,
    ``("pmcid", "PMC1234567")`` albo ``("doi", "10.…")``; ``None`` = nie
    wygląda na żaden z nich."""
    if not isinstance(identifier, str):
        return None
    tekst = identifier.strip()
    if not tekst:
        return None

    if m := _PMID_RE.match(tekst) or _PUBMED_URL_RE.match(tekst):
        pmid = m.group(1).lstrip("0")
        return ("pmid", pmid) if pmid else None

    if m := _PMCID_RE.match(tekst):
        return "pmcid", f"PMC{int(m.group(1))}"
    if m := _PMC_URL_RE.match(tekst):
        return "pmcid", f"PMC{int(m.group(1)[3:])}"

    if tekst.lower().startswith("doi:"):
        tekst = tekst[4:].strip()
    doi = normalize_doi(tekst)
    if doi and _DOI_RE.match(doi):
        return "doi", doi
    return None


# --- HTTP ---------------------------------------------------------------------


def _parametry(**reszta) -> dict:
    """Parametry wspólne dla zapytań E-utilities (``tool``, opcjonalnie
    ``email`` i ``api_key`` z ustawień)."""
    params = {"tool": "bpp", **reszta}
    email = getattr(settings, "NCBI_EUTILS_EMAIL", "")
    if email:
        params["email"] = email
    api_key = getattr(settings, "NCBI_EUTILS_API_KEY", "")
    if api_key:
        params["api_key"] = api_key
    return params


def _get(url: str, params: dict) -> requests.Response:
    # Bezpieczny klient: https/443, publiczny IPv4, bez proxy, ręczne
    # przekierowania z walidacją, limit rozmiaru i czasu (nie ufamy też
    # odpowiedziom dostawcy).
    resp = bezpieczny_http.get(url, params=_parametry(**params), timeout=TIMEOUT)
    resp.raise_for_status()
    return resp


def _blad_odpowiedzi() -> BladPubMed:
    return BladPubMed(
        "PubMed zwrócił nieczytelną odpowiedź na wyszukiwanie. "
        "Spróbuj ponownie później."
    )


def pmid_po_doi(doi: str) -> list[str]:
    """PMID-y rekordów PubMed z danym DOI (``esearch``, pole ``[doi]``)."""
    try:
        doi = doi_do_zapytania(doi)
    except NiepoprawnyDOI:
        # DOI ze znakami, które zmieniłyby wyszukiwanie (np. cudzysłów).
        return []
    resp = _get(
        ESEARCH_URL,
        {
            "db": "pubmed",
            "term": f'"{doi}"[doi]',
            "retmode": "json",
            "retmax": 5,
        },
    )
    try:
        wynik = json_odpowiedzi(resp)["esearchresult"]
    except (ValueError, KeyError, TypeError) as e:
        raise _blad_odpowiedzi() from e
    if wynik.get("ERROR"):
        raise BladPubMed(f"PubMed odrzucił wyszukiwanie: {wynik['ERROR']}"[:200])
    return [str(x) for x in wynik.get("idlist") or []]


def pmid_po_pmcid(pmcid: str) -> list[str]:
    """PMID pracy z PubMed Central (``esummary`` w bazie ``pmc``).

    ``esearch`` w PubMed nie ma pola PMCID (szukałby numeru we wszystkich
    polach), a PMC ID Converter odrzuca zapytania z bibliotek HTTP (403).
    Praca z PMC spoza PubMed nie ma PMID — wtedy lista jest pusta."""
    numer = pmcid.removeprefix("PMC")
    resp = _get(ESUMMARY_URL, {"db": "pmc", "id": numer, "retmode": "json"})
    try:
        dokument = json_odpowiedzi(resp)["result"].get(numer) or {}
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise _blad_odpowiedzi() from e
    for ident in dokument.get("articleids") or []:
        if not isinstance(ident, dict) or ident.get("idtype") != "pmid":
            continue
        pmid = str(ident.get("value") or "").strip()
        if pmid.isdigit() and int(pmid) > 0:
            return [pmid]
    return []


def pobierz_xml(pmid: str) -> bytes:
    """Rekord PubMed (``efetch``, XML) dla jednego PMID."""
    resp = _get(EFETCH_URL, {"db": "pubmed", "id": pmid, "retmode": "xml"})
    return resp.content


def parsuj_xml(dane: bytes):
    """Bezpieczne parsowanie XML z NCBI: bez encji zewnętrznych, DTD i sieci."""
    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
        dtd_validation=False,
        huge_tree=False,
    )
    try:
        return etree.fromstring(dane, parser=parser)
    except etree.XMLSyntaxError as e:
        raise BladPubMed(
            "PubMed zwrócił nieczytelną odpowiedź (błędny XML). "
            "Spróbuj ponownie później."
        ) from e


# --- Parsowanie rekordu -------------------------------------------------------


def _tekst(el) -> str:
    """Cały tekst elementu razem ze znacznikami w środku (``<i>``, ``<sup>``)."""
    if el is None:
        return ""
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def _tekst_z(root, sciezka: str) -> str:
    return _tekst(root.find(sciezka))


def _bez_kropki(tytul: str) -> str:
    """PubMed kończy tytuły kropką, CrossRef i BPP — nie."""
    if tytul.endswith(".") and not tytul.endswith(".."):
        return tytul[:-1].rstrip()
    return tytul


def _bez_nawiasow(tytul: str) -> str:
    """Tłumaczenie tytułu PubMed podaje w nawiasach: ``[Tytuł.]``."""
    if tytul.startswith("[") and tytul.endswith("]"):
        return tytul[1:-1].strip()
    if tytul.startswith("[") and tytul.endswith("]."):
        return tytul[1:-2].strip()
    return tytul


def _orcid(wartosc: str) -> str:
    """ORCID z ``Identifier Source="ORCID"`` (adres, z kreskami lub bez)."""
    znaki = re.sub(r"[^0-9Xx]", "", wartosc.rsplit("/", 1)[-1]).upper()
    if len(znaki) != 16:
        return ""
    return "-".join(znaki[i : i + 4] for i in range(0, 16, 4))


def _autorzy(lista) -> list[dict]:
    """Osoby z ``AuthorList``. Autorzy zbiorowi (``CollectiveName``, np. nazwa
    grupy badawczej) są pomijani — jak instytucje w CrossRef."""
    wynik = []
    if lista is None:
        return wynik
    for autor in lista.findall("Author"):
        family = _tekst_z(autor, "LastName")
        given = _tekst_z(autor, "ForeName") or _tekst_z(autor, "Initials")
        if not family:
            continue
        orcid = ""
        for ident in autor.findall("Identifier"):
            if (ident.get("Source") or "").upper() == "ORCID":
                orcid = _orcid(_tekst(ident))
                if orcid:
                    break
        afiliacje = [
            _tekst(a) for a in autor.findall("AffiliationInfo/Affiliation") if _tekst(a)
        ]
        wynik.append(
            {
                "family": family,
                "given": given,
                "orcid": orcid,
                # Dopasowanie autorów dziś afiliacji nie czyta — zostawiamy je
                # w danych sesji dla redaktora i przyszłych heurystyk.
                "affiliations": afiliacje,
            }
        )
    return wynik


def _streszczenie(root) -> str | None:
    """``AbstractText`` z sekcjami (``Label``) sklejone w jeden tekst."""
    czesci = []
    for el in root.findall("Abstract/AbstractText"):
        tekst = _tekst(el)
        if not tekst:
            continue
        etykieta = (el.get("Label") or "").strip()
        czesci.append(f"{etykieta}: {tekst}" if etykieta else tekst)
    return "\n\n".join(czesci) or None


def _rok(*daty) -> int | None:
    """Rok z pierwszej daty, która go ma (``Year`` albo ``MedlineDate``)."""
    for data in daty:
        if data is None:
            continue
        rok = _tekst_z(data, "Year")
        if rok.isdigit():
            return int(rok)
        m = _ROK_RE.search(_tekst_z(data, "MedlineDate"))
        if m:
            return int(m.group(1))
    return None


def _strony(article) -> str | None:
    """Strony: ``StartPage``–``EndPage`` albo ``MedlinePgn``, w którym PubMed
    skraca stronę końcową (``123-30`` = 123–130)."""
    poczatek = _tekst_z(article, "Pagination/StartPage")
    koniec = _tekst_z(article, "Pagination/EndPage")
    if poczatek:
        return f"{poczatek}-{koniec}" if koniec and koniec != poczatek else poczatek

    pgn = _tekst_z(article, "Pagination/MedlinePgn")
    if not pgn:
        return None
    m = re.fullmatch(r"(\d+)-(\d+)", pgn)
    if m and len(m.group(2)) < len(m.group(1)):
        start, end = m.groups()
        pgn = f"{start}-{start[: len(start) - len(end)]}{end}"
    return pgn


def _jezyk(kod: str) -> str | None:
    kod = (kod or "").strip().lower()
    if not kod or kod == "und":
        return None
    return JEZYKI_PUBMED.get(kod, kod)


def _typ_artykulu(typy: list[str]) -> str:
    male = [t.lower() for t in typy]
    for typ in _PRIORYTET:
        if typ in male:
            return TYPY_PUBMED[typ]
    for typ in male:
        if typ in TYPY_PUBMED:
            return TYPY_PUBMED[typ]
    return "journal-article"


def _identyfikatory(pubmed_data) -> dict:
    """``ArticleIdList``: ``{"doi": …, "pmc": …, "pubmed": …}``."""
    wynik = {}
    if pubmed_data is None:
        return wynik
    for el in pubmed_data.findall("ArticleIdList/ArticleId"):
        rodzaj = (el.get("IdType") or "").lower()
        wartosc = _tekst(el)
        if rodzaj and wartosc and rodzaj not in wynik:
            wynik[rodzaj] = wartosc
    return wynik


def _slowa_kluczowe(citation) -> tuple[list[str], list[str]]:
    """Słowa kluczowe autorów i deskryptory MeSH (bez powtórzeń)."""
    slowa = []
    for el in citation.findall("KeywordList/Keyword"):
        tekst = _tekst(el)
        if tekst and tekst not in slowa:
            slowa.append(tekst)
    mesh = []
    for el in citation.findall("MeshHeadingList/MeshHeading/DescriptorName"):
        tekst = _tekst(el)
        if tekst and tekst not in mesh:
            mesh.append(tekst)
    return slowa, mesh


def _wspolne_extra(pmid: str, ids: dict) -> dict:
    extra = {"pubmed_id": int(pmid)}
    pmc = ids.get("pmc", "")
    if pmc:
        extra["pmc_id"] = pmc.upper()
    return extra


def _adres(pmid: str, pmc_id: str | None, doi: str | None) -> str | None:
    """Adres WWW pracy: pełny tekst w PMC (wolny dostęp), a gdy go nie ma
    i jest DOI — nic (adres wydawcy dociągnie CrossRef przy łączeniu
    źródeł); bez DOI — strona rekordu w PubMed."""
    if pmc_id:
        return PMC_URL.format(pmcid=pmc_id)
    if doi:
        return None
    return PUBMED_URL.format(pmid=pmid)


def _doi_artykulu(article, ids: dict) -> str | None:
    """DOI z ``ArticleIdList``, a gdy go tam nie ma — z ``ELocationID``."""
    doi = ids.get("doi")
    if not doi:
        for loc in article.findall("ELocationID"):
            if (loc.get("EIdType") or "").lower() == "doi":
                doi = _tekst(loc)
                break
    return normalize_doi(doi) if doi else None


def _issn_czasopisma(citation, article) -> tuple[str | None, str | None]:
    """(ISSN, e-ISSN) czasopisma."""
    issn = e_issn = None
    for el_issn in article.findall("Journal/ISSN"):
        if (el_issn.get("IssnType") or "").lower() == "electronic":
            e_issn = _tekst(el_issn) or None
        else:
            issn = _tekst(el_issn) or None
    if not issn:
        # ISSN-L z MedlineJournalInfo, gdy Journal nie podaje drukowanego.
        issn = _tekst_z(citation, "MedlineJournalInfo/ISSNLinking") or None
        if issn == e_issn:
            issn = None
    return issn, e_issn


def _publikacja_z_artykulu(el, xml: str) -> FetchedPublication:
    citation = el.find("MedlineCitation")
    article = citation.find("Article")
    pmid = _tekst_z(citation, "PMID")
    ids = _identyfikatory(el.find("PubmedData"))

    doi = _doi_artykulu(article, ids)

    tytul_ang = _bez_kropki(_bez_nawiasow(_tekst_z(article, "ArticleTitle")))
    tytul_oryg = _bez_kropki(_tekst_z(article, "VernacularTitle"))

    issn, e_issn = _issn_czasopisma(citation, article)

    rok = _rok(
        article.find("Journal/JournalIssue/PubDate"),
        article.find("ArticleDate"),
    )

    typy = [_tekst(t) for t in article.findall("PublicationTypeList/PublicationType")]
    slowa, mesh = _slowa_kluczowe(citation)

    extra = _wspolne_extra(pmid, ids)
    if tytul_oryg and tytul_ang and tytul_oryg != tytul_ang:
        # Tytuł w języku pracy → tytuł oryginalny rekordu; angielski
        # przekład z PubMed → drugi tytuł (jak ``original-title`` CrossRef).
        extra["original_title"] = tytul_ang
    if mesh:
        extra["mesh"] = mesh
    extra["pubmed_publication_types"] = typy

    jezyki = [_tekst(j) for j in article.findall("Language")]

    return FetchedPublication(
        raw_data={"pubmed_xml": xml, "pmid": pmid},
        title=tytul_oryg or tytul_ang,
        doi=doi,
        year=rok,
        authors=_autorzy(article.find("AuthorList")),
        source_title=_tekst_z(article, "Journal/Title") or None,
        source_abbreviation=(
            _tekst_z(article, "Journal/ISOAbbreviation")
            or _tekst_z(citation, "MedlineJournalInfo/MedlineTA")
            or None
        ),
        issn=issn,
        e_issn=e_issn,
        publication_type=_typ_artykulu(typy),
        language=_jezyk(jezyki[0]) if jezyki else None,
        abstract=_streszczenie(article),
        volume=_tekst_z(article, "Journal/JournalIssue/Volume") or None,
        issue=_tekst_z(article, "Journal/JournalIssue/Issue") or None,
        pages=_strony(article),
        url=_adres(pmid, extra.get("pmc_id"), doi),
        # MeSH to słownik indeksujący, nie słowa kluczowe autorów — bierzemy
        # go tylko, gdy autorzy nie podali własnych.
        keywords=slowa or mesh,
        extra=extra,
    )


def _publikacja_z_ksiazki(el, xml: str) -> FetchedPublication:
    """Rekord z NCBI Bookshelf (``PubmedBookArticle``): książka albo rozdział."""
    doc = el.find("BookDocument")
    pmid = _tekst_z(doc, "PMID")
    ids = _identyfikatory(el.find("PubmedBookData"))
    book = doc.find("Book")

    tytul_rozdzialu = _bez_kropki(_tekst_z(doc, "ArticleTitle"))
    tytul_ksiazki = _bez_kropki(_tekst_z(book, "BookTitle"))
    jest_rozdzialem = bool(tytul_rozdzialu) and tytul_rozdzialu != tytul_ksiazki

    isbn = _tekst_z(book, "Isbn") or None
    doi = ids.get("doi")
    doi = normalize_doi(doi) if doi else None

    if jest_rozdzialem:
        autorzy = _autorzy(doc.find("AuthorList"))
    else:
        autorzy = _autorzy(doc.find("AuthorList")) or _autorzy(book.find("AuthorList"))

    slowa, mesh = _slowa_kluczowe(doc)
    extra = _wspolne_extra(pmid, ids)
    if mesh:
        extra["mesh"] = mesh

    jezyki = [_tekst(j) for j in doc.findall("Language")]

    return FetchedPublication(
        raw_data={"pubmed_xml": xml, "pmid": pmid},
        title=tytul_rozdzialu if jest_rozdzialem else tytul_ksiazki,
        doi=doi,
        year=_rok(book.find("PubDate")),
        authors=autorzy,
        source_title=tytul_ksiazki if jest_rozdzialem else None,
        isbn=isbn,
        publisher=_tekst_z(book, "Publisher/PublisherName") or None,
        publication_type="book-chapter" if jest_rozdzialem else "book",
        language=_jezyk(jezyki[0]) if jezyki else None,
        abstract=_streszczenie(doc),
        url=_adres(pmid, extra.get("pmc_id"), doi),
        keywords=slowa or mesh,
        extra=extra,
    )


def _xml_rekordu(el) -> str:
    """XML rekordu do ``raw_data`` (diagnostyka w kroku weryfikacji) — bez
    bibliografii (``ReferenceList``), która potrafi mieć setki pozycji."""
    for lista in el.findall(".//ReferenceList"):
        lista.getparent().remove(lista)
    return etree.tostring(el, encoding="unicode")


def publikacja_z_xml(dane: bytes) -> FetchedPublication | None:
    """Zamień odpowiedź ``efetch`` na dane importera; ``None`` = brak rekordu
    (PubMed odpowiada wtedy pustym ``PubmedArticleSet``)."""
    root = parsuj_xml(dane)
    el = root.find("PubmedArticle")
    if el is not None:
        return _publikacja_z_artykulu(el, _xml_rekordu(el))
    el = root.find("PubmedBookArticle")
    if el is not None:
        return _publikacja_z_ksiazki(el, _xml_rekordu(el))
    return None


# --- Dostawca -----------------------------------------------------------------


@register_provider
class PubMedProvider(DataProvider):
    @property
    def name(self) -> str:
        return NAZWA

    @property
    def choice_label(self) -> str:
        return _("PubMed — po numerze PMID, DOI albo PMCID")

    @property
    def identifier_label(self) -> str:
        return _("PMID, DOI albo PMCID")

    @property
    def icon(self) -> str:
        return "fi-first-aid"

    @property
    def input_placeholder(self) -> str:
        return _("38123456, PMC1234567 albo 10.1234/abcd.2024")

    @property
    def input_help_text(self) -> str:
        return _(
            "Numer PMID (same cyfry), PMCID (PMC i cyfry), DOI albo adres "
            "strony pracy w PubMed / PubMed Central."
        )

    @property
    def landing_caption(self) -> str:
        return _("Pobierz opis pracy z bazy PubMed po PMID, DOI albo PMCID.")

    def validate_identifier(self, identifier: str) -> str | None:
        rozpoznany = rozpoznaj_identyfikator(identifier)
        return rozpoznany[1] if rozpoznany else None

    def identifier_error(self, identifier: str) -> str | None:
        return _(
            "„%(identyfikator)s” nie wygląda na identyfikator "
            "PubMed. Wpisz PMID (same cyfry, np. 38123456), PMCID (np. "
            "PMC1234567) albo DOI (10.xxxx/…)."
        ) % {"identyfikator": (identifier or "").strip()[:100]}

    def fetch(self, identifier: str) -> FetchedPublication | None:
        rozpoznany = rozpoznaj_identyfikator(identifier)
        if rozpoznany is None:
            self.komunikat_braku = self.identifier_error(identifier)
            return None
        rodzaj, wartosc = rozpoznany

        try:
            if rodzaj == "pmid":
                pmid = wartosc
            else:
                if rodzaj == "doi":
                    pmidy = pmid_po_doi(wartosc)
                else:
                    pmidy = pmid_po_pmcid(wartosc)
                if not pmidy:
                    self.nieznany_identyfikator = True
                    nazwa = "DOI" if rodzaj == "doi" else "PMCID"
                    self.komunikat_braku = (
                        f"PubMed nie zna pracy o {nazwa} „{wartosc[:120]}”. "
                        "Nie każda praca jest indeksowana w PubMed — dla DOI "
                        "spróbuj dostawcy CrossRef."
                    )
                    return None
                if len(pmidy) > 1:
                    self.komunikat_braku = (
                        f"W PubMed jest kilka prac z identyfikatorem "
                        f"„{wartosc[:120]}” (PMID: {', '.join(pmidy)}). "
                        "Wpisz PMID właściwej pracy."
                    )
                    return None
                pmid = pmidy[0]

            wynik = publikacja_z_xml(pobierz_xml(pmid))
        except requests.RequestException as e:
            from ..bledy_polaczenia import zglos_blad_polaczenia

            self.komunikat_braku = zglos_blad_polaczenia(
                NAZWA, e, identyfikator=wartosc
            )
            return None
        except BladPubMed as e:
            self.komunikat_braku = str(e)
            return None

        if wynik is None:
            self.nieznany_identyfikator = True
            self.komunikat_braku = (
                f"PubMed nie zna numeru PMID „{pmid}”. Sprawdź, czy jest "
                "wpisany w całości."
            )
            return None
        if rodzaj == "doi" and wynik.doi and wynik.doi != wartosc:
            # Zabezpieczenie: wyszukiwanie po DOI dało pracę z innym DOI.
            self.komunikat_braku = (
                f"PubMed zwrócił pracę z innym numerem DOI ({wynik.doi[:120]}) "
                f"niż wpisany. Wpisz PMID pracy."
            )
            return None
        return wynik
