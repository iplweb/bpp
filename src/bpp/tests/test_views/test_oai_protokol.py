"""Protokół OAI-PMH na ``/oai/``: czasowniki, błędy, stronicowanie i daty."""

import datetime
from functools import partial

import pytest
from django.test import Client
from django.urls import reverse
from lxml import etree
from moai.server import FeedConfig

from bpp.tests.test_views.oai_pomoc import (
    NS,
    charakter_w_oai,
    ident,
    identyfikatory,
    kod_bledu,
    lista,
    oai,
    token,
    ustaw_date_zmiany,
)
from bpp.tests.util import any_ciagle

LISTY = ["ListIdentifiers", "ListRecords"]


def _utc(*args):
    return datetime.datetime(*args, tzinfo=datetime.UTC)


def _praca(kiedy=None):
    praca = any_ciagle(charakter_formalny=charakter_w_oai())
    if kiedy is not None:
        ustaw_date_zmiany(praca, kiedy)
    return praca


@pytest.fixture
def praca(uczelnia):
    return _praca(_utc(2024, 5, 10, 12, 30, 15, 500000))


# --- czasowniki -----------------------------------------------------------


@pytest.mark.django_db
def test_identify(praca, client):
    identify = oai(client, verb="Identify").find("oai:Identify", NS)
    pola = {
        nazwa: identify.findtext(f"oai:{nazwa}", namespaces=NS)
        for nazwa in (
            "repositoryName",
            "baseURL",
            "protocolVersion",
            "earliestDatestamp",
            "deletedRecord",
            "granularity",
        )
    }
    assert pola == {
        "repositoryName": "bpp",
        "baseURL": "http://testserver/bpp/oai/",
        "protocolVersion": "2.0",
        "earliestDatestamp": "2024-05-10T12:30:15Z",
        "deletedRecord": "transient",
        "granularity": "YYYY-MM-DDThh:mm:ssZ",
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    "administratorzy,nadawca,adres",
    [
        ([("Admin", "admin@example.org")], "bpp@example.org", "admin@example.org"),
        ([], "Bibliografia <bpp@example.org>", "bpp@example.org"),
        # tak wygląda ADMINS przy pustej zmiennej środowiskowej
        ([("", "")], "bpp@example.org", "bpp@example.org"),
    ],
)
@pytest.mark.parametrize("url", ["bpp:oai", "cerif_export:oai"])
def test_identify_admin_email(
    uczelnia, client, settings, url, administratorzy, nadawca, adres
):
    """Ten sam adres w ``/oai/`` i ``/cerif-oai/``."""
    settings.ADMINS = administratorzy
    settings.DEFAULT_FROM_EMAIL = nadawca
    korzen = etree.fromstring(client.get(reverse(url), {"verb": "Identify"}).content)
    assert korzen.xpath("//oai:adminEmail/text()", namespaces=NS) == [adres]


@pytest.mark.django_db
def test_list_metadata_formats(uczelnia, client):
    korzen = oai(client, verb="ListMetadataFormats")
    assert korzen.xpath("//oai:metadataPrefix/text()", namespaces=NS) == ["oai_dc"]
    assert korzen.xpath("//oai:metadataNamespace/text()", namespaces=NS) == [
        "http://www.openarchives.org/OAI/2.0/oai_dc/"
    ]


@pytest.mark.django_db
def test_list_sets(uczelnia, client):
    korzen = oai(client, verb="ListSets")
    assert korzen.xpath("//oai:setSpec/text()", namespaces=NS) == ["1"]
    assert korzen.xpath("//oai:setName/text()", namespaces=NS) == ["wszystkie"]


@pytest.mark.django_db
def test_list_identifiers_tylko_naglowki(praca, client):
    korzen = lista(client)
    assert identyfikatory(korzen) == [ident(praca)]
    assert korzen.findtext(".//oai:datestamp", namespaces=NS) == "2024-05-10T12:30:15Z"
    assert korzen.find(".//oai:metadata", NS) is None


@pytest.mark.django_db
def test_list_records_ten_sam_naglowek_i_metadane(praca, client):
    korzen = lista(client, "ListRecords", set="1")
    assert identyfikatory(korzen) == [ident(praca)]
    assert korzen.find(".//oai:metadata", NS) is not None


@pytest.mark.django_db
def test_get_record(praca, client):
    _praca()
    korzen = oai(
        client, verb="GetRecord", metadataPrefix="oai_dc", identifier=ident(praca)
    )
    assert identyfikatory(korzen) == [ident(praca)]


