"""Dostawca PubMed: identyfikatory, mapowanie rekordu, DOI/PMCID → PMID,
brak rekordu i błąd sieci (HTTP mockowany)."""

from unittest.mock import patch

import pytest
import requests

from importer_publikacji.providers import get_available_providers, get_provider
from importer_publikacji.providers.pubmed import (
    EFETCH_URL,
    ESEARCH_URL,
    ESUMMARY_URL,
    PubMedProvider,
    publikacja_z_xml,
    rozpoznaj_identyfikator,
)

from ._pubmed_provider_samples import (
    ARTYKUL_XML,
    DOI,
    PMCID,
    PMID,
    PREPRINT_XML,
    PUSTY_XML,
    ROZDZIAL_XML,
    esearch_json,
    esummary_pmc_json,
    odpowiedz,
)

_GET = "importer_publikacji.providers.pubmed.requests.get"


# --- Rejestracja i identyfikatory ---------------------------------------------


def test_pubmed_zarejestrowany():
    assert "PubMed" in get_available_providers()
    assert isinstance(get_provider("PubMed"), PubMedProvider)


@pytest.mark.parametrize(
    "wejscie,oczekiwane",
    [
        ("38123456", ("pmid", "38123456")),
        ("  38123456 ", ("pmid", "38123456")),
        ("PMID: 38123456", ("pmid", "38123456")),
        ("pmid38123456", ("pmid", "38123456")),
        ("https://pubmed.ncbi.nlm.nih.gov/38123456/", ("pmid", "38123456")),
        ("pubmed.ncbi.nlm.nih.gov/38123456", ("pmid", "38123456")),
        ("PMC1234567", ("pmcid", "PMC1234567")),
        ("pmc1234567", ("pmcid", "PMC1234567")),
        ("PMCID: PMC1234567", ("pmcid", "PMC1234567")),
        (
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/",
            ("pmcid", "PMC1234567"),
        ),
        (
            "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1234567",
            ("pmcid", "PMC1234567"),
        ),
        ("10.1234/ABC.2024", ("doi", "10.1234/abc.2024")),
        ("https://doi.org/10.1234/abc", ("doi", "10.1234/abc")),
        ("doi:10.1234/abc", ("doi", "10.1234/abc")),
    ],
)
def test_rozpoznaj_identyfikator(wejscie, oczekiwane):
    assert rozpoznaj_identyfikator(wejscie) == oczekiwane


@pytest.mark.parametrize(
    "wejscie", ["", "   ", "abc", "PMC", "0", "12345678901", "11.1234/abc", None]
)
def test_rozpoznaj_identyfikator_odrzuca(wejscie):
    assert rozpoznaj_identyfikator(wejscie) is None


def test_validate_identifier_i_komunikat():
    p = PubMedProvider()
    assert p.validate_identifier("PMID 38123456") == "38123456"
    assert p.validate_identifier("PMC0012") == "PMC12"
    assert p.validate_identifier("nie-identyfikator") is None
    assert "nie wygląda na identyfikator PubMed" in p.identifier_error("xyz")


# --- Mapowanie rekordu ---------------------------------------------------------


def test_mapowanie_artykulu():
    pub = publikacja_z_xml(ARTYKUL_XML)

    # Tytuł w języku pracy, przekład angielski jako drugi tytuł.
    assert pub.title == "Odlegle wyniki leczenia laparoskopowego u osob starszych"
    assert pub.extra["original_title"] == (
        "Late results of laparoscopic surgery in older patients"
    )
    assert pub.doi == DOI
    assert pub.year == 2024
    assert pub.source_title == "Polski przeglad chirurgiczny"
    assert pub.source_abbreviation == "Pol Przegl Chir"
    assert pub.issn == "0032-3756"
    assert pub.e_issn == "1897-4252"
    assert pub.volume == "96"
    assert pub.issue == "2"
    assert pub.pages == "123-130"
    assert pub.language == "pl"
    assert pub.publication_type == "journal-article"
    assert pub.abstract == (
        "INTRODUCTION: Background text.\n\n"
        "METHODS: We studied 120 patients.\n\n"
        "RESULTS: Outcomes were good."
    )
    assert pub.keywords == ["laparoscopy", "elderly"]
    assert pub.extra["mesh"] == ["Aged", "Laparoscopy"]
    assert pub.extra["pubmed_id"] == int(PMID)
    assert pub.extra["pmc_id"] == PMCID
    # Jest PMC — adres pełnego tekstu w PubMed Central.
    assert pub.url == f"https://pmc.ncbi.nlm.nih.gov/articles/{PMCID}/"
    # Bibliografia nie trafia do raw_data (a jej identyfikatory do rekordu).
    assert "ReferenceList" not in pub.raw_data["pubmed_xml"]
    assert pub.raw_data["pmid"] == PMID


