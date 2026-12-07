"""Dostawca DataCite: preprinty arXiv i rekordy repozytoriów (Zenodo, RepOD).

HTTP jest zamockowane (``requests.get`` w module dostawcy) — testy nie
łączą się z ``api.datacite.org``.
"""

from unittest.mock import patch

import pytest
import requests
from django.urls import reverse

from importer_publikacji.models import ImportSession
from importer_publikacji.providers import (
    get_available_providers,
    get_providers_metadata,
)
from importer_publikacji.providers.crossref import CrossRefProvider
from importer_publikacji.providers.datacite import (
    API_URL,
    DataCiteProvider,
    normalizuj_identyfikator,
    publikacja_z_danych_datacite,
    rozpoznaj_arxiv,
)

from ._datacite_provider_samples import (
    ARXIV_DOI,
    ODPOWIEDZ_404,
    SAMPLE_ARTYKUL_REPOD,
    SAMPLE_ARXIV,
    SAMPLE_ARXIV_STARY,
    SAMPLE_ZENODO_DATASET,
    ZENODO_DOI,
    mock_response,
)

_REQUESTS_GET = "importer_publikacji.providers.datacite.requests.get"


# --- Rejestracja ---------------------------------------------------------------


def test_datacite_zarejestrowany_i_widoczny_na_kafelkach():
    assert "DataCite" in get_available_providers()
    meta = get_providers_metadata()["DataCite"]
    assert meta["identifier_label"] == "DOI albo identyfikator arXiv"
    assert "arXiv" in meta["choice_label"]
    assert meta["icon"] == "fi-archive"


# --- Normalizacja identyfikatorów ---------------------------------------------


@pytest.mark.parametrize(
    "wejscie,oczekiwany",
    [
        ("2401.12345", "10.48550/arxiv.2401.12345"),
        ("2401.12345v2", "10.48550/arxiv.2401.12345"),
        ("0704.0001", "10.48550/arxiv.0704.0001"),
        ("arXiv:2401.12345", "10.48550/arxiv.2401.12345"),
        ("arxiv: 2401.12345v3", "10.48550/arxiv.2401.12345"),
        ("  hep-th/9901001  ", "10.48550/arxiv.hep-th/9901001"),
        ("hep-th/9901001v2", "10.48550/arxiv.hep-th/9901001"),
        ("math.GT/0309136", "10.48550/arxiv.math/0309136"),
        ("https://arxiv.org/abs/2401.12345", "10.48550/arxiv.2401.12345"),
        ("https://arxiv.org/abs/2401.12345v2", "10.48550/arxiv.2401.12345"),
        ("http://arxiv.org/pdf/2401.12345v1.pdf", "10.48550/arxiv.2401.12345"),
        ("https://www.arxiv.org/abs/hep-th/9711200", "10.48550/arxiv.hep-th/9711200"),
        ("https://arxiv.org/abs/2401.12345?context=cs", "10.48550/arxiv.2401.12345"),
        ("10.48550/arXiv.2401.12345", "10.48550/arxiv.2401.12345"),
        ("10.48550/arXiv.2401.12345v2", "10.48550/arxiv.2401.12345"),
        ("https://doi.org/10.48550/arXiv.2401.12345", "10.48550/arxiv.2401.12345"),
        ("10.5281/zenodo.15706117", "10.5281/zenodo.15706117"),
        ("doi:10.18150/ABCDEF", "10.18150/abcdef"),
        ("https://doi.org/10.6084/m9.figshare.123", "10.6084/m9.figshare.123"),
    ],
)
def test_normalizacja_identyfikatorow(wejscie, oczekiwany):
    assert normalizuj_identyfikator(wejscie) == oczekiwany
    assert DataCiteProvider().validate_identifier(wejscie) == oczekiwany


@pytest.mark.parametrize(
    "wejscie",
    ["", "   ", None, "Tytuł jakiejś pracy", "12345", "https://example.com/x"],
)
def test_normalizacja_odrzuca_smieci(wejscie):
    assert normalizuj_identyfikator(wejscie) is None


def test_komunikat_o_blednym_identyfikatorze():
    komunikat = DataCiteProvider().identifier_error("cokolwiek")
    assert "„cokolwiek”" in komunikat
    assert "arXiv" in komunikat


