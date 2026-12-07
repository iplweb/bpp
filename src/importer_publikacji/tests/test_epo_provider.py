"""Dostawca „EPO” — patent po numerze publikacji z EPO OPS (HTTP mockowany).

Próbki XML w ``_epo_provider_samples``. Token OAuth2 też mockowany; klucz
i sekret w ustawieniach są fałszywe i sklejane z kawałków (GitGuardian).
"""

from unittest.mock import patch

import pytest
import requests

from importer_publikacji.providers import (
    get_available_providers,
    get_provider,
    get_providers_metadata,
)
from importer_publikacji.providers.epo import (
    NAZWA,
    EpoProvider,
    NumerPatentu,
    normalizuj_numer,
    rozdziel_osobe,
)

from ._epo_provider_samples import (
    TOKEN,
    XML_404,
    XML_EP_A1,
    XML_EP_A1_I_B1,
    XML_EP_B1,
    XML_PL_B1,
    XML_PL_Y1,
    XML_TYLKO_DE,
    odpowiedz,
    odpowiedz_tokenu,
)

_POST = "importer_publikacji.providers.epo.requests.post"
_GET = "importer_publikacji.providers.epo.requests.get"


@pytest.fixture
def epo_skonfigurowane(settings):
    settings.EPO_OPS_KEY = "klucz" + "-testowy"
    settings.EPO_OPS_SECRET = "sek" + "ret-testowy"
    return settings


@pytest.fixture
def bez_epo(settings):
    settings.EPO_OPS_KEY = None
    settings.EPO_OPS_SECRET = None
    return settings


# --- Normalizacja numerów ---------------------------------------------------


@pytest.mark.parametrize(
    "wejscie,oczekiwane",
    [
        ("EP1234567", NumerPatentu("EP", "1234567")),
        ("EP1234567A1", NumerPatentu("EP", "1234567", "A1")),
        ("EP 1 234 567 B1", NumerPatentu("EP", "1234567", "B1")),
        ("  ep1234567b1 ", NumerPatentu("EP", "1234567", "B1")),
        ("EP-1234567-B1", NumerPatentu("EP", "1234567", "B1")),
        ("PL123456B1", NumerPatentu("PL", "123456", "B1")),
        ("PL 123456 B1", NumerPatentu("PL", "123456", "B1")),
        ("PL 71234 Y1", NumerPatentu("PL", "71234", "Y1")),
        ("WO2020123456", NumerPatentu("WO", "2020123456")),
        ("WO 2020/123456 A1", NumerPatentu("WO", "2020123456", "A1")),
        ("WO2004/01234", NumerPatentu("WO", "2004001234")),
        ("US 10,123,456 B2", NumerPatentu("US", "10123456", "B2")),
    ],
)
def test_normalizuj_numer(wejscie, oczekiwane):
    assert normalizuj_numer(wejscie) == oczekiwane


@pytest.mark.parametrize(
    "wejscie", ["", "1234567", "EP", "EP12", "10.1234/abc", "EPX1234567", "E1234567"]
)
def test_normalizuj_numer_odrzuca(wejscie):
    assert normalizuj_numer(wejscie) is None


def test_validate_identifier_zwraca_postac_kanoniczna():
    p = EpoProvider()
    assert p.validate_identifier("EP 1 234 567 B1") == "EP1234567B1"
    assert p.validate_identifier("WO 2020/123456") == "WO2020123456"
    assert p.validate_identifier("nie numer") is None
    assert "EP1234567B1" in p.identifier_error("nie numer")


# --- Konfiguracja ------------------------------------------------------------


def test_dostepny_bez_konfiguracji(bez_epo):
    assert EpoProvider.dostepny() is False
    assert NAZWA not in get_available_providers()
    assert NAZWA not in get_providers_metadata()


def test_dostepny_tylko_z_kluczem_i_sekretem(settings):
    settings.EPO_OPS_KEY = "klucz" + "-testowy"
    settings.EPO_OPS_SECRET = None
    assert EpoProvider.dostepny() is False


def test_dostepny_z_konfiguracja(epo_skonfigurowane):
    assert EpoProvider.dostepny() is True
    assert NAZWA in get_available_providers()
    meta = get_providers_metadata()[NAZWA]
    assert meta["identifier_label"] == "Numer publikacji patentu"
    assert isinstance(get_provider(NAZWA), EpoProvider)


@patch(_GET)
@patch(_POST)
def test_fetch_bez_konfiguracji_nie_odpytuje_epo(mock_post, mock_get, bez_epo):
    p = EpoProvider()
    assert p.fetch("EP1234567B1") is None
    assert "administrator" in p.komunikat_braku
    mock_post.assert_not_called()
    mock_get.assert_not_called()


# --- Mapowanie pól -------------------------------------------------------------


