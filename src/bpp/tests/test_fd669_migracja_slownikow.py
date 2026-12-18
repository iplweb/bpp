"""FD 669: migracja 0586 — angielskie nazwy słowników systemowych."""

import importlib

import pytest
from django.apps import apps
from model_bakery import baker

from bpp.models import (
    Charakter_Formalny,
    Dyscyplina_Naukowa,
    Jezyk,
    Tytul,
    Wersja_Tekstu_OpenAccess,
)

migracja = importlib.import_module("bpp.migrations.0586_wersja_angielska_slowniki_dane")


def _wyczysc_angielskie():
    for nazwa in (
        "Charakter_Formalny",
        "Typ_KBN",
        "Typ_Odpowiedzialnosci",
        "Funkcja_Autora",
        "Tryb_OpenAccess_Wydawnictwo_Ciagle",
        "Tryb_OpenAccess_Wydawnictwo_Zwarte",
        "Czas_Udostepnienia_OpenAccess",
        "Licencja_OpenAccess",
        "Wersja_Tekstu_OpenAccess",
        "RodzajJednostki",
        "Jezyk",
    ):
        apps.get_model("bpp", nazwa).objects.update(nazwa_en="", skrot_en="")
    Dyscyplina_Naukowa.objects.update(nazwa_en="")
    Tytul.objects.update(nazwa_en="", skrot_en_przed="", skrot_en_po="")


@pytest.mark.django_db
def test_wypelnia_puste_na_baseline():
    _wyczysc_angielskie()
    wynik = migracja.wypelnij(apps)
    # Dane referencyjne z baseline: każdy słownik coś dostaje.
    for nazwa in (
        "Charakter_Formalny",
        "Typ_KBN",
        "Typ_Odpowiedzialnosci",
        "Funkcja_Autora",
        "Licencja_OpenAccess",
        "Wersja_Tekstu_OpenAccess",
        "Jezyk",
        "Tytul",
    ):
        assert wynik[nazwa] > 0, nazwa
    artykul = Charakter_Formalny.objects.get(skrot="AC")
    assert artykul.nazwa_en == "Journal article"
    assert artykul.skrot_en == "JA"
    assert Jezyk.objects.get(skrot="niem.").nazwa_en == "German"
    assert Jezyk.objects.get(skrot="niem.").skrot_en == "Ger."
    # Drugie uruchomienie niczego już nie zmienia.
    assert sum(migracja.wypelnij(apps).values()) == 0


@pytest.mark.django_db
def test_nie_nadpisuje_wpisanych():
    _wyczysc_angielskie()
    artykul = Charakter_Formalny.objects.get(skrot="AC")
    artykul.nazwa_en = "Article (own)"
    artykul.save()
    dr = Tytul.objects.get(skrot="dr")
    dr.skrot_en_po = "Ph.D."
    dr.save()

    migracja.wypelnij(apps)

    artykul.refresh_from_db()
    assert artykul.nazwa_en == "Article (own)"
    assert artykul.skrot_en == "JA"  # puste pole obok — uzupełnione
    dr.refresh_from_db()
    assert dr.skrot_en_po == "Ph.D."
    assert dr.skrot_en_przed == ""  # para przed/po nie jest dzielona


@pytest.mark.django_db
def test_ignoruje_nieznane_i_dopasowuje_literowki():
    wlasny = baker.make(Wersja_Tekstu_OpenAccess, nazwa="Wersja FD669", skrot="W669")
    # Literówka z danych uczelni („czasopismie”) i nadmiarowe spacje.
    literowka = baker.make(
        Charakter_Formalny, nazwa=" Artykuł  w czasopismie", skrot="X669"
    )
    migracja.wypelnij(apps)
    wlasny.refresh_from_db()
    assert wlasny.nazwa_en == ""
    literowka.refresh_from_db()
    assert literowka.nazwa_en == "Journal article"

    assert migracja.klucz("Artykuł w czasopismie") == migracja.klucz(
        " artykuł  w CZASOPIŚMIE "
    )


@pytest.mark.parametrize(
    "skrot,oczekiwane",
    [
        ("dr", ("", "PhD")),
        ("dr n. med.", ("", "PhD")),
        ("dr hab.", ("", "PhD, DSc")),
        ("dr hab. n. farm.", ("", "PhD, DSc")),
        ("dr hab n. med.", ("", "PhD, DSc")),
        ("prof. dr hab. med.", ("Prof.", "PhD, DSc")),
        ("prof.", ("Prof.", "")),
        ("profesor", ("Prof.", "")),
        ("mgr inż.", ("", "MSc Eng.")),
        ("lek. stom.", ("", "DDS")),
        ("dr hab. inż. arch.", None),
        ("gen. bryg. (r.) dr", None),
        ("dr inż.", None),
        ("prof. dr", None),
    ],
)
def test_reguly_tytulow(skrot, oczekiwane):
    rozbior = migracja.rozbierz_tytul(skrot)
    if oczekiwane is None:
        assert rozbior is None
    else:
        assert migracja.SKROTY_TYTULOW[rozbior[0]] == oczekiwane


@pytest.mark.django_db
def test_tytuly_i_dyscypliny():
    _wyczysc_angielskie()
    nietypowy = baker.make(Tytul, nazwa="dr hab. inż. arch. FD669", skrot="dr hab. inż. arch.")
    migracja.wypelnij(apps)

    dr_n_med = Tytul.objects.get(skrot="dr n. med.")
    assert dr_n_med.nazwa_en == "Doctor of Medical Sciences"
    assert (dr_n_med.skrot_en_przed, dr_n_med.skrot_en_po) == ("", "PhD")
    nietypowy.refresh_from_db()
    assert (nietypowy.nazwa_en, nietypowy.skrot_en_przed, nietypowy.skrot_en_po) == (
        "",
        "",
        "",
    )
    dyscyplina = baker.make(Dyscyplina_Naukowa, kod="3.2", nazwa="nauki medyczne FD")
    migracja.wypelnij(apps)
    dyscyplina.refresh_from_db()
    assert dyscyplina.nazwa_en == "medical sciences"