def test_mapowanie_autorow():
    pub = publikacja_z_xml(ARTYKUL_XML)

    # Autor zbiorowy pominięty.
    assert [a["family"] for a in pub.authors] == ["Kowalski", "Nowak"]
    kowalski, nowak = pub.authors
    assert kowalski["given"] == "Jan Adam"
    assert kowalski["orcid"] == "0000-0002-1825-0097"
    assert kowalski["affiliations"] == [
        "Klinika Chirurgii, Uniwersytet Medyczny, Lublin, Poland.",
        "Szpital Wojewódzki, Lublin, Poland.",
    ]
    # ORCID bez kresek → postać z kreskami.
    assert nowak["orcid"] == "0000-0002-1694-233X"
    assert nowak["affiliations"] == []


def test_mapowanie_preprintu():
    pub = publikacja_z_xml(PREPRINT_XML)

    assert pub.publication_type == "posted-content"
    assert pub.title == "A preprint about cells"
    assert pub.year == 2023
    assert pub.doi is None
    assert "pmc_id" not in pub.extra
    # Bez DOI i PMC — strona rekordu w PubMed.
    assert pub.url == "https://pubmed.ncbi.nlm.nih.gov/37000001/"
    # Bez słów kluczowych autorów — deskryptory MeSH.
    assert pub.keywords == ["Cells"]
    # Brak ForeName → inicjały.
    assert pub.authors[0]["given"] == "M"
    assert pub.language == "en"
    assert pub.issn is None
    assert pub.e_issn == "2692-8205"


def test_mapowanie_rozdzialu_z_bookshelf():
    pub = publikacja_z_xml(ROZDZIAL_XML)

    assert pub.publication_type == "book-chapter"
    assert pub.title == "Rare Disease X"
    assert pub.source_title == "Example Reviews"
    assert pub.publisher == "University of Example"
    assert pub.isbn == "978-0-00-000000-2"
    assert pub.year == 2021
    # Redaktorzy książki nie są autorami rozdziału.
    assert [a["family"] for a in pub.authors] == ["Zielinski"]
    assert pub.extra["pubmed_id"] == 20301001


def test_pusty_wynik_to_brak_rekordu():
    assert publikacja_z_xml(PUSTY_XML) is None


def test_xml_z_encja_zewnetrzna_nie_czyta_plikow():
    """Parser nie rozwija encji zewnętrznych (XXE)."""
    xml = (
        b'<?xml version="1.0"?>\n'
        b'<!DOCTYPE x [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>\n'
        b"<PubmedArticleSet><PubmedArticle><MedlineCitation>"
        b"<PMID>1</PMID><Article><ArticleTitle>&xxe;</ArticleTitle>"
        b"</Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"
    )
    pub = publikacja_z_xml(xml)
    assert "root:" not in pub.title


# --- fetch: zapytania HTTP -----------------------------------------------------


@patch(_GET)
def test_fetch_po_pmid(mock_get, settings):
    settings.NCBI_EUTILS_EMAIL = ""
    settings.NCBI_EUTILS_API_KEY = ""
    mock_get.return_value = odpowiedz(ARTYKUL_XML)

    pub = PubMedProvider().fetch(PMID)

    assert pub.extra["pubmed_id"] == int(PMID)
    mock_get.assert_called_once()
    args, kwargs = mock_get.call_args
    assert args[0] == EFETCH_URL
    assert kwargs["params"] == {
        "tool": "bpp",
        "db": "pubmed",
        "id": PMID,
        "retmode": "xml",
    }
    assert kwargs["timeout"]


@patch(_GET)
def test_fetch_wysyla_email_i_klucz_z_ustawien(mock_get, settings):
    settings.NCBI_EUTILS_EMAIL = "kontakt@example.invalid"
    settings.NCBI_EUTILS_API_KEY = "klucz" + "-testowy"
    mock_get.return_value = odpowiedz(ARTYKUL_XML)

    PubMedProvider().fetch(PMID)

    params = mock_get.call_args.kwargs["params"]
    assert params["email"] == "kontakt@example.invalid"
    assert params["api_key"] == "klucz-testowy"


@patch(_GET)
def test_fetch_po_doi(mock_get):
    mock_get.side_effect = [
        odpowiedz(json_data=esearch_json(PMID)),
        odpowiedz(ARTYKUL_XML),
    ]

    pub = PubMedProvider().fetch(f"https://doi.org/{DOI}")

    assert pub is not None
    assert pub.extra["pubmed_id"] == int(PMID)
    pierwsze, drugie = mock_get.call_args_list
    assert pierwsze.args[0] == ESEARCH_URL
    assert pierwsze.kwargs["params"]["term"] == f'"{DOI}"[doi]'
    assert drugie.args[0] == EFETCH_URL
    assert drugie.kwargs["params"]["id"] == PMID