@pytest.mark.django_db
def test_post_bez_tokenu_csrf_dziala_jak_get(praca):
    """Protokół wymaga POST; tak domyślnie pyta np. klient ``oaipmh``."""
    client = Client(enforce_csrf_checks=True)
    res = client.post(
        reverse("bpp:oai"), {"verb": "ListIdentifiers", "metadataPrefix": "oai_dc"}
    )
    assert res.status_code == 200
    assert identyfikatory(etree.fromstring(res.content)) == [ident(praca)]


# --- błędy protokołu ------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "argumenty,kod",
    [
        ({}, "badVerb"),
        ({"verb": "Zly"}, "badVerb"),
        ({"verb": "Zly\x01"}, "badVerb"),
        # nieoficjalny czasownik biblioteki oaipmh
        ({"verb": "GetMetadata"}, "badVerb"),
        ({"verb": "Identify", "obcy": "1"}, "badArgument"),
        ({"verb": "ListRecords"}, "badArgument"),
        ({"verb": "ListIdentifiers"}, "badArgument"),
        ({"verb": "GetRecord", "metadataPrefix": "oai_dc"}, "badArgument"),
        ({"verb": "GetRecord", "identifier": "x"}, "badArgument"),
        (
            {"verb": "ListRecords", "metadataPrefix": "oai_dc", "from": "wczoraj"},
            "badArgument",
        ),
        (
            {"verb": "ListRecords", "metadataPrefix": "oai_dc", "until": "2024-13-01"},
            "badArgument",
        ),
        (
            {
                "verb": "ListRecords",
                "metadataPrefix": "oai_dc",
                "from": "2024-01-01",
                "until": "2024-02-01T00:00:00Z",
            },
            "badArgument",
        ),
        (
            {
                "verb": "ListRecords",
                "metadataPrefix": "oai_dc",
                "resumptionToken": "cursor%3D0",
            },
            "badArgument",
        ),
        ({"verb": "ListRecords", "metadataPrefix": "oai_dc\x01"}, "badArgument"),
        ({"verb": "ListRecords", "metadataPrefix": "mods"}, "cannotDisseminateFormat"),
        (
            {"verb": "ListIdentifiers", "metadataPrefix": "mods"},
            "cannotDisseminateFormat",
        ),
        (
            {"verb": "GetRecord", "metadataPrefix": "mods", "identifier": "x"},
            "cannotDisseminateFormat",
        ),
    ],
)
def test_bledy_protokolu(praca, client, argumenty, kod):
    assert kod_bledu(oai(client, **argumenty)) == kod


@pytest.mark.django_db
@pytest.mark.parametrize(
    "identyfikator",
    [
        "smiec",
        "oai:testserver:wydawnictwo_ciagle/0",
        # poza zakresem kolumny integer
        "oai:testserver:wydawnictwo_ciagle/99999999999999999999",
        # str.isdigit() jest tu prawdą, a int() rzuca wyjątek
        "oai:testserver:wydawnictwo_ciagle/²",
    ],
)
def test_id_does_not_exist(praca, client, identyfikator):
    korzen = oai(
        client, verb="GetRecord", metadataPrefix="oai_dc", identifier=identyfikator
    )
    assert kod_bledu(korzen) == "idDoesNotExist"


@pytest.mark.django_db
@pytest.mark.parametrize("verb", LISTY)
def test_no_records_match(uczelnia, client, verb):
    assert kod_bledu(lista(client, verb)) == "noRecordsMatch"


@pytest.mark.django_db
@pytest.mark.parametrize("verb", LISTY)
@pytest.mark.parametrize(
    "zly_token",
    [
        "",
        "smiec",
        "metadataPrefix=oai_dc",
        "cursor=abc&metadataPrefix=oai_dc",
        "cursor=0",
        "cursor=-5&metadataPrefix=oai_dc",
        "cursor=99999999999999999999999&metadataPrefix=oai_dc",
        "cursor=0&metadataPrefix=oai_dc&obcy=1",
        "cursor=0&metadataPrefix=oai_dc&until=wczoraj",
    ],
)
def test_bad_resumption_token(praca, client, verb, zly_token):
    korzen = oai(client, verb=verb, resumptionToken=zly_token)
    assert kod_bledu(korzen) == "badResumptionToken"


@pytest.mark.django_db
def test_bad_resumption_token_list_sets(uczelnia, client):
    korzen = oai(client, verb="ListSets", resumptionToken="cursor=0&obcy=1")
    assert kod_bledu(korzen) == "badResumptionToken"


