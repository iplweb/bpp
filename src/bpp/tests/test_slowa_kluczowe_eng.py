"""Angielskie słowa kluczowe: dzielenie w formularzu i zapytania DjangoQL."""

import pytest

from bpp.djangoql_schema import BppQLSchema, BppQLSchemaOgraniczony, RekordLLMSchema
from bpp.models import Rekord, Wydawnictwo_Ciagle
from bpp.tests.util import any_ciagle
from bpp.views.zapytanie import wykonaj_zapytanie


@pytest.fixture
def pole():
    return Wydawnictwo_Ciagle._meta.get_field("slowa_kluczowe_eng").formfield()


@pytest.mark.parametrize(
    "tekst,slowa",
    [
        ("cancer, heart", ["cancer", "heart"]),
        ("cancer; heart ;", ["cancer", "heart"]),
        ("2,4-D; glyphosate", ["2,4-D", "glyphosate"]),
        ("cancer\r\nheart", ["cancer", "heart"]),
        ("cancer; cancer;; heart", ["cancer", "heart"]),
        ("", []),
    ],
)
def test_formularz_dzieli_liste(pole, tekst, slowa):
    assert pole.clean(tekst) == slowa


@pytest.mark.parametrize(
    "slowa", [["cancer", "heart"], ["2,4-D", "glyphosate"], ["2,4-D"], []]
)
def test_ponowny_zapis_formularza_nie_zmienia_slow(pole, slowa):
    tekst = pole.prepare_value(slowa)
    assert pole.clean(tekst) == slowa
    assert not pole.has_changed(slowa, tekst)


def test_formularz_rozdziela_dawniej_sklejone_slowa(pole):
    assert pole.clean(pole.prepare_value(["a; b; c"])) == ["a", "b", "c"]


def test_za_dlugie_slowo_to_blad_formularza(pole):
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        pole.clean("x" * 256)


@pytest.fixture
def prace(standard_data, denorms):
    for tytul, slowa in [
        ("A", ["Lung cancer", "oncology"]),
        ("B", ["cardiology", "100%_pure"]),
        ("C", None),
        ("D", []),
    ]:
        any_ciagle(tytul_oryginalny=tytul, slowa_kluczowe_eng=slowa)
    denorms.flush()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "zapytanie,tytuly",
    [
        ('slowa_kluczowe_eng = "cardiology"', "B"),
        ('slowa_kluczowe_eng = "cardio"', ""),
        ('slowa_kluczowe_eng != "oncology"', "BCD"),
        ('slowa_kluczowe_eng ~ "CANCER"', "A"),
        ('slowa_kluczowe_eng !~ "cancer"', "BCD"),
        ('slowa_kluczowe_eng ~ "0%_p"', "B"),
        ('slowa_kluczowe_eng ~ "c%y"', ""),
        ('slowa_kluczowe_eng startswith "onco"', "A"),
        ('slowa_kluczowe_eng endswith "logy"', "AB"),
        ('slowa_kluczowe_eng not endswith "logy"', "CD"),
        ('slowa_kluczowe_eng in ("oncology", "cardiology")', "AB"),
        ('slowa_kluczowe_eng not in ("oncology")', "BCD"),
        ("slowa_kluczowe_eng = None", "CD"),
        ("slowa_kluczowe_eng != None", "AB"),
    ],
)
def test_zapytanie_po_angielskich_slowach(prace, zapytanie, tytuly):
    wynik = wykonaj_zapytanie("rekord", zapytanie)
    assert wynik.error is None
    assert sorted(r.tytul_oryginalny for r in wynik.queryset) == list(tytuly)


@pytest.mark.django_db
def test_zapytanie_nieobslugiwany_operator_to_czytelny_blad(prace):
    wynik = wykonaj_zapytanie("rekord", 'slowa_kluczowe_eng > "a"')
    assert "lista słów" in str(wynik.error)


@pytest.mark.parametrize(
    "schemat", [BppQLSchema, BppQLSchemaOgraniczony, RekordLLMSchema]
)
def test_kazdy_schemat_zna_pole_jako_tekst(schemat):
    """Admin, „Szukaj zapytaniem” oraz API/LLM mają osobne schematy."""
    pole = schemat(Rekord).models["bpp.rekord"]["slowa_kluczowe_eng"]
    assert pole.type == "str"
