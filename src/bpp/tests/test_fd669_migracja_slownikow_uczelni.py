"""FD 669: migracja 0587 — własne słowniki uczelni i obce jednostki."""

import importlib

import pytest
from django.apps import apps
from django.utils import translation
from model_bakery import baker

from bpp.models import Funkcja_Autora, Jednostka, Typ_Odpowiedzialnosci

migracja = importlib.import_module(
    "bpp.migrations.0587_wersja_angielska_slowniki_uczelni"
)


@pytest.mark.parametrize(
    "nazwa,oczekiwana",
    [
        ("Obca jednostka", "External unit"),
        ("Obca Jednostka", "External unit"),
        ("Obca jednostka UAFM", "External unit UAFM"),
        ("  obca  jednostka MWSL ", "External unit MWSL"),
        ("Obca jednostka - UV", "External unit - UV"),
        ("Obcasy i jednostka", None),
        ("Katedra Obca jednostka", None),
        ("Obca jednostkowa", None),
    ],
)
def test_nazwa_obcej_jednostki_en(nazwa, oczekiwana):
    assert migracja.nazwa_obcej_jednostki_en(nazwa) == oczekiwana


@pytest.mark.django_db
def test_wypelnia_obce_jednostki_i_nie_nadpisuje(uczelnia):
    obca = baker.make(Jednostka, nazwa="Obca jednostka UAFM", uczelnia=uczelnia)
    wpisana = baker.make(
        Jednostka,
        nazwa="Obca jednostka UV",
        nazwa_en="Non-affiliated",
        uczelnia=uczelnia,
    )
    zwykla = baker.make(Jednostka, nazwa="Katedra Chemii", uczelnia=uczelnia)

    migracja.wypelnij(apps)

    obca.refresh_from_db()
    wpisana.refresh_from_db()
    zwykla.refresh_from_db()
    assert obca.nazwa_en == "External unit UAFM"
    assert wpisana.nazwa_en == "Non-affiliated"
    assert zwykla.nazwa_en == ""
    with translation.override("en"):
        assert str(obca.nazwa_wyswietlana) == "External unit UAFM"


@pytest.mark.django_db
def test_wypelnia_wlasne_typy_i_funkcje():
    typ = baker.make(
        Typ_Odpowiedzialnosci, nazwa="Redaktor naukowy", skrot="red. nauk."
    )
    nieokreslony = baker.make(
        Typ_Odpowiedzialnosci, nazwa="Typ nieokreslony", skrot="t.n."
    )
    funkcja = baker.make(Funkcja_Autora, nazwa="profesor uczelni", skrot="prof. ucz.")
    literowka = baker.make(Funkcja_Autora, nazwa="kerownik działu", skrot="k.d.")
    wlasna = baker.make(
        Funkcja_Autora, nazwa="dydaktyk kliniczny", skrot="d.k.", nazwa_en="Clinician"
    )

    wynik = migracja.wypelnij(apps)

    for obj in (typ, nieokreslony, funkcja, literowka, wlasna):
        obj.refresh_from_db()
    assert (typ.nazwa_en, typ.skrot_en) == ("scientific editor", "sci. ed.")
    assert nieokreslony.nazwa_en == "unspecified"
    assert (funkcja.nazwa_en, funkcja.skrot_en) == (
        "university professor",
        "univ. prof.",
    )
    assert literowka.nazwa_en == "head of department"
    assert wlasna.nazwa_en == "Clinician"
    assert wynik["Typ_Odpowiedzialnosci"] >= 2
    # Drugie uruchomienie niczego już nie zmienia.
    assert migracja.wypelnij(apps) == {
        "Typ_Odpowiedzialnosci": 0,
        "Funkcja_Autora": 0,
        "Jednostka": 0,
    }


def test_brak_powtorzen_kluczy():
    for lista in (migracja.TYPY_ODPOWIEDZIALNOSCI, migracja.FUNKCJE_AUTORA):
        klucze = [migracja.klucz(pl) for pl, _en, _skrot in lista]
        assert len(klucze) == len(set(klucze))
