"""Testy wykresów rocznych: agregacja po latach + próg liniowy/słupkowy."""

from decimal import Decimal

import pytest
from bs4 import BeautifulSoup
from django.template.loader import render_to_string
from django.utils import translation
from model_bakery import baker

from bpp.models import Autor, Jednostka, Wydawnictwo_Ciagle
from bpp.profil_autora_dane import (
    MIN_LAT_WYKRESOW,
    MIN_PRAC_WYKRESOW,
    OKNO_LAT_WYKRESU,
    _agreguj_po_latach,
    _ostatnie_lata,
    _wykres_if_lata,
    _wykres_pk_lata,
    _wykresy,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def autor_z_pracami(autor_jan_nowak, jednostka, wydawnictwo_ciagle, wydawnictwo_zwarte):
    def _ustaw(punkty_kbn, impact_factor):
        for rok, praca in ((2019, wydawnictwo_ciagle), (2020, wydawnictwo_zwarte)):
            praca.rok = rok
            praca.punkty_kbn = punkty_kbn
            praca.impact_factor = impact_factor
            praca.save()
            praca.dodaj_autora(autor_jan_nowak, jednostka)
        return autor_jan_nowak

    return _ustaw


@pytest.mark.parametrize("builder", [_wykres_pk_lata, _wykres_if_lata])
def test_wykres_ukryty_gdy_same_zera(autor_z_pracami, builder):
    autor = autor_z_pracami(Decimal("0"), Decimal("0"))
    assert builder(autor, None, None) is None


@pytest.mark.parametrize("builder", [_wykres_pk_lata, _wykres_if_lata])
def test_wykres_widoczny_gdy_niezerowe(autor_z_pracami, builder):
    autor = autor_z_pracami(Decimal("20"), Decimal("1.5"))
    dane = builder(autor, None, None)
    assert dane is not None
    assert [rok for rok, _w in dane["dane"]] == [2019, 2020]


def test_ostatnie_lata_ogranicza_do_okna():
    # 25 lat danych → wykres pokazuje tylko ostatnie OKNO_LAT_WYKRESU.
    dane = [(rok, 1) for rok in range(2000, 2025)]
    okno = _ostatnie_lata(dane)
    assert len(okno) == OKNO_LAT_WYKRESU
    assert okno[-1][0] == 2024
    assert okno[0][0] == 2024 - OKNO_LAT_WYKRESU + 1


def test_ostatnie_lata_krotsza_seria_bez_zmian():
    dane = [(2020, 1), (2021, 2), (2022, 3)]
    assert _ostatnie_lata(dane) == dane


def test_agreguj_sumuje_wartosci_w_obrebie_roku():
    dane, maks, suma = _agreguj_po_latach([(2020, 5), (2020, 3), (2021, 4)])
    assert dane == [(2020, 8), (2021, 4)]
    assert maks == 8
    assert suma == 12


def test_agreguj_pomija_none():
    dane, maks, suma = _agreguj_po_latach([(None, 5), (2021, None), (2021, 2)])
    assert dane == [(2021, 2)]
    assert maks == 2
    assert suma == 2


def test_agreguj_pusty():
    assert _agreguj_po_latach([]) == ([], 0, 0)


def _render(dane):
    return _render_z_miejscami(dane, "prac", 0)


def test_do_10_lat_slupkowy():
    dane = [(2010 + i, i + 1) for i in range(5)]
    html = _render(dane)
    assert "autor-page__slupek" in html
    assert "<polyline" not in html


def test_powyzej_10_lat_liniowy():
    dane = [(2000 + i, i + 1) for i in range(12)]
    html = _render(dane)
    assert "<polyline" in html
    assert "autor-page__slupek" not in html


def test_liniowy_ma_os_Y_z_maks_i_siatka():
    # Wariant liniowy (>10 lat): oś Y jako HTML (maks + 0) i siatka jako <line>.
    dane = [(2000 + i, i + 2) for i in range(12)]
    maks = max(w for _r, w in dane)
    html = _render(dane)
    assert "autor-page__wykres-osY" in html
    assert str(maks) in html
    assert "autor-page__wykres-siatka" in html
    # Pełna i połówkowa linia siatki w grupie transformowanej.
    assert html.count("<line") >= 2


def test_slupkowy_ma_os_Y_z_maks_i_siatka():
    # Wariant słupkowy (<=10 lat): etykieta maks (HTML) + górna linia siatki.
    dane = [(2010 + i, (i + 1) * 4) for i in range(5)]
    maks = max(w for _r, w in dane)
    html = _render(dane)
    assert "autor-page__wykres-osY" in html
    assert str(maks) in html
    assert "autor-page__wykres-siatka" in html


def _render_z_miejscami(dane, etykieta, miejsca):
    maks = max((w for _r, w in dane), default=0)
    return render_to_string(
        "browse/autor_sekcje/_wykres_lata.html",
        {
            "nazwa": "Wykres",
            "dane": {
                "dane": dane,
                "maks": maks,
                "etykieta": etykieta,
                "miejsca": miejsca,
            },
        },
    )


@pytest.mark.parametrize("lat", [5, 12])
def test_punkty_bez_miejsc_po_przecinku(lat):
    # Słupki (<=10 lat) i wariant liniowy: etykiety, oś Y, title — całkowite.
    dane = [(2000 + i, Decimal("5303.00") + i) for i in range(lat)]
    html = _render_z_miejscami(dane, "pkt", 0)
    assert ",00" not in html
    assert ".00" not in html
    assert f"{5303 + lat - 1}" in html
    assert "5303 pkt" in html


@pytest.mark.parametrize("lat", [5, 12])
def test_impact_factor_dwa_miejsca(lat):
    dane = [(2000 + i, Decimal("1.5") + i) for i in range(lat)]
    # Strony renderują się po polsku (przecinek dziesiętny).
    with translation.override("pl"):
        html = _render_z_miejscami(dane, "IF", 2)
    assert "1,50 IF" in html
    assert f"{lat},50<" in html  # oś Y: maks
    assert "1.5 " not in html


def test_pas_wykresow_kazdy_wykres_w_osobnej_karcie():
    # Trzy wykresy obok siebie (albo jeden pod drugim) nie mogą wyglądać
    # jak jeden: każdy siedzi w osobnej karcie (.autor-page__wykresy-pozycja,
    # obrys i kolor serii z _wykresy-lat.scss) z własnym tytułem.
    def wykres(nazwa):
        return {
            "nazwa": nazwa,
            "dane": {
                "dane": [(2020, 1), (2021, 2)],
                "maks": 2,
                "etykieta": "",
                "miejsca": 0,
            },
            "raport": None,
            "pola": [],
        }

    nazwy = ["Publikacje w latach", "Punkty MNiSW w latach", "Impact Factor w latach"]
    html = render_to_string(
        "browse/autor_sekcje/wykresy.html",
        {
            "dane": {"wykresy": [wykres(n) for n in nazwy]},
            "szukaj_pola": [("jednostka", "1")],
            "szukaj_tytul": "Jednostka",
        },
    )
    karty = BeautifulSoup(html, "html.parser").select(
        ".autor-page__wykresy > .autor-page__wykresy-pozycja"
    )
    assert len(karty) == 3
    for karta, nazwa in zip(karty, nazwy, strict=True):
        tytuly = karta.select(".autor-page__wykres h3")
        assert len(tytuly) == 1
        assert tytuly[0].get_text(strip=True) == nazwa


# --- Próg pokazania pasa wykresów (mały dorobek → bez wykresów) -------------
# ``dodaj_autora`` potrzebuje słownika typów odpowiedzialności — każdy test
# niżej zamawia go jawnie (fixture), zamiast liczyć na to, że wcześniejszy
# test transakcyjny nie wyczyścił bazy.


def _autor_z_pracami_w_latach(lata):
    """Autor z jedną pracą (z punktami i IF) w każdym roku z ``lata``."""
    autor = baker.make(Autor, imiona="Jan", nazwisko="Kowalski")
    jednostka = baker.make(Jednostka)
    for rok in lata:
        praca = baker.make(
            Wydawnictwo_Ciagle,
            rok=rok,
            punkty_kbn=Decimal("20"),
            impact_factor=Decimal("1.5"),
        )
        praca.dodaj_autora(autor, jednostka)
    return autor


@pytest.mark.usefixtures("typy_odpowiedzialnosci")
def test_wykresy_ukryte_przy_malej_liczbie_prac():
    # Cztery prace w czterech latach: wykres nic nie wnosi ponad kafle
    # podsumowania — pas wykresów znika.
    autor = _autor_z_pracami_w_latach([2020, 2021, 2022, 2023])
    assert _wykresy(autor, None, None) is None


@pytest.mark.usefixtures("typy_odpowiedzialnosci")
def test_wykresy_ukryte_gdy_za_malo_lat():
    # Dość prac, ale wszystkie w dwóch latach — brak przebiegu w czasie.
    lata = [2022] * 5 + [2023] * (MIN_PRAC_WYKRESOW - 5)
    autor = _autor_z_pracami_w_latach(lata)
    assert _wykresy(autor, None, None) is None


@pytest.mark.usefixtures("typy_odpowiedzialnosci")
def test_wykresy_widoczne_od_progu():
    lata = [2020 + i % MIN_LAT_WYKRESOW for i in range(MIN_PRAC_WYKRESOW)]
    autor = _autor_z_pracami_w_latach(lata)
    dane = _wykresy(autor, None, None)
    assert dane is not None
    assert [w["nazwa"] for w in dane["wykresy"]] == [
        "Publikacje w latach",
        "Punkty MNiSW w latach",
        "Impact Factor w latach",
    ]


@pytest.mark.usefixtures("typy_odpowiedzialnosci")
def test_wykresy_tuz_pod_progiem_prac():
    lata = [2020 + i % MIN_LAT_WYKRESOW for i in range(MIN_PRAC_WYKRESOW - 1)]
    autor = _autor_z_pracami_w_latach(lata)
    assert _wykresy(autor, None, None) is None


# --- Linia bazowa i podpisy lat -----------------------------------------------


def test_slupkowy_ma_linie_bazowa_i_poziome_lata():
    # Linia bazowa słupków to ::after kontenera z siatką; rok ma pełny
    # i skrócony wariant (skrót włącza CSS, gdy słupek jest za wąski).
    dane = [(2020, 0), (2021, 3), (2024, 0)]
    soup = BeautifulSoup(_render(dane), "html.parser")
    assert soup.select_one(".autor-page__wykres-lata--siatka") is not None
    roki = soup.select(".autor-page__slupek-rok")
    assert [r.select_one(".autor-page__slupek-rok-pelny").text for r in roki] == [
        "2020",
        "2021",
        "2024",
    ]
    assert [r.select_one(".autor-page__slupek-rok-krotki").text for r in roki] == [
        "’20",
        "’21",
        "’24",
    ]


def test_liniowy_ma_linie_bazowa():
    dane = [(2000 + i, 0 if i % 2 else 3) for i in range(12)]
    soup = BeautifulSoup(_render(dane), "html.parser")
    baza = soup.select_one("line.autor-page__wykres-baza")
    assert baza is not None
    assert (baza["y1"], baza["y2"]) == ("0", "0")
