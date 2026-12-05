"""Komparator publikacji PBN: strzałka „ustaw w BPP tak jak w PBN” przy
różnicy — zapis przez „Wzbogać z PBN” (historia rekordu, reversion)."""

import pytest
from django.contrib.admin.models import LogEntry
from model_bakery import baker
from reversion.models import Version

from bpp.models import Wydawnictwo_Ciagle
from komparator_publikacji_pbn import core
from komparator_publikacji_pbn.models import RoznicaPublikacjiPBN
from pbn_api.models import Publication

URL = "/komparator-publikacji-pbn/2022-2025/"
URL_USTAW = "/komparator-publikacji-pbn/2022-2025/ustaw-w-bpp/"


@pytest.fixture
def praca(uczelnia):
    """Praca, której tytuł różni się od PBN; przeliczony komparator."""
    pbn = baker.make(
        Publication,
        mongoId="pbn-ustaw-1",
        title="Tytuł w PBN",
        year=2023,
        status="ACTIVE",
        versions=[{"current": True, "object": {"title": "Tytuł w PBN", "year": 2023}}],
    )
    praca = baker.make(
        Wydawnictwo_Ciagle, tytul_oryginalny="Tytuł w BPP", rok=2023, pbn_uid=pbn
    )
    baker.make("bpp.Wydawnictwo_Ciagle_Autor", rekord=praca)
    core.przelicz()
    return praca


def _strzalka(response, klucz):
    for porownanie in response.context["comparisons"]:
        for roznica in porownanie["differences"]:
            if roznica["key"] == klucz:
                return roznica.get("strzalka")
    raise AssertionError(f"brak różnicy w polu {klucz}")


def _dane(praca, strzalka, nastepna=URL):
    return {
        "typ": "ciagle",
        "rekord": praca.pk,
        "zrodlo_id": strzalka["zrodlo_id"],
        "pole": strzalka["wybory"],
        "next": nastepna,
    }


@pytest.mark.django_db
def test_strzalka_przenosi_wartosc_z_pbn_i_zapisuje_historie(admin_client, praca):
    res = admin_client.get(URL)
    strzalka = _strzalka(res, "title")
    assert strzalka is not None
    assert "← ustaw" in res.content.decode()

    res = admin_client.post(URL_USTAW, _dane(praca, strzalka))

    assert res.status_code == 302
    assert res["Location"] == f"{URL}#praca-ciagle-{praca.pk}"
    praca.refresh_from_db()
    assert praca.tytul_oryginalny == "Tytuł w PBN"
    wpis = LogEntry.objects.filter(object_id=str(praca.pk)).latest("action_time")
    assert "Wzbogacono z PBN" in wpis.change_message
    wersja = Version.objects.get_for_object(praca).first()
    assert "Wzbogacono z PBN" in wersja.revision.comment
    # Wynik tej pracy przeliczony od razu: różnicy w tytule już nie ma.
    wiersz = RoznicaPublikacjiPBN.objects.filter(rekord_id=praca.pk).first()
    assert wiersz is None or "title" not in wiersz.pola


@pytest.mark.django_db
def test_bez_strzalki_dla_pol_ktorych_wzbogacanie_nie_przenosi(admin_client, praca):
    """Liczba autorów: wzbogacanie jej nie przenosi, więc strzałki nie ma."""
    res = admin_client.get(URL)
    assert _strzalka(res, "authors") is None


@pytest.mark.django_db
def test_rekord_zmieniony_od_wyswietlenia_listy_nie_jest_nadpisany(admin_client, praca):
    strzalka = _strzalka(admin_client.get(URL), "title")
    Wydawnictwo_Ciagle.objects.filter(pk=praca.pk).update(
        tytul_oryginalny="Poprawione ręcznie"
    )

    admin_client.post(URL_USTAW, _dane(praca, strzalka))

    praca.refresh_from_db()
    assert praca.tytul_oryginalny == "Poprawione ręcznie"


@pytest.mark.django_db
def test_powrot_tylko_na_adres_tej_strony(admin_client, praca):
    strzalka = _strzalka(admin_client.get(URL), "title")
    res = admin_client.post(
        URL_USTAW, _dane(praca, strzalka, nastepna="https://zly.example/")
    )
    assert res["Location"].startswith("/komparator-publikacji-pbn/")


@pytest.mark.django_db
def test_bez_prawa_zmiany_rekordu_nie_ma_strzalki_ani_zapisu(client, praca):
    from django.contrib.auth.models import Permission

    from bpp.models import BppUser

    uzytkownik = BppUser.objects.create_user(
        "redaktor", password="has" + "lo-testowe", is_staff=True
    )
    uzytkownik.user_permissions.add(
        Permission.objects.get(codename="view_wydawnictwo_ciagle")
    )
    client.force_login(uzytkownik)

    assert _strzalka(client.get(URL), "title") is None
    res = client.post(
        URL_USTAW,
        {"typ": "ciagle", "rekord": praca.pk, "zrodlo_id": "x", "pole": ["x:y"]},
    )
    assert res.status_code == 403
    praca.refresh_from_db()
    assert praca.tytul_oryginalny == "Tytuł w BPP"


@pytest.mark.django_db
def test_nieznany_typ_pracy(admin_client):
    assert (
        admin_client.post(URL_USTAW, {"typ": "xxx", "rekord": "1"}).status_code == 404
    )
