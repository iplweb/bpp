"""Prawdziwy klient OAI-PMH pobiera ``/cerif-oai/`` po HTTP z działającego serwera."""

import pytest
from django.urls import reverse
from lxml import etree
from oaipmh.client import Client
from oaipmh.metadata import MetadataRegistry

from bpp.models import Autor, Autor_Jednostka
from bpp.tests.util import any_ciagle
from cerif_export import const

# Serwer działa w osobnym procesie, więc partii (100) nie da się tu podmienić.
ILE = 105


@pytest.fixture
def prace(transactional_db, uczelnia, jednostka, typy_odpowiedzialnosci):
    autor = Autor.objects.create(
        nazwisko="Żółty", imiona="Jan", pokazuj_w_api=True, orcid="0000-0002-1825-0097"
    )
    Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    prace = [any_ciagle(tytul_oryginalny=f"Żółta praca {i}") for i in range(ILE)]
    for praca in prace:
        praca.dodaj_autora(autor, jednostka)
    return prace


@pytest.fixture(params=[False, True], ids=["POST", "GET"])
def klient(request, channels_live_server):
    rejestr = MetadataRegistry()
    # Bez interpretacji CERIF: test dostaje element <metadata>.
    rejestr.registerReader(const.METADATA_PREFIX, lambda element: element)
    adres = channels_live_server.url + reverse("cerif_export:oai")
    return Client(adres, rejestr, force_http_get=request.param)


def _lokalne(naglowki):
    return [naglowek.identifier().rpartition("/")[2] for naglowek in naglowki]


def test_klient_oaipmh_pobiera_cerif(prace, klient):
    identify = klient.identify()
    assert identify.adminEmails()
    klient.updateGranularity()
    assert {spec for spec, *_ in klient.listSets()} == set(const.WSZYSTKIE_SETY)

    wszystkie = _lokalne(klient.listIdentifiers(metadataPrefix=const.METADATA_PREFIX))
    assert len(wszystkie) == len(set(wszystkie))

    rekordy = list(
        klient.listRecords(
            metadataPrefix=const.METADATA_PREFIX,
            set=const.SET_PUBLICATIONS,
            from_=identify.earliestDatestamp(),
        )
    )
    publikacje = _lokalne(naglowek for naglowek, *_ in rekordy)
    assert len(publikacje) == len(set(publikacje))
    assert set(publikacje) <= set(wszystkie)

    tytuly = [
        tytul
        for _, metadane, _ in rekordy
        for tytul in metadane.xpath(
            "c:Publication/c:Title/text()", namespaces={"c": const.NS_CERIF}
        )
    ]
    oczekiwane = {praca.tytul_oryginalny for praca in prace}
    assert oczekiwane <= set(tytuly)
    assert "Żółty" in etree.tostring(rekordy[0][1], encoding="unicode")

    _, metadane, _ = klient.getRecord(
        metadataPrefix=const.METADATA_PREFIX, identifier=rekordy[0][0].identifier()
    )
    assert len(metadane)
