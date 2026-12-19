"""Testy przetwarzania zdjęcia autora (Pillow → kwadrat WebP 400x400)."""

import io

import pytest
from django.core.exceptions import ValidationError
from PIL import Image

from bpp.util.kadrowanie import parsuj_kadr, zapis_kadru
from bpp.util.obrazy import (
    ROZMIAR_ZDJECIA_AUTORA,
    Kadr,
    przetworz_zdjecie_autora,
)


def _obraz(w, h, kolor=(10, 20, 30), format="PNG"):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), kolor).save(buf, format=format)
    buf.seek(0)
    return buf


def test_skaluje_do_kwadratu():
    wynik = przetworz_zdjecie_autora(_obraz(600, 800))
    assert Image.open(wynik).size == (
        ROZMIAR_ZDJECIA_AUTORA,
        ROZMIAR_ZDJECIA_AUTORA,
    )


def test_zapisuje_jako_webp():
    wynik = przetworz_zdjecie_autora(_obraz(500, 500))
    assert Image.open(wynik).format == "WEBP"


def test_szeroki_obraz_przyciety_do_kwadratu():
    wynik = przetworz_zdjecie_autora(_obraz(1000, 200))
    assert Image.open(wynik).size == (
        ROZMIAR_ZDJECIA_AUTORA,
        ROZMIAR_ZDJECIA_AUTORA,
    )


def test_nazwa_pliku_konczy_sie_webp():
    wynik = przetworz_zdjecie_autora(_obraz(400, 400), nazwa="moje zdjecie.png")
    assert wynik.name.endswith(".webp")


def test_obraz_z_alfa_jest_obslugiwany():
    buf = io.BytesIO()
    Image.new("RGBA", (500, 500), (10, 20, 30, 128)).save(buf, format="PNG")
    buf.seek(0)
    wynik = przetworz_zdjecie_autora(buf)
    assert Image.open(wynik).size == (
        ROZMIAR_ZDJECIA_AUTORA,
        ROZMIAR_ZDJECIA_AUTORA,
    )


def test_niepoprawny_plik_rzuca_blad_walidacji():
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        przetworz_zdjecie_autora(io.BytesIO(b"to nie jest obraz"))


def _obraz_cwiartki():
    """400x200: lewa połowa czerwona, prawa niebieska."""
    obraz = Image.new("RGB", (400, 200), (255, 0, 0))
    obraz.paste((0, 0, 255), (200, 0, 400, 200))
    return obraz


def _plik(obraz, **kwargs):
    buf = io.BytesIO()
    obraz.save(buf, format="PNG", **kwargs)
    buf.seek(0)
    return buf


def _kolor(wynik, x=200, y=200):
    r, _g, b = Image.open(wynik).getpixel((x, y))
    return "czerwony" if r > b else "niebieski"


@pytest.mark.parametrize("x,oczekiwany", [(0, "czerwony"), (200, "niebieski")])
def test_kadr_wybiera_wskazany_fragment(x, oczekiwany):
    wynik = przetworz_zdjecie_autora(_plik(_obraz_cwiartki()), kadr=Kadr(x, 0, 200))
    assert Image.open(wynik).size == (
        ROZMIAR_ZDJECIA_AUTORA,
        ROZMIAR_ZDJECIA_AUTORA,
    )
    for px in (20, 380):
        assert _kolor(wynik, x=px) == oczekiwany


@pytest.mark.parametrize(
    "obrot,oczekiwany",
    # 90° zgodnie z zegarem: lewa (czerwona) połowa trafia na górę.
    [(90, "czerwony"), (270, "niebieski")],
)
def test_kadr_po_obrocie(obrot, oczekiwany):
    wynik = przetworz_zdjecie_autora(
        _plik(_obraz_cwiartki()), kadr=Kadr(0, 0, 200, obrot)
    )
    assert _kolor(wynik) == oczekiwany


def test_kadr_liczony_po_korekcie_exif():
    exif = Image.Exif()
    exif[0x0112] = 6  # wyświetlać obrócone o 90° zgodnie z zegarem → 200x400
    plik = _plik(_obraz_cwiartki(), exif=exif)
    wynik = przetworz_zdjecie_autora(plik, kadr=Kadr(0, 200, 200))
    assert _kolor(wynik) == "niebieski"


