"""Prawdziwy klient OAI-PMH pobiera ``/oai/`` po HTTP z działającego serwera."""

import re
from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse
from oaipmh.client import Client
from oaipmh.error import NoRecordsMatchError
from oaipmh.metadata import MetadataRegistry, oai_dc_reader

from bpp.tests.test_views.oai_pomoc import charakter_w_oai, ident
from bpp.tests.util import any_ciagle

# Serwer działa w osobnym procesie, więc partii (100) nie da się tu podmienić.
ILE = 105


@pytest.fixture
def prace(transactional_db, uczelnia):
    charakter = charakter_w_oai()
    prace = [
        any_ciagle(charakter_formalny=charakter, tytul_oryginalny=f"Żółta praca {i}")
        for i in range(ILE)
    ]
    prace[0].slowa_kluczowe.add("rak płuca")
    prace[0].slowa_kluczowe_eng = ["lung cancer"]
    prace[0].save()
    return prace


@pytest.fixture
def adres(channels_live_server):
    return channels_live_server.url + reverse("bpp:oai")


@pytest.fixture(params=[False, True], ids=["POST", "GET"])
def klient(request, adres):
    rejestr = MetadataRegistry()
    rejestr.registerReader("oai_dc", oai_dc_reader)
    return Client(adres, rejestr, force_http_get=request.param)


def _lokalny(identyfikator):
    """``wydawnictwo_ciagle/12`` — bez nazwy repozytorium (domeny serwera)."""
    return identyfikator.rpartition(":")[2]


def test_klient_oaipmh_pobiera_calosc(prace, klient, adres):
    identify = klient.identify()
    assert identify.baseURL() == adres
    klient.updateGranularity()
    assert [prefiks for prefiks, *_ in klient.listMetadataFormats()] == ["oai_dc"]
    assert [spec for spec, *_ in klient.listSets()] == ["1"]

    oczekiwane = sorted(_lokalny(ident(praca)) for praca in prace)

    naglowki = list(klient.listIdentifiers(metadataPrefix="oai_dc"))
    assert sorted(_lokalny(n.identifier()) for n in naglowki) == oczekiwane

    rekordy = {
        _lokalny(naglowek.identifier()): metadane
        for naglowek, metadane, _ in klient.listRecords(
            metadataPrefix="oai_dc", from_=identify.earliestDatestamp()
        )
    }
    assert sorted(rekordy) == oczekiwane
    pierwszy = rekordy[_lokalny(ident(prace[0]))]
    assert pierwszy.getField("title")[0] == "Żółta praca 0"
    assert pierwszy.getField("subject") == ["rak płuca", "lung cancer"]

    # Żniwo przyrostowe: ``until`` równe najstarszej dacie obejmuje jej rekord.
    najstarsze = klient.listIdentifiers(
        metadataPrefix="oai_dc", until=identify.earliestDatestamp()
    )
    assert _lokalny(ident(prace[1])) in {_lokalny(n.identifier()) for n in najstarsze}

    _, metadane, _ = klient.getRecord(
        metadataPrefix="oai_dc", identifier=naglowki[0].identifier()
    )
    assert metadane.getField("title")


def test_klient_oaipmh_pusty_zakres(prace, klient):
    with pytest.raises(NoRecordsMatchError):
        klient.listIdentifiers(
            metadataPrefix="oai_dc",
            until=klient.identify().earliestDatestamp().replace(year=2000),
        )


def test_komenda_oai_all_pobiera_calosc(prace, adres):
    out = StringIO()
    call_command("oai_all", url=adres, do="2999-01-01", stdout=out)
    assert re.search(rf"Zakończono: {ILE} rekordów w 2 żądaniach", out.getvalue())