@patch(_GET)
def test_fetch_po_pmcid(mock_get):
    mock_get.side_effect = [
        odpowiedz(json_data=esummary_pmc_json(PMID)),
        odpowiedz(ARTYKUL_XML),
    ]

    pub = PubMedProvider().fetch("pmc10765432")

    assert pub.extra["pmc_id"] == PMCID
    pierwsze = mock_get.call_args_list[0]
    assert pierwsze.args[0] == ESUMMARY_URL
    assert pierwsze.kwargs["params"]["db"] == "pmc"
    assert pierwsze.kwargs["params"]["id"] == PMCID.removeprefix("PMC")


@patch(_GET)
def test_fetch_doi_nieznany(mock_get):
    mock_get.return_value = odpowiedz(json_data=esearch_json())

    p = PubMedProvider()
    assert p.fetch("10.9999/nieznany") is None
    assert "PubMed nie zna pracy o DOI „10.9999/nieznany”" in p.komunikat_braku
    mock_get.assert_called_once()


@patch(_GET)
def test_fetch_pmcid_nieznany(mock_get):
    mock_get.return_value = odpowiedz(json_data=esummary_pmc_json(None, "PMC99999999"))

    p = PubMedProvider()
    assert p.fetch("PMC99999999") is None
    assert "PMCID „PMC99999999”" in p.komunikat_braku


@patch(_GET)
def test_fetch_doi_wiele_prac(mock_get):
    mock_get.return_value = odpowiedz(json_data=esearch_json("111", "222"))

    p = PubMedProvider()
    assert p.fetch(DOI) is None
    assert "111, 222" in p.komunikat_braku


@patch(_GET)
def test_fetch_doi_inny_niz_w_rekordzie(mock_get):
    mock_get.side_effect = [
        odpowiedz(json_data=esearch_json(PMID)),
        odpowiedz(ARTYKUL_XML),
    ]

    p = PubMedProvider()
    assert p.fetch("10.1234/zupelnie-inny") is None
    assert "innym numerem DOI" in p.komunikat_braku


@patch(_GET)
def test_fetch_pmid_nieznany(mock_get):
    mock_get.return_value = odpowiedz(PUSTY_XML)

    p = PubMedProvider()
    assert p.fetch("99999999") is None
    assert p.komunikat_braku == (
        "PubMed nie zna numeru PMID „99999999”. Sprawdź, czy jest wpisany w całości."
    )


def test_fetch_zly_identyfikator_bez_sieci():
    p = PubMedProvider()
    with patch(_GET) as mock_get:
        assert p.fetch("to nie jest PMID") is None
    mock_get.assert_not_called()
    assert "nie wygląda na identyfikator PubMed" in p.komunikat_braku


@pytest.mark.parametrize(
    "blad,fragment",
    [
        (requests.ConnectTimeout("za długo"), "nie odpowiedział"),
        (requests.ConnectionError("brak sieci"), "Nie udało się połączyć"),
    ],
)
@patch(_GET)
def test_fetch_blad_sieci(mock_get, blad, fragment):
    mock_get.side_effect = blad

    p = PubMedProvider()
    with patch("importer_publikacji.bledy_polaczenia.capture_exception") as zgl:
        assert p.fetch(PMID) is None
    assert fragment in p.komunikat_braku
    assert "PubMed" in p.komunikat_braku
    zgl.assert_called_once()


@patch(_GET)
def test_fetch_blad_http(mock_get):
    mock_get.return_value = odpowiedz(b"", status=503)

    p = PubMedProvider()
    with patch("importer_publikacji.bledy_polaczenia.capture_exception"):
        assert p.fetch(PMID) is None
    assert "HTTPError" in p.komunikat_braku


@patch(_GET)
def test_fetch_nieczytelny_xml(mock_get):
    mock_get.return_value = odpowiedz(b"<html>Service unavailable")

    p = PubMedProvider()
    assert p.fetch(PMID) is None
    assert "nieczytelną odpowiedź" in p.komunikat_braku


@patch(_GET)
def test_fetch_nieczytelny_json_wyszukiwania(mock_get):
    mock_get.return_value = odpowiedz(b"<html>oops</html>")

    p = PubMedProvider()
    assert p.fetch(DOI) is None
    assert "nieczytelną odpowiedź na wyszukiwanie" in p.komunikat_braku
