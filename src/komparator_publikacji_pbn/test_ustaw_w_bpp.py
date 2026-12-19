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
    # Jednostka istniejącej uczelni: bez tego ``baker`` zakłada nową uczelnię,
    # instalacja „robi się” wielouczelniana i praca znika z listy (FD#720).
    baker.make(
        "bpp.Wydawnictwo_Ciagle_Autor",
        rekord=praca,
        jednostka=baker.make("bpp.Jednostka", uczelnia=uczelnia),
    )
    core.przelicz()
    return praca


def _strzalka(response, klucz):
    for porownanie in response.context["comparisons"]:
        for roznica in porownanie["differences"]:
            if roznica["key"] == klucz:
                return roznica.get("strzalka")
    raise AssertionError(f"brak różnicy w polu {klucz}")


def _dane(praca, strzalka, filtry="", klucz="title"):
    return {
        "typ": "ciagle",
        "rekord": praca.pk,
        "klucz": klucz,
        "zrodlo_id": strzalka["zrodlo_id"],
        "wersja": strzalka["wersja"],
        "wiersz": strzalka["wiersz"],
        "przebieg": strzalka["przebieg"],
        "pole": strzalka["wybory"],
        "filtry": filtry,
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
    # Różnica zostaje na liście, oznaczona jako ustawiona (bez strzałki).
    wiersz = RoznicaPublikacjiPBN.objects.get(rekord_id=praca.pk)
    tytul = next(r for r in wiersz.roznice if r["key"] == "title")
    assert tytul["ustawiono"] is True
    res = admin_client.get(URL)
    assert _strzalka(res, "title") is None
    assert "✓ ustawiono" in res.content.decode()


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
    wiersz = RoznicaPublikacjiPBN.objects.get(rekord_id=praca.pk)
    assert not any(r.get("ustawiono") for r in wiersz.roznice)


@pytest.mark.django_db
def test_powrot_na_liste_z_filtrami_i_strona(admin_client, praca):
    strzalka = _strzalka(admin_client.get(URL), "title")
    res = admin_client.post(
        URL_USTAW, _dane(praca, strzalka, filtry="page=2&fields=title")
    )
    assert res["Location"] == (f"{URL}?page=2&fields=title#praca-ciagle-{praca.pk}")


@pytest.mark.django_db
def test_powrot_nigdy_poza_liste(admin_client, praca):
    """Filtry z formularza to tylko parametry zapytania — nie da się nimi
    przekierować na inny adres."""
    strzalka = _strzalka(admin_client.get(URL), "title")
    res = admin_client.post(
        URL_USTAW, _dane(praca, strzalka, filtry="//zly.example/?a=1")
    )
    assert res["Location"].startswith(URL + "?")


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


@pytest.mark.django_db
def test_dlugie_wartosci_nie_sa_obcinane(admin_client, uczelnia):
    dlugi = "Bardzo długi tytuł pracy " * 10
    pbn = baker.make(
        Publication,
        mongoId="pbn-dlugi",
        title=dlugi + "PBN",
        year=2023,
        status="ACTIVE",
        versions=[{"current": True, "object": {"title": dlugi + "PBN"}}],
    )
    baker.make(
        Wydawnictwo_Ciagle, tytul_oryginalny=dlugi + "BPP", rok=2023, pbn_uid=pbn
    )
    core.przelicz()

    tresc = admin_client.get(URL).content.decode()
    assert dlugi.strip() + " PBN" in tresc
    assert dlugi.strip() + " BPP" in tresc


@pytest.mark.django_db
def test_adres_doi_org_bez_strzalki_z_wyjasnieniem(admin_client, uczelnia):
    """PBN podaje adres doi.org — BPP go nie przyjmuje (tworzy go sam
    z pola DOI): strzałki nie ma, jest wyjaśnienie."""
    pbn = baker.make(
        Publication,
        mongoId="pbn-doi-org",
        title="Ta sama",
        year=2023,
        status="ACTIVE",
        publicUri="https://doi.org/10.1234/abc",
        versions=[
            {
                "current": True,
                "object": {
                    "title": "Ta sama",
                    "publicUri": "https://doi.org/10.1234/abc",
                },
            }
        ],
    )
    baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Ta sama", rok=2023, pbn_uid=pbn)
    core.przelicz()

    res = admin_client.get(URL + "?fields=url")
    roznica = next(
        r
        for p in res.context["comparisons"]
        for r in p["differences"]
        if r["key"] == "url"
    )
    assert "strzalka" not in roznica
    assert "odnośnika do serwisu" in roznica["bez_strzalki"]
    assert "ⓘ" in res.content.decode()


@pytest.mark.django_db
def test_adres_z_pbn_trafia_do_wolnego_dostepu(admin_client, uczelnia):
    pbn = baker.make(
        Publication,
        mongoId="pbn-www",
        title="Ta sama",
        year=2023,
        status="ACTIVE",
        publicUri="https://wydawca.example/praca",
        versions=[
            {
                "current": True,
                "object": {
                    "title": "Ta sama",
                    "publicUri": "https://wydawca.example/praca",
                },
            }
        ],
    )
    praca = baker.make(
        Wydawnictwo_Ciagle, tytul_oryginalny="Ta sama", rok=2023, pbn_uid=pbn
    )
    core.przelicz()
    res = admin_client.get(URL + "?fields=url")
    strzalka = _strzalka(res, "url")
    assert "wolny dostęp" in strzalka["opis"]

    admin_client.post(URL_USTAW, _dane(praca, strzalka, klucz="url"))

    praca.refresh_from_db()
    assert praca.public_www == "https://wydawca.example/praca"
    assert praca.www == ""