def test_kadr_dosuwany_w_granicach_zaokraglen():
    wynik = przetworz_zdjecie_autora(_plik(_obraz_cwiartki()), kadr=Kadr(201, -1, 200))
    assert _kolor(wynik) == "niebieski"


@pytest.mark.parametrize(
    "kadr", [Kadr(300, 0, 200), Kadr(0, 0, 400), Kadr(-50, 0, 100)]
)
def test_kadr_poza_obrazem_odrzucony(kadr):
    with pytest.raises(ValidationError, match="kadr nie pasuje"):
        przetworz_zdjecie_autora(_plik(_obraz_cwiartki()), kadr=kadr)


def test_parsuj_kadr_puste_to_brak_kadru():
    assert parsuj_kadr("") is None


def test_parsuj_kadr_poprawny():
    assert parsuj_kadr("1,2,300,90") == Kadr(1, 2, 300, 90)


@pytest.mark.parametrize(
    "wartosc",
    ["1,2", "a,b,c,d", "nan,0,10,0", "0,0,0,0", "0,0,-5,0", "0,0,10,45", "1,2,3,0,5"],
)
def test_parsuj_kadr_bledny(wartosc):
    with pytest.raises(ValidationError):
        parsuj_kadr(wartosc)


# --- FD 660: kadr portretowy (3:4) obok kwadratowego ---------------------


def test_kadr_portretowy_daje_zdjecie_3_na_4():
    # 300x400 z lewej części obrazu 400x400.
    obraz = Image.new("RGB", (400, 400), (255, 0, 0))
    obraz.paste((0, 0, 255), (300, 0, 400, 400))
    wynik = przetworz_zdjecie_autora(_plik(obraz), kadr=Kadr(0, 0, 300, 0, 400))
    assert Image.open(wynik).size == (ROZMIAR_ZDJECIA_AUTORA, 533)
    # Niebieski pas z prawej został poza kadrem.
    assert _kolor(wynik, x=390, y=500) == "czerwony"


def test_kadr_portretowy_po_obrocie():
    # 400x200 po obrocie o 90° → 200x400; lewa (czerwona) połowa na górze.
    wynik = przetworz_zdjecie_autora(
        _plik(_obraz_cwiartki()), kadr=Kadr(0, 133, 200, 90, 267)
    )
    assert Image.open(wynik).size == (ROZMIAR_ZDJECIA_AUTORA, 533)
    assert _kolor(wynik, y=520) == "niebieski"


def test_kadr_portretowy_poza_obrazem_odrzucony():
    with pytest.raises(ValidationError, match="kadr nie pasuje"):
        przetworz_zdjecie_autora(
            _plik(_obraz_cwiartki()), kadr=Kadr(0, 0, 200, 0, 267)
        )


def test_parsuj_kadr_portretowy():
    assert parsuj_kadr("1,2,300,400,90") == Kadr(1, 2, 300, 90, 400)
    # Zaokrąglenia z przeglądarki mieszczą się w tolerancji proporcji.
    assert parsuj_kadr("0,0,301,400,0") == Kadr(0, 0, 301, 0, 400)


@pytest.mark.parametrize(
    "wartosc",
    # Proporcje inne niż 1:1 i 3:4, zerowa wysokość, za dużo liczb.
    ["0,0,300,600,0", "0,0,400,300,0", "0,0,300,0,0", "0,0,3,4,0,0"],
)
def test_parsuj_kadr_portretowy_bledny(wartosc):
    with pytest.raises(ValidationError):
        parsuj_kadr(wartosc)


@pytest.mark.parametrize(
    "zapis", ["1,2,300,90", "0,0,300,400,0", "5,6,450,600,270"]
)
def test_zapis_kadru_odwraca_parsowanie(zapis):
    assert zapis_kadru(parsuj_kadr(zapis)) == zapis


def test_stary_kadr_kwadratowy_dalej_dziala():
    # Kadry zapisane przed FD 660 mają cztery liczby i oznaczają kwadrat.
    kadr = parsuj_kadr("200,0,200,0")
    assert kadr.wys == 200
    wynik = przetworz_zdjecie_autora(_plik(_obraz_cwiartki()), kadr=kadr)
    assert Image.open(wynik).size == (
        ROZMIAR_ZDJECIA_AUTORA,
        ROZMIAR_ZDJECIA_AUTORA,
    )
    assert _kolor(wynik) == "niebieski"
