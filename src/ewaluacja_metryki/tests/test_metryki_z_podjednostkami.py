"""Metryki jednostki razem z podjednostkami — np. wydział na uczelni bez
ustawienia „Używaj wydziałów” (FD#699, APOŻ)."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Dyscyplina_Naukowa, Jednostka, Uczelnia
from ewaluacja_metryki import metryki_jednostek as r
from ewaluacja_metryki.metryki_jednostek import (
    zbuduj_metryki_jednostki_z_podjednostkami,
)

from .conftest import wybierz_okres
from .test_metryki_jednostek import _metryka, _uzytkownik


@pytest.fixture
def struktura(db, okres_2022):
    """Uczelnia BEZ „Używaj wydziałów”: wydział → katedra → zakład, osoba
    wprost w wydziale; obok instytut bez podjednostek."""
    uczelnia = baker.make(Uczelnia, uzywaj_wydzialow=False)
    wydzial = baker.make(Jednostka, nazwa="Wydział Inżynierii", uczelnia=uczelnia)
    katedra = baker.make(
        Jednostka, nazwa="Katedra Spalania", uczelnia=uczelnia, parent=wydzial
    )
    zaklad = baker.make(
        Jednostka, nazwa="Zakład Wybuchu", uczelnia=uczelnia, parent=katedra
    )
    pusty_zaklad = baker.make(
        Jednostka, nazwa="Zakład Pusty", uczelnia=uczelnia, parent=wydzial
    )
    instytut = baker.make(Jednostka, nazwa="Instytut IB", uczelnia=uczelnia)

    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="inżynieria", kod="2.7")
    _metryka(katedra, dyscyplina, okres_2022, "Alfa", 4, 4, 400)
    _metryka(zaklad, dyscyplina, okres_2022, "Beta", 4, 2, 200)
    _metryka(wydzial, dyscyplina, okres_2022, "Rektorowa", 4, 3, 300)
    _metryka(instytut, dyscyplina, okres_2022, "Gamma", 4, 4, 800)
    return {
        "wydzial": Jednostka.objects.get(pk=wydzial.pk),
        "katedra": Jednostka.objects.get(pk=katedra.pk),
        "zaklad": zaklad,
        "pusty_zaklad": pusty_zaklad,
        "instytut": instytut,
    }


def _url(jednostka):
    return reverse(
        "ewaluacja_metryki:metryki_jednostki_z_podjednostkami", args=[jednostka.pk]
    )


def _nazwiska(raport):
    return {w.autor.nazwisko for g in raport.grupy for w in g.wiersze}


@pytest.mark.django_db
def test_wydzial_obejmuje_cale_poddrzewo(struktura, okres_2022):
    wydzial = struktura["wydzial"]
    raport = zbuduj_metryki_jednostki_z_podjednostkami(
        wydzial, wydzial.uczelnia, okres_2022
    )
    assert raport.z_podjednostkami
    assert not raport.wydzial
    assert _nazwiska(raport) == {"Alfa", "Beta", "Rektorowa"}
    assert {p.jednostka.nazwa for p in raport.jednostki} == {
        "Wydział Inżynierii",
        "Katedra Spalania",
        "Zakład Wybuchu",
    }
    assert raport.punkty == 900


@pytest.mark.django_db
def test_katedra_bez_wydzialu_nad_nia(struktura, okres_2022):
    katedra = struktura["katedra"]
    raport = zbuduj_metryki_jednostki_z_podjednostkami(
        katedra, katedra.uczelnia, okres_2022
    )
    assert _nazwiska(raport) == {"Alfa", "Beta"}


@pytest.mark.django_db
def test_zestawienie_mowi_o_jednostce(struktura, okres_2022):
    wydzial = struktura["wydzial"]
    (grupa,) = zbuduj_metryki_jednostki_z_podjednostkami(
        wydzial, wydzial.uczelnia, okres_2022
    ).grupy
    filar = next(w for w in grupa.wiersze if w.kwadrant == r.KWADRANT_FILAR)
    assert filar.opis_kwadrantu == "Filar jednostki"


@pytest.mark.django_db
def test_lista_ma_wiersze_z_podjednostkami(client, struktura, okres_2022):
    _uzytkownik(client, is_superuser=True, is_staff=True)
    wybierz_okres(client, okres_2022)
    odp = client.get(reverse("ewaluacja_metryki:metryki_jednostek"))
    wiersze = {
        (w["jednostka__nazwa"], bool(w.get("z_podjednostkami"))): w
        for w in odp.context["jednostki"]
    }
    wydzial = wiersze[("Wydział Inżynierii", True)]
    assert wydzial["liczba_autorow"] == 3
    assert wydzial["punkty"] == 900
    assert wiersze[("Katedra Spalania", True)]["punkty"] == 600
    # metryki samej jednostki zostają osobnym wierszem
    assert wiersze[("Wydział Inżynierii", False)]["punkty"] == 300
    # bez podjednostek albo bez metryk w podjednostkach — bez sumy
    assert ("Instytut IB", True) not in wiersze
    assert ("Zakład Wybuchu", True) not in wiersze

    tresc = odp.content.decode()
    assert "z podjednostkami" in tresc
    assert f'href="{_url(struktura["wydzial"])}?format=html"' in tresc


@pytest.mark.django_db
def test_lista_wyszukuje_wiersz_z_podjednostkami(client, struktura, okres_2022):
    _uzytkownik(client, is_superuser=True, is_staff=True)
    wybierz_okres(client, okres_2022)
    odp = client.get(
        reverse("ewaluacja_metryki:metryki_jednostek"), {"q": "katedra podjednostkami"}
    )
    assert odp.context["liczba_pasujacych"] == 1


@pytest.mark.django_db
def test_podglad_i_pdf(client, struktura, okres_2022):
    _uzytkownik(client, is_superuser=True, is_staff=True)
    wybierz_okres(client, okres_2022)
    url = _url(struktura["wydzial"])

    podglad = client.get(url, {"format": "html"})
    assert podglad.status_code == 200
    tresc = podglad.content.decode()
    assert "Jednostki składowe" in tresc
    assert "Zakład Wybuchu" in tresc
    assert "Gamma" not in tresc
    assert reverse("ewaluacja_metryki:metryki_jednostek") in tresc

    pdf = client.get(url)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")
    assert "metryki_jednostki_z_podjednostkami_" in pdf["Content-Disposition"]


@pytest.mark.django_db
def test_jednostka_bez_podjednostek_404(client, struktura, okres_2022):
    _uzytkownik(client, is_superuser=True, is_staff=True)
    wybierz_okres(client, okres_2022)
    assert client.get(_url(struktura["instytut"])).status_code == 404


@pytest.mark.django_db
def test_wglad_tylko_z_wgladem_w_jednostke_nadrzedna(client, struktura, okres_2022):
    user = _uzytkownik(client)
    wybierz_okres(client, okres_2022)

    user.jednostki_metryk.add(struktura["zaklad"])
    assert client.get(_url(struktura["wydzial"]), {"format": "html"}).status_code == (
        403
    )
    lista = client.get(reverse("ewaluacja_metryki:metryki_jednostek"))
    assert not any(w.get("z_podjednostkami") for w in lista.context["jednostki"])

    user.jednostki_metryk.add(struktura["wydzial"])
    assert client.get(_url(struktura["wydzial"]), {"format": "html"}).status_code == (
        200
    )