def test_rozpoznaj_arxiv_nie_bierze_doi():
    assert rozpoznaj_arxiv("10.5281/zenodo.1") is None
    assert rozpoznaj_arxiv("arXiv:2401.12345v2") == "2401.12345"


# --- Mapowanie pól -------------------------------------------------------------


def test_mapowanie_preprintu_arxiv():
    pub = publikacja_z_danych_datacite(SAMPLE_ARXIV)

    assert pub.title == "Uczenie głębokich sieci resztkowych"
    assert pub.doi == ARXIV_DOI
    assert pub.year == 2024
    assert pub.publication_type == "posted-content"
    assert pub.publisher == "arXiv"
    assert pub.language == "en"
    assert pub.abstract == "Przedstawiamy metodę uczenia sieci."
    assert pub.url == "https://arxiv.org/abs/2401.01234"
    assert pub.license_url == "https://creativecommons.org/licenses/by/4.0/legalcode"
    # Klasyfikacja dziedzin OECD (FOS) to nie słowa kluczowe.
    assert pub.keywords == ["Machine Learning (cs.LG)"]
    assert pub.authors == [
        {"family": "Kowalska", "given": "Anna", "orcid": "0000-0002-1825-0097"},
        {"family": "Nowak", "given": "Piotr", "orcid": ""},
    ]
    assert pub.source_title is None
    assert pub.extra["arxiv_id"] == "2401.01234"
    # Wersja wydawnicza w czasopiśmie — informacja dla redaktora.
    assert pub.extra["wersje_wydawnicze"] == ["10.1103/physrevd.110.012345"]
    assert any("wersję wydawniczą" in u for u in pub.extra["uwagi_dostawcy"])
    # raw_data to cała odpowiedź — heurystyka „dane CrossRef” jej nie łapie.
    assert pub.raw_data is SAMPLE_ARXIV


def test_stary_rekord_arxiv_typu_text_to_preprint():
    pub = publikacja_z_danych_datacite(SAMPLE_ARXIV_STARY)

    assert pub.publication_type == "posted-content"
    assert pub.year == 1997
    assert pub.authors == [{"family": "Maldacena", "given": "Juan M.", "orcid": ""}]
    # Licencja arXiv nie jest CC, ale to jedyny adres — zostaje.
    assert pub.license_url == "http://arxiv.org/licenses/assumed-1991-2003/"
    assert pub.extra["wersje_wydawnicze"] == ["10.1023/a:1026654312961"]


def test_mapowanie_zbioru_danych_zenodo():
    pub = publikacja_z_danych_datacite(SAMPLE_ZENODO_DATASET)

    assert pub.doi == ZENODO_DOI
    assert pub.year == 2025
    # Zbiór danych nie ma charakteru formalnego w BPP: typ „other”
    # i ostrzeżenie dla redaktora.
    assert pub.publication_type == "other"
    uwagi = " ".join(pub.extra["uwagi_dostawcy"])
    assert "zbiór danych" in uwagi
    assert "10.1111/aae.12225" in uwagi
    # Instytucja jako twórca pominięta; osoba bez nameType z „Nazwisko, Imię”.
    assert pub.authors == [
        {"family": "Dąbrowska", "given": "Stefania", "orcid": "0000-0003-4073-6621"},
        {"family": "Wiśniewski", "given": "Tomasz", "orcid": ""},
    ]
    # Concept DOI Zenodo (ten sam prefiks) to nie wersja wydawnicza.
    assert "wersje_wydawnicze" not in pub.extra
    assert pub.extra["uzupelnia"] == ["10.1111/aae.12225"]
    # Licencja CC wygrywa z „info:eu-repo/semantics/openAccess”.
    assert pub.license_url == "https://creativecommons.org/licenses/by/4.0/legalcode"
    assert pub.keywords == ["archeologia", "Oman"]


