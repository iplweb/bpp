"""``/cerif-oai/`` przez HTTP: niepoprawne żądania i dane nie dają błędu 500."""

import pytest
from django.urls import reverse
from lxml import etree

from bpp.models.wydawnictwo_ciagle import Wydawnictwo_Ciagle
from cerif_export import const
from cerif_export.oai.bledy import NS_PMH

NS = {"oai": NS_PMH, "c": const.NS_CERIF}


@pytest.fixture
def zapytaj(client, uczelnia, settings):
    settings.ALLOWED_HOSTS = ["*"]

    def zapytaj(**argumenty):
        argumenty = {k.rstrip("_"): v for k, v in argumenty.items()}
        res = client.get(
            reverse("cerif_export:oai"), argumenty, HTTP_HOST=uczelnia.site.domain
        )
        assert res.status_code == 200
        return etree.fromstring(res.content)

    return zapytaj


@pytest.mark.django_db
@pytest.mark.parametrize(
    "argumenty,kod",
    [
        ({"verb": "Zly\x01"}, "badVerb"),
        ({"verb": "Identify", "a\x01": "1"}, "badArgument"),
        ({"verb": "ListRecords", "metadataPrefix": "x\x01"}, "badArgument"),
        ({"verb": "ListRecords", "resumptionToken": "x\x00"}, "badArgument"),
        ({"verb": "ListRecords", "resumptionToken": "smiec"}, "badResumptionToken"),
    ],
)
def test_bledne_argumenty(zapytaj, argumenty, kod):
    assert zapytaj(**argumenty).xpath("//oai:error/@code", namespaces=NS) == [kod]


@pytest.mark.django_db
@pytest.mark.parametrize("pk", ["99999999999999999999", "²", "0"])
def test_zly_numer_w_identyfikatorze(
    zapytaj, uczelnia, fabryka_autorow, fabryka_wydawnictw, pk
):
    fabryka_wydawnictw(Wydawnictwo_Ciagle, autor=fabryka_autorow())
    dobry = zapytaj(
        verb="ListIdentifiers",
        metadataPrefix=const.METADATA_PREFIX,
        set=const.SET_PUBLICATIONS,
    ).xpath("//oai:header/oai:identifier/text()", namespaces=NS)[0]
    zly = dobry.rstrip("0123456789") + pk
    assert zly != dobry
    korzen = zapytaj(
        verb="GetRecord", metadataPrefix=const.METADATA_PREFIX, identifier=zly
    )
    assert korzen.xpath("//oai:error/@code", namespaces=NS) == ["idDoesNotExist"]


@pytest.mark.django_db
def test_tytul_ze_znakiem_sterujacym_i_html(
    zapytaj, fabryka_autorow, fabryka_wydawnictw
):
    """Taka praca ma trafić do eksportu, a nie zostać po cichu pominięta."""
    fabryka_wydawnictw(
        Wydawnictwo_Ciagle,
        autor=fabryka_autorow(),
        tytul_oryginalny="Wpływ\x02 <i>E. coli</i> & pH",
    )
    korzen = zapytaj(
        verb="ListRecords",
        metadataPrefix=const.METADATA_PREFIX,
        set=const.SET_PUBLICATIONS,
    )
    tytuly = korzen.xpath("//c:Publication/c:Title/text()", namespaces=NS)
    assert "Wpływ E. coli & pH" in tytuly