@pytest.mark.django_db
@pytest.mark.xfail(
    strict=True,
    reason="Widok ignoruje argument set i oddaje wszystkie rekordy. Odbiorca "
    "z wpisanym na sztywno innym zbiorem przestałby je dostawać — czeka na decyzję.",
)
def test_nieistniejacy_zbior_nie_ma_rekordow(praca, client):
    assert kod_bledu(lista(client, set="nie-ma")) == "noRecordsMatch"


# --- stronicowanie --------------------------------------------------------


@pytest.fixture
def partia_po_3(monkeypatch):
    monkeypatch.setattr("bpp.views.oai.FeedConfig", partial(FeedConfig, batch_size=3))


def _przejdz_wszystko(client, verb, **argumenty):
    """Strony z identyfikatorami, aż do wyczerpania ``resumptionToken``."""
    korzen = lista(client, verb, **argumenty)
    strony = [identyfikatory(korzen)]
    while token(korzen):
        assert len(strony) < 20, "resumptionToken nie ma końca"
        korzen = oai(client, verb=verb, resumptionToken=token(korzen))
        assert kod_bledu(korzen) is None
        strony.append(identyfikatory(korzen))
    return strony


@pytest.mark.django_db
@pytest.mark.parametrize("verb", LISTY)
@pytest.mark.parametrize("ile,rozmiary", [(3, [3]), (4, [3, 1]), (8, [3, 3, 2])])
def test_stronicowanie_kazdy_rekord_raz(
    uczelnia, client, partia_po_3, verb, ile, rozmiary
):
    prace = [_praca(_utc(2024, 1, dzien)) for dzien in range(1, ile + 1)]
    strony = _przejdz_wszystko(client, verb)
    assert [len(strona) for strona in strony] == rozmiary
    # od najnowszych
    assert sum(strony, []) == [ident(praca) for praca in reversed(prace)]


@pytest.mark.django_db
def test_stronicowanie_przy_jednakowej_dacie(uczelnia, client, partia_po_3):
    """Hurtowa zmiana daje wielu rekordom tę samą datę — kolejność musi być stała."""
    prace = [_praca() for _ in range(8)]
    # Zmiana w odwrotnej kolejności: fizyczny układ wierszy ≠ kolejność ``id``.
    for praca in reversed(prace):
        ustaw_date_zmiany(praca, _utc(2024, 1, 1))
    wszystkie = sum(_przejdz_wszystko(client, "ListIdentifiers"), [])
    assert wszystkie == [ident(praca) for praca in prace]


@pytest.mark.django_db
@pytest.mark.parametrize("verb", LISTY)
def test_stronicowanie_pamieta_zakres_dat(uczelnia, client, partia_po_3, verb):
    prace = [_praca(_utc(2024, 1, dzien)) for dzien in range(1, 11)]
    strony = _przejdz_wszystko(client, verb, from_="2024-01-03", until="2024-01-09")
    assert sum(strony, []) == [ident(praca) for praca in reversed(prace[2:9])]


@pytest.mark.django_db
def test_domyslna_partia_to_100(uczelnia, client):
    for _ in range(101):
        _praca()
    strony = _przejdz_wszystko(client, "ListIdentifiers")
    assert [len(strona) for strona in strony] == [100, 1]
    assert len(set(sum(strony, []))) == 101


# --- daty -----------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("verb", LISTY)
@pytest.mark.parametrize(
    "zakres,widoczny",
    [
        # ``praca`` ma datę 2024-05-10T12:30:15.5Z, wydawaną jako …:15Z
        ({"from_": "2024-05-10"}, True),
        ({"from_": "2024-05-11"}, False),
        ({"until": "2024-05-10"}, True),
        ({"until": "2024-05-09"}, False),
        ({"until": "2999-01-01"}, True),
        ({"from_": "2024-05-10", "until": "2024-05-10"}, True),
        ({"from_": "2024-05-11", "until": "2024-05-12"}, False),
        ({"from_": "2024-05-12", "until": "2024-05-01"}, False),
        # godziny liczone w UTC, nie w czasie polskim
        ({"from_": "2024-05-10T12:30:15Z"}, True),
        ({"from_": "2024-05-10T12:30:16Z"}, False),
        ({"until": "2024-05-10T12:30:14Z"}, False),
        # oba końce włącznie: data z nagłówka rekordu musi go znajdować
        ({"until": "2024-05-10T12:30:15Z"}, True),
        ({"from_": "2024-05-10T12:30:15Z", "until": "2024-05-10T12:30:15Z"}, True),
    ],
)
def test_zakres_dat(praca, client, verb, zakres, widoczny):
    korzen = lista(client, verb, **zakres)
    if widoczny:
        assert identyfikatory(korzen) == [ident(praca)]
    else:
        assert kod_bledu(korzen) == "noRecordsMatch"