def test_mapowanie_artykulu_z_kontenerem():
    pub = publikacja_z_danych_datacite(SAMPLE_ARTYKUL_REPOD)

    assert pub.publication_type == "journal-article"
    assert pub.doi == "10.18150/abcdef"
    assert pub.title == "Raport z badań: wyniki wstępne"
    assert pub.publisher == "RepOD"
    assert pub.source_title == "Przegląd Badawczy"
    assert pub.issn == "1234-5678"
    assert (pub.volume, pub.issue, pub.pages) == ("12", "3", "45-67")
    assert pub.license_url is None
    # Redaktor artykułu nie trafia do autorów (tylko książki mają własnych).
    assert pub.authors == [
        {"family": "Zieliński", "given": "Marek", "orcid": ""},
        {"family": "Lis", "given": "Ewa", "orcid": ""},
    ]
    assert "uwagi_dostawcy" not in pub.extra


def test_redaktorzy_ksiazki_dolaczeni():
    from bpp.const import TO_REDAKTOR

    dane = {
        "data": {
            "attributes": {
                **SAMPLE_ARTYKUL_REPOD["data"]["attributes"],
                "types": {"resourceTypeGeneral": "Book"},
            }
        }
    }
    pub = publikacja_z_danych_datacite(dane)
    assert pub.publication_type == "book"
    assert pub.authors[0]["family"] == "Redaktorska"
    assert pub.authors[0]["typ_ogolny"] == TO_REDAKTOR


@pytest.mark.parametrize(
    "typ_ogolny,typ_szczegolowy,oczekiwany",
    [
        ("Preprint", "", "posted-content"),
        ("JournalArticle", "", "journal-article"),
        ("BookChapter", "", "book-chapter"),
        ("ConferencePaper", "", "proceedings-article"),
        ("Report", "", "report"),
        ("Dissertation", "", "dissertation"),
        ("Text", "Journal article", "journal-article"),
        ("Text", "Preprint", "posted-content"),
        ("Text", "Book chapter", "book-chapter"),
        ("Text", "Coś innego", "other"),
        ("Software", "", "other"),
        ("Dataset", "", "other"),
    ],
)
def test_mapowanie_typow(typ_ogolny, typ_szczegolowy, oczekiwany):
    dane = {
        "data": {
            "attributes": {
                "doi": "10.5281/zenodo.1",
                "titles": [{"title": "T"}],
                "types": {
                    "resourceTypeGeneral": typ_ogolny,
                    "resourceType": typ_szczegolowy,
                },
            }
        }
    }
    assert publikacja_z_danych_datacite(dane).publication_type == oczekiwany


def test_oprogramowanie_z_ostrzezeniem():
    dane = {
        "data": {
            "attributes": {
                "doi": "10.5281/zenodo.2",
                "titles": [{"title": "Pakiet"}],
                "types": {"resourceTypeGeneral": "Software"},
            }
        }
    }
    uwagi = publikacja_z_danych_datacite(dane).extra["uwagi_dostawcy"]
    assert "oprogramowanie" in uwagi[0]


def test_rekord_bez_tytulu_odrzucony():
    assert (
        publikacja_z_danych_datacite({"data": {"attributes": {"titles": []}}}) is None
    )
    assert publikacja_z_danych_datacite({"errors": []}) is None


# --- Pobieranie (HTTP zamockowane) ---------------------------------------------


@patch(_REQUESTS_GET)
def test_fetch_arxiv_pyta_o_doi_bez_wersji(mock_get):
    mock_get.return_value = mock_response(SAMPLE_ARXIV)

    pub = DataCiteProvider().fetch("https://arxiv.org/abs/2401.01234v2")

    assert pub.doi == ARXIV_DOI
    (url,), kwargs = mock_get.call_args
    assert url == API_URL + "10.48550/arxiv.2401.01234"
    assert kwargs["timeout"] == 15
    assert kwargs["headers"]["Accept"] == "application/vnd.api+json"


@patch(_REQUESTS_GET)
def test_fetch_404_arxiv(mock_get):
    mock_get.return_value = mock_response(ODPOWIEDZ_404, status_code=404)
    provider = DataCiteProvider()

    assert provider.fetch("2401.99999") is None
    assert provider.komunikat_braku.startswith(
        "DataCite nie zna pracy arXiv „2401.99999”"
    )


