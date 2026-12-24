"""Ekran zapytań DjangoQL (``/bpp/zapytanie/``), jego eksport i „wyjaśnij
liczby” w instalacji wielouczelnianej: tylko rekordy i autorzy uczelni
z domeny żądania."""

import pytest
from django.urls import reverse
from model_bakery import baker


@pytest.fixture
def dane_dwoch_uczelni(
    uczelnia1,
    uczelnia2,
    jednostka_uczelnia1,
    jednostka_uczelnia2,
    autor_uczelnia1,
    autor_uczelnia2,
    typ_odpowiedzialnosci_autor,
    denorms,
    settings,
):
    settings.ALLOWED_HOSTS = ["*"]
    moja = baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="ZAPYT-MOJA", rok=2020
    )
    moja.dodaj_autora(autor_uczelnia1, jednostka_uczelnia1)
    obca = baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="ZAPYT-OBCA", rok=2020
    )
    obca.dodaj_autora(autor_uczelnia2, jednostka_uczelnia2)
    denorms.flush()


@pytest.mark.django_db
def test_zapytanie_rekord_tylko_z_uczelni(admin_client, site1, dane_dwoch_uczelni):
    res = admin_client.get(
        reverse("bpp:zapytanie"),
        {"model": "rekord", "query": "rok = 2020"},
        HTTP_HOST=site1.domain,
    )

    assert res.status_code == 200
    tytuly = {r.tytul_oryginalny for r in res.context["results"]}
    assert tytuly == {"ZAPYT-MOJA"}


@pytest.mark.django_db
def test_zapytanie_autor_tylko_z_uczelni(
    admin_client, site1, dane_dwoch_uczelni, autor_uczelnia1
):
    res = admin_client.get(
        reverse("bpp:zapytanie"),
        {"model": "autor", "query": 'nazwisko ~ "Testow"'},
        HTTP_HOST=site1.domain,
    )

    assert res.status_code == 200
    assert [a.pk for a in res.context["results"]] == [autor_uczelnia1.pk]


@pytest.mark.django_db
def test_eksport_csv_tylko_z_uczelni(admin_client, site1, dane_dwoch_uczelni):
    res = admin_client.get(
        reverse("bpp:zapytanie_eksport", kwargs={"export_format": "csv"}),
        {"model": "rekord", "query": "rok = 2020"},
        HTTP_HOST=site1.domain,
    )

    assert res.status_code == 200
    tresc = b"".join(res).decode("utf-8")
    assert "ZAPYT-MOJA" in tresc
    assert "ZAPYT-OBCA" not in tresc


@pytest.mark.django_db
def test_wyjasnij_liczby_tylko_z_uczelni(admin_client, site1, dane_dwoch_uczelni):
    res = admin_client.get(
        reverse("bpp:zapytanie_explain", kwargs={"model_key": "rekord"}),
        {"q": "rok = 2020"},
        HTTP_HOST=site1.domain,
    )

    assert res.status_code == 200
    assert res.json()["tree"]["count"] == 1
