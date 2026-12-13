"""Adres strony pracy w BPP wysyłany do DSpace (źródło ``adres_bpp``).

Domyślnie trafia do ``dc.identifier.bpp`` — ale tylko wtedy, gdy to pole
jest w zapisanym rejestrze pól DSpace uczelni (standardowy DSpace go nie
ma, a nieznane pole sprawia, że DSpace odrzuca cały item)."""

from unittest import mock

import pytest
from django.contrib.sites.models import Site
from django.utils import timezone
from model_bakery import baker

from dspace_api.adapters import adapter_for
from dspace_api.pola import DOMYSLNE_POLA, mapowanie_pol_dla


def _w(*wartosci):
    return [
        {"value": v, "language": None, "authority": None, "confidence": -1}
        for v in wartosci
    ]


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


@pytest.fixture
def uczelnia_dspace(fernet_key):
    site = Site.objects.create(domain="bpp.uczelnia.example", name="BPP")
    u = baker.make("bpp.Uczelnia", site=site, dspace_aktywny=True)
    u.dspace_api_endpoint = "https://repo/server/api"
    u.save()
    return u


@pytest.fixture
def rekord(db):
    return baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="Praca o czymś", rok=2024
    )


def _zapisz_rejestr(uczelnia, pola):
    from dspace_api.models import Rejestr_Pol_DSpace

    return Rejestr_Pol_DSpace.objects.create(
        uczelnia=uczelnia,
        adres_api=uczelnia.dspace_api_endpoint,
        pola=sorted(pola),
        pobrano=timezone.now(),
    )


def _dc(rec, uczelnia):
    return adapter_for(rec, uczelnia=uczelnia).to_dspace_dict(
        mapowanie_pol_dla(uczelnia)
    )


def test_domyslne_pole_adresu_bpp():
    assert DOMYSLNE_POLA["adres_bpp"] == "dc.identifier.bpp"


@pytest.mark.django_db
def test_adres_absolutny_z_domena_uczelni(rekord, uczelnia_dspace):
    from dspace_api.links import adres_rekordu_w_bpp

    assert (
        adres_rekordu_w_bpp(rekord, uczelnia_dspace)
        == f"https://bpp.uczelnia.example{rekord.get_absolute_url()}"
    )
    assert rekord.get_absolute_url().startswith("/")


@pytest.mark.django_db
def test_adres_w_dc_identifier_bpp_gdy_pole_w_rejestrze(rekord, uczelnia_dspace):
    _zapisz_rejestr(uczelnia_dspace, {"dc.title", "dc.identifier.bpp"})
    d = _dc(rekord, uczelnia_dspace)
    assert d["dc.identifier.bpp"] == _w(
        f"https://bpp.uczelnia.example{rekord.get_absolute_url()}"
    )


@pytest.mark.django_db
def test_brak_adresu_gdy_pola_nie_ma_w_rejestrze(rekord, uczelnia_dspace):
    _zapisz_rejestr(uczelnia_dspace, {"dc.title", "dc.identifier.uri"})
    assert "dc.identifier.bpp" not in _dc(rekord, uczelnia_dspace)


@pytest.mark.django_db
def test_brak_adresu_gdy_brak_rejestru(rekord, uczelnia_dspace):
    with mock.patch(
        "dspace_api.rejestr.DSpaceClient.fetch_metadata_fields",
        side_effect=AssertionError("nie wolno odpytywać DSpace"),
    ):
        d = _dc(rekord, uczelnia_dspace)
    assert "dc.identifier.bpp" not in d
    assert d["dc.title"] == _w("Praca o czymś")


@pytest.mark.django_db
def test_brak_adresu_gdy_rejestr_z_innego_adresu_api(rekord, uczelnia_dspace):
    from dspace_api.models import Rejestr_Pol_DSpace

    Rejestr_Pol_DSpace.objects.create(
        uczelnia=uczelnia_dspace,
        adres_api="https://stare/server/api",
        pola=["dc.identifier.bpp"],
        pobrano=timezone.now(),
    )
    assert "dc.identifier.bpp" not in _dc(rekord, uczelnia_dspace)


@pytest.mark.django_db
def test_jawne_mapowanie_na_inne_pole_dziala_bez_rejestru(rekord, uczelnia_dspace):
    from dspace_api.models import Mapowanie_Pola_DSpace

    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=uczelnia_dspace, zrodlo="adres_bpp", pole_dspace="dc.relation.uri"
    )
    d = _dc(rekord, uczelnia_dspace)
    assert d["dc.relation.uri"] == _w(
        f"https://bpp.uczelnia.example{rekord.get_absolute_url()}"
    )
    assert "dc.identifier.bpp" not in d


@pytest.mark.django_db
def test_jawne_wylaczenie_mimo_pola_w_rejestrze(rekord, uczelnia_dspace):
    from dspace_api.models import Mapowanie_Pola_DSpace

    _zapisz_rejestr(uczelnia_dspace, {"dc.identifier.bpp"})
    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=uczelnia_dspace, zrodlo="adres_bpp", wlaczone=False
    )
    assert "dc.identifier.bpp" not in _dc(rekord, uczelnia_dspace)


@pytest.mark.django_db
def test_eksport_wysyla_adres_bpp(uczelnia_dspace):
    from dspace_api.eksport import eksportuj_rekord
    from dspace_api.models import Mapowanie_DSpace

    _zapisz_rejestr(uczelnia_dspace, {"dc.title", "dc.identifier.bpp"})
    j = baker.make("bpp.Jednostka", uczelnia=uczelnia_dspace)
    charakter = baker.make("bpp.Charakter_Formalny")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="T",
        rok=2024,
        charakter_formalny=charakter,
    )
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=rec, jednostka=j, kolejnosc=0)
    Mapowanie_DSpace.objects.create(
        uczelnia=uczelnia_dspace,
        charakter_formalny=charakter,
        collection_uuid="66666666-6666-6666-6666-666666666666",
    )

    with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
        client = ClientCls.return_value
        client.create_item.return_value = ("77777777-7777-7777-7777-777777777777", "")
        client.fetch_handle.return_value = ""
        wyniki = eksportuj_rekord(rec)

    assert wyniki[0]["status"] == "wyslano"
    dc = client.create_item.call_args.args[1]
    assert dc["dc.identifier.bpp"] == _w(
        f"https://bpp.uczelnia.example{rec.get_absolute_url()}"
    )