@patch(_REQUESTS_GET)
def test_fetch_404_doi(mock_get):
    mock_get.return_value = mock_response(ODPOWIEDZ_404, status_code=404)
    provider = DataCiteProvider()

    assert provider.fetch("10.5281/zenodo.0") is None
    assert "DataCite nie zna numeru DOI „10.5281/zenodo.0”" in (
        provider.komunikat_braku
    )
    assert "CrossRef" in provider.komunikat_braku


@pytest.mark.parametrize(
    "blad,fragment",
    [
        (requests.ConnectTimeout("timeout"), "nie odpowiedział"),
        (requests.ConnectionError("brak sieci"), "Nie udało się połączyć"),
    ],
)
def test_fetch_blad_sieci(blad, fragment):
    provider = DataCiteProvider()
    with (
        patch(_REQUESTS_GET, side_effect=blad),
        patch("importer_publikacji.bledy_polaczenia.capture_exception") as zgloszenie,
    ):
        assert provider.fetch("10.5281/zenodo.1") is None

    assert fragment in provider.komunikat_braku
    assert "DataCite" in provider.komunikat_braku
    zgloszenie.assert_called_once()


def test_fetch_blad_serwera_500():
    provider = DataCiteProvider()
    with (
        patch(_REQUESTS_GET, return_value=mock_response({}, status_code=500)),
        patch("importer_publikacji.bledy_polaczenia.capture_exception"),
    ):
        assert provider.fetch("10.5281/zenodo.1") is None
    assert "DataCite" in provider.komunikat_braku
    assert "HTTPError" in provider.komunikat_braku


@patch(_REQUESTS_GET)
def test_fetch_smieci_nie_pyta_serwera(mock_get):
    provider = DataCiteProvider()
    assert provider.fetch("to nie jest identyfikator") is None
    mock_get.assert_not_called()
    assert "arXiv" in provider.komunikat_braku


# --- Podpowiedź w CrossRef -----------------------------------------------------


@pytest.mark.django_db
def test_crossref_podpowiada_datacite_dla_doi_zenodo():
    with patch(
        "crossref_bpp.models.CrossrefAPICacheManager.api_get_by_doi",
        return_value=None,
    ):
        provider = CrossRefProvider()
        assert provider.fetch("10.5281/zenodo.15706117") is None
    assert provider.komunikat_braku.startswith(
        "CrossRef nie zna numeru DOI „10.5281/zenodo.15706117”"
    )
    assert "Zenodo" in provider.komunikat_braku
    assert "wybierz źródło DataCite" in provider.komunikat_braku


@pytest.mark.django_db
def test_crossref_nie_pyta_o_identyfikator_arxiv():
    with patch("crossref_bpp.models.CrossrefAPICacheManager.api_get_by_doi") as api:
        provider = CrossRefProvider()
        assert provider.fetch("arXiv:2401.12345") is None
    api.assert_not_called()
    assert "identyfikator arXiv" in provider.komunikat_braku
    assert "DataCite" in provider.komunikat_braku


@pytest.mark.django_db
def test_crossref_zwykly_nieznany_doi_bez_podpowiedzi():
    with patch(
        "crossref_bpp.models.CrossrefAPICacheManager.api_get_by_doi",
        return_value=None,
    ):
        provider = CrossRefProvider()
        provider.fetch("10.3846/tede.2026.2554")
    assert "DataCite" not in provider.komunikat_braku


# --- Kreator: uwagi dostawcy w kroku weryfikacji -------------------------------


@pytest.mark.django_db
def test_uwagi_dostawcy_zapisane_i_widoczne_w_weryfikacji(
    importer_client, importer_user
):
    from importer_publikacji.tasks import _store_normalized_data

    sesja = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="DataCite",
        identifier=ARXIV_DOI,
        raw_data={},
        normalized_data={},
        status=ImportSession.Status.FETCHED,
    )
    _store_normalized_data(sesja, publikacja_z_danych_datacite(SAMPLE_ARXIV))
    sesja.save()

    tresc = importer_client.get(
        reverse("importer_publikacji:verify", kwargs={"session_id": sesja.pk})
    ).content.decode()

    assert 'id="uwagi-dostawcy"' in tresc
    assert "10.1103/physrevd.110.012345" in tresc
    # Surowe dane DataCite nie są brane za rekord CrossRef.
    assert "Kategoryzacja p&oacute;l z API" not in tresc