@patch(_GET)
@patch(_POST)
def test_fetch_ep_b1_mapowanie_pol(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(200, XML_EP_B1)

    pub = EpoProvider().fetch("EP 1 234 567 B1")

    assert pub is not None
    # Z kodem rodzaju — format docdb.
    url = mock_get.call_args.args[0]
    assert url.endswith("/publication/docdb/EP.1234567.B1/biblio")
    assert mock_get.call_args.kwargs["headers"]["Authorization"] == f"Bearer {TOKEN}"
    # Token: Basic auth klucz:sekret, client credentials.
    assert mock_post.call_args.kwargs["data"] == {"grant_type": "client_credentials"}
    assert mock_post.call_args.kwargs["auth"] == (
        epo_skonfigurowane.EPO_OPS_KEY,
        epo_skonfigurowane.EPO_OPS_SECRET,
    )

    assert pub.publication_type == "patent"
    assert pub.title == "Method for producing an active substance"
    assert pub.language == "en"
    assert pub.year == 2021
    assert pub.patent_number == "EP18765432"
    assert pub.filing_date == "2018-03-15"
    assert pub.patent_grant_number == "EP1234567"
    assert pub.grant_date == "2021-06-09"
    assert pub.patent_type == "wynalazek"
    assert pub.patent_holder == "Uniwersytet Medyczny w Lublinie; ACME Sp. z o.o."
    assert pub.jurisdiction == "Europejski Urząd Patentowy (EP)"
    assert pub.abstract == "The invention relates to a method for producing a drug."
    assert "EP1234567B1" in pub.url
    assert pub.extra["numer_publikacji"] == "EP1234567B1"
    assert pub.raw_data["xml"] == XML_EP_B1


@patch(_GET)
@patch(_POST)
def test_fetch_tworcy_jako_autorzy(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(200, XML_EP_B1)

    pub = EpoProvider().fetch("EP1234567B1")

    assert pub.authors == [
        {"family": "Nowak", "given": "Jan"},
        {"family": "Kowalska-Wiśniewska", "given": "Anna Maria"},
        # Tylko zapis epodoc (bez przecinka, z kodem kraju).
        {"family": "Żółw", "given": "Piotr"},
    ]


@pytest.mark.parametrize(
    "nazwa,oczekiwane",
    [
        ("NOWAK, Jan", {"family": "Nowak", "given": "Jan"}),
        ("NOWAK JAN [PL]", {"family": "Nowak", "given": "Jan"}),
        ("Nowak, Jan", {"family": "Nowak", "given": "Jan"}),
        ("ŁUKASIEWICZ, ŁUKASZ,", {"family": "Łukasiewicz", "given": "Łukasz"}),
        ("McDONALD, Ronald", {"family": "McDONALD", "given": "Ronald"}),
        ("VAN DER BERG, Jan", {"family": "Van Der Berg", "given": "Jan"}),
        ("KOWALSKI", {"family": "Kowalski", "given": ""}),
        ("", None),
        (" [PL]", None),
    ],
)
def test_rozdziel_osobe(nazwa, oczekiwane):
    assert rozdziel_osobe(nazwa) == oczekiwane


@patch(_GET)
@patch(_POST)
def test_fetch_tytul_polski_ma_pierwszenstwo(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(200, XML_PL_B1)

    pub = EpoProvider().fetch("PL234567B1")

    assert pub.title == "Sposób wytwarzania substancji czynnej"
    assert pub.language == "pl"
    assert pub.jurisdiction == "Polska (PL)"
    assert pub.patent_number == "PL18765432"
    assert pub.patent_grant_number == "PL234567"


@patch(_GET)
@patch(_POST)
def test_fetch_tytul_w_innym_jezyku_gdy_brak_pl_i_en(
    mock_post, mock_get, epo_skonfigurowane
):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(200, XML_TYLKO_DE)

    pub = EpoProvider().fetch("EP1234567A1")

    assert pub.title == "Verfahren zur Herstellung"
    assert pub.language == "de"


@patch(_GET)
@patch(_POST)
def test_fetch_zgloszenie_a1_bez_danych_udzielenia(
    mock_post, mock_get, epo_skonfigurowane
):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(200, XML_EP_A1)

    pub = EpoProvider().fetch("EP1234567A1")

    assert pub.patent_number == "EP18765432"
    assert pub.filing_date == "2018-03-15"
    assert pub.patent_grant_number is None
    assert pub.grant_date is None
    assert pub.year == 2019


@patch(_GET)
@patch(_POST)
def test_fetch_bez_kodu_rodzaju_epodoc_i_wybor_udzielonego(
    mock_post, mock_get, epo_skonfigurowane
):
    """Bez kodu rodzaju OPS zwraca A1 i B1 — bierzemy udzielony patent."""
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(200, XML_EP_A1_I_B1)

    pub = EpoProvider().fetch("EP1234567")

    assert mock_get.call_args.args[0].endswith("/publication/epodoc/EP1234567/biblio")
    assert pub.extra["numer_publikacji"] == "EP1234567B1"
    assert pub.patent_grant_number == "EP1234567"
    assert pub.grant_date == "2021-06-09"


@patch(_GET)
@patch(_POST)
def test_fetch_z_kodem_a1_bierze_zgloszenie(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(200, XML_EP_A1_I_B1)

    pub = EpoProvider().fetch("EP1234567A1")

    assert pub.extra["numer_publikacji"] == "EP1234567A1"
    assert pub.patent_grant_number is None


@patch(_GET)
@patch(_POST)
def test_fetch_wzor_uzytkowy(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(200, XML_PL_Y1)

    pub = EpoProvider().fetch("PL71234Y1")

    assert pub.patent_type == "wzór użytkowy"
    assert pub.patent_grant_number == "PL71234"


# --- Błędy -------------------------------------------------------------------


@patch(_GET)
@patch(_POST)
def test_fetch_404(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(404, XML_404)

    p = EpoProvider()
    assert p.fetch("EP9999999B1") is None
    assert "nie zna publikacji EP9999999B1" in p.komunikat_braku


@patch(_GET)
@patch(_POST)
def test_fetch_bez_rodzaju_404_probuje_docdb(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.side_effect = [odpowiedz(400, "bad"), odpowiedz(200, XML_EP_A1)]

    pub = EpoProvider().fetch("EP1234567")

    assert pub is not None
    assert mock_get.call_args.args[0].endswith("/publication/docdb/EP.1234567/biblio")


@patch(_GET)
@patch(_POST)
def test_fetch_limit_tygodniowy(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(
        403,
        "<fault><message>This request has been rejected</message></fault>",
        headers={
            "X-Rejection-Reason": "RegisteredQuotaPerWeek",
            "X-Throttling-Control": "overloaded (retrieval=black:0)",
        },
    )

    p = EpoProvider()
    assert p.fetch("EP1234567B1") is None
    assert "Wyczerpano limit" in p.komunikat_braku
    assert "RegisteredQuotaPerWeek" in p.komunikat_braku
    assert len(p.komunikat_braku) <= 255


@patch(_GET)
@patch(_POST)
def test_fetch_ograniczenie_ruchu(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(
        403, "", headers={"X-Throttling-Control": "busy (retrieval=red:0)"}
    )

    p = EpoProvider()
    assert p.fetch("EP1234567B1") is None
    assert "ogranicza liczbę zapytań" in p.komunikat_braku
    assert "retrieval=red:0" in p.komunikat_braku


@patch(_GET)
@patch(_POST)
def test_fetch_blad_sieci(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.side_effect = requests.ConnectTimeout("timeout")

    p = EpoProvider()
    assert p.fetch("EP1234567B1") is None
    assert "EPO OPS" in p.komunikat_braku
    assert "ConnectTimeout" in p.komunikat_braku


@patch(_GET)
@patch(_POST)
def test_fetch_blad_sieci_przy_tokenie(mock_post, mock_get, epo_skonfigurowane):
    mock_post.side_effect = requests.ConnectionError("brak sieci")

    p = EpoProvider()
    assert p.fetch("EP1234567B1") is None
    assert "Nie udało się połączyć z EPO OPS" in p.komunikat_braku
    mock_get.assert_not_called()


@patch(_GET)
@patch(_POST)
def test_fetch_zly_klucz(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz(401, '{"error":"invalid_client"}')

    p = EpoProvider()
    assert p.fetch("EP1234567B1") is None
    assert "odrzucił klucz" in p.komunikat_braku
    assert len(p.komunikat_braku) <= 255
    mock_get.assert_not_called()


@patch(_GET)
@patch(_POST)
def test_fetch_blad_serwera(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(503, "")

    p = EpoProvider()
    assert p.fetch("EP1234567B1") is None
    assert "HTTP 503" in p.komunikat_braku


@patch(_GET)
@patch(_POST)
def test_fetch_odrzuca_xml_z_dtd(mock_post, mock_get, epo_skonfigurowane):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(
        200, '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>'
    )

    p = EpoProvider()
    assert p.fetch("EP1234567B1") is None
    assert "DTD" in p.komunikat_braku


# --- Token w cache ------------------------------------------------------------


@pytest.fixture
def cache_lokalny(settings):
    settings.CACHES = {
        **settings.CACHES,
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "epo-testy",
        },
    }
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@patch(_GET)
@patch(_POST)
def test_token_z_cache(mock_post, mock_get, epo_skonfigurowane, cache_lokalny):
    mock_post.return_value = odpowiedz_tokenu()
    mock_get.return_value = odpowiedz(200, XML_EP_B1)

    EpoProvider().fetch("EP1234567B1")
    EpoProvider().fetch("EP1234567B1")

    assert mock_post.call_count == 1
    assert mock_get.call_count == 2


@patch(_GET)
@patch(_POST)
def test_wygasly_token_odswiezany_raz(
    mock_post, mock_get, epo_skonfigurowane, cache_lokalny
):
    nowy = "nowy" + "-token"
    mock_post.side_effect = [odpowiedz_tokenu(), odpowiedz_tokenu(token=nowy)]
    mock_get.side_effect = [
        odpowiedz(400, "<fault>invalid_access_token</fault>"),
        odpowiedz(200, XML_EP_B1),
    ]

    pub = EpoProvider().fetch("EP1234567B1")

    assert pub is not None
    assert mock_post.call_count == 2
    assert mock_get.call_args.kwargs["headers"]["Authorization"] == f"Bearer {nowy}"
