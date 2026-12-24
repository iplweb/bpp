"""Odpowiedzi ``/oai/`` zgodne ze schematami OAI-PMH 2.0 i oai_dc (bez sieci)."""

from functools import partial
from pathlib import Path

import pytest
from django.urls import reverse
from lxml import etree
from moai.server import FeedConfig

import cerif_export.tests
from bpp.tests.test_views.oai_pomoc import charakter_w_oai, ident, token
from bpp.tests.util import any_ciagle

KATALOG = Path(__file__).parent / "xsd_oai"
KATALOG_CERIF = Path(cerif_export.tests.__file__).parent / "xsd"

SCHEMATY = {
    "http://www.openarchives.org/OAI/2.0/OAI-PMH.xsd": KATALOG_CERIF / "OAI-PMH.xsd",
    "http://www.openarchives.org/OAI/2.0/oai_dc.xsd": KATALOG / "oai_dc.xsd",
    "http://dublincore.org/schemas/xmls/simpledc20021212.xsd": (
        KATALOG / "simpledc20021212.xsd"
    ),
    "http://www.w3.org/2001/03/xml.xsd": KATALOG_CERIF / "cached" / "xml.xsd",
}


class _TylkoLokalne(etree.Resolver):
    def resolve(self, url, public_id, context):
        if url in SCHEMATY:
            return self.resolve_filename(str(SCHEMATY[url]), context)
        if "://" in url:
            raise AssertionError(f"Brak lokalnej kopii schematu {url}")
        return None


@pytest.fixture(scope="module")
def schemat():
    parser = etree.XMLParser(no_network=True)
    parser.resolvers.add(_TylkoLokalne())
    return etree.XMLSchema(etree.parse(str(KATALOG / "oai-pmh-z-oai-dc.xsd"), parser))


@pytest.fixture
def prace(uczelnia, monkeypatch):
    """Cztery prace po dwie na stronę — odpowiedź ma ``resumptionToken``."""
    monkeypatch.setattr("bpp.views.oai.FeedConfig", partial(FeedConfig, batch_size=2))
    prace = [
        any_ciagle(
            charakter_formalny=charakter_w_oai(),
            tytul_oryginalny=f"Żółć & <i>jaźń</i> {i}",
            www="https://example.org/?a=1&b=2",
            slowa_kluczowe_eng=["cancer"],
        )
        for i in range(4)
    ]
    for praca in prace:
        praca.slowa_kluczowe.add("rak", "serce")
    return prace


def _zwaliduj(schemat, client, argumenty):
    res = client.get(reverse("bpp:oai"), argumenty)
    dokument = etree.fromstring(res.content)
    bledy = [] if schemat.validate(dokument) else list(schemat.error_log)
    assert not bledy, "\n".join(map(str, bledy))
    return dokument


@pytest.mark.django_db
@pytest.mark.parametrize(
    "argumenty",
    [
        pytest.param(
            {"verb": "Identify"},
            marks=pytest.mark.xfail(
                strict=True,
                reason="Identify nie podaje wymaganego adminEmail — adres będzie "
                "publiczny, więc czeka na decyzję.",
            ),
        ),
        {"verb": "ListMetadataFormats"},
        {"verb": "ListSets"},
        {"verb": "ListIdentifiers", "metadataPrefix": "oai_dc"},
        {"verb": "ListRecords", "metadataPrefix": "oai_dc", "from": "2020-01-01"},
        {"verb": "Zly"},
        {"verb": "ListRecords"},
        {"verb": "ListRecords", "resumptionToken": "smiec"},
        {"verb": "ListRecords", "metadataPrefix": "mods"},
        {"verb": "ListRecords", "metadataPrefix": "oai_dc", "until": "2000-01-01"},
        {"verb": "GetRecord", "metadataPrefix": "oai_dc", "identifier": "smiec"},
    ],
    ids=lambda argumenty: "-".join(argumenty.values()),
)
def test_odpowiedz_zgodna_ze_schematem(schemat, prace, client, argumenty):
    _zwaliduj(schemat, client, argumenty)


@pytest.mark.django_db
def test_get_record_zgodny_ze_schematem(schemat, prace, client):
    _zwaliduj(
        schemat,
        client,
        {
            "verb": "GetRecord",
            "metadataPrefix": "oai_dc",
            "identifier": ident(prace[0]),
        },
    )


@pytest.mark.django_db
def test_strona_z_tokenu_zgodna_ze_schematem(schemat, prace, client):
    pierwsza = _zwaliduj(
        schemat, client, {"verb": "ListRecords", "metadataPrefix": "oai_dc"}
    )
    assert token(pierwsza)
    druga = _zwaliduj(
        schemat, client, {"verb": "ListRecords", "resumptionToken": token(pierwsza)}
    )
    assert token(druga) is None
