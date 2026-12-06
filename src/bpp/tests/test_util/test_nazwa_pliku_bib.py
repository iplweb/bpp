"""Nazwa pobieranego pliku .bib (menu „Udostępnij” na stronie pracy)."""

import pytest
from model_bakery import baker

from bpp.models import Autor, Jednostka, Praca_Doktorska, Wydawnictwo_Zwarte
from bpp.util import nazwa_pliku_bib, nazwa_pliku_bibtex


@pytest.mark.parametrize(
    "nazwisko, rok, tytul, oczekiwana",
    [
        # Polskie znaki → ASCII, spójniki/przyimki pominięte, 4 słowa tytułu.
        (
            "Kowalska",
            2025,
            "Udostępnianie danych badawczych i otwarta nauka",
            "kowalska-2025-udostepnianie-danych-badawczych-otwarta.bib",
        ),
        (
            "Łęcka-Żółć",
            2024,
            "Źródła w polskiej łacinie",
            "lecka-zolc-2024-zrodla-polskiej-lacinie.bib",
        ),
        # Tytuł z HTML i encjami.
        (
            "Nowak",
            2020,
            "<i>Escherichia coli</i> &amp; the gut",
            "nowak-2020-escherichia-coli-gut.bib",
        ),
        # Brak autora / brak roku — człon pominięty.
        (
            "",
            2023,
            "On the origin of species",
            "2023-origin-species.bib",
        ),
        (
            "Kowalski",
            None,
            "Koty",
            "kowalski-koty.bib",
        ),
        # Wszystko puste.
        ("", None, "", "publikacja-17.bib"),
        (None, None, None, "publikacja-17.bib"),
        # Same spójniki w tytule, bez autora i roku.
        ("", None, "i w na", "publikacja-17.bib"),
    ],
)
def test_nazwa_pliku_bib(nazwisko, rok, tytul, oczekiwana):
    assert nazwa_pliku_bib(nazwisko, rok, tytul, 17) == oczekiwana


def test_nazwa_pliku_bib_dlugi_tytul_przyciety_na_granicy_slowa():
    nazwa = nazwa_pliku_bib(
        "Brzęczyszczykiewicz-Wolańska",
        2019,
        "Wieloośrodkowe randomizowane badanie kliniczne skuteczności terapii",
        1,
    )
    rdzen = nazwa.removesuffix(".bib")
    assert len(rdzen) <= 60
    # „-randomizowane” przekroczyłoby 60 znaków — nazwa kończy się słowo wcześniej.
    assert rdzen == "brzeczyszczykiewicz-wolanska-2019-wieloosrodkowe"
    assert not rdzen.endswith("-")


def test_nazwa_pliku_bib_jedno_bardzo_dlugie_slowo():
    nazwa = nazwa_pliku_bib("", None, "a" * 100, 1)
    assert nazwa == "a" * 60 + ".bib"


@pytest.mark.django_db
def test_nazwa_pliku_bibtex_pierwszy_autor_wg_kolejnosci(typ_odpowiedzialnosci_autor):
    praca = baker.make(Wydawnictwo_Zwarte, tytul_oryginalny="Psy i koty", rok=2021)
    jednostka = baker.make(Jednostka)
    praca.dodaj_autora(baker.make(Autor, nazwisko="Żak", imiona="Jan"), jednostka)
    praca.dodaj_autora(baker.make(Autor, nazwisko="Abacki", imiona="Adam"), jednostka)

    assert nazwa_pliku_bibtex(praca) == "zak-2021-psy-koty.bib"


@pytest.mark.django_db
def test_nazwa_pliku_bibtex_bez_autorow():
    praca = baker.make(Wydawnictwo_Zwarte, tytul_oryginalny="Psy", rok=2021)
    assert nazwa_pliku_bibtex(praca) == "2021-psy.bib"


@pytest.mark.django_db
def test_nazwa_pliku_bibtex_praca_doktorska_jeden_autor():
    autor = baker.make(Autor, nazwisko="Wiśniewska", imiona="Ewa")
    praca = baker.make(
        Praca_Doktorska, autor=autor, tytul_oryginalny="Badania nad kotami", rok=2018
    )
    assert nazwa_pliku_bibtex(praca) == "wisniewska-2018-badania-nad-kotami.bib"
