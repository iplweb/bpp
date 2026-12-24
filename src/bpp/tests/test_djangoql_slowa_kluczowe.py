"""Zapytania DjangoQL po słowach kluczowych rekordu.

``Rekord.slowa_kluczowe`` idzie przez widok ``SlowaKluczoweView``, który nie ma
pola ``content_object`` wymaganego przez taggit — każde takie zapytanie
kończyło się nieobsłużonym ``FieldDoesNotExist`` (błąd 500).
"""

import pytest

from bpp.tests.util import any_ciagle
from bpp.views.zapytanie import wykonaj_zapytanie


@pytest.fixture
def prace(standard_data, denorms):
    for tytul, slowa in [
        ("A", ["rak płuca", "onkologia"]),
        ("B", ["kardiologia"]),
        ("C", []),
    ]:
        praca = any_ciagle(tytul_oryginalny=tytul)
        praca.slowa_kluczowe.add(*slowa)
    denorms.flush()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "zapytanie,tytuly",
    [
        ('slowa_kluczowe.name = "kardiologia"', "B"),
        ('slowa_kluczowe.name ~ "RAK"', "A"),
        ('slowa_kluczowe.name in ("onkologia", "kardiologia")', "AB"),
        ('slowa_kluczowe.name ~ "o"', "AB"),
        ('slowa_kluczowe.name !~ "rak"', "BC"),
        ('slowa_kluczowe.name != "onkologia"', "BC"),
        ("slowa_kluczowe = None", "C"),
        ("slowa_kluczowe != None", "AB"),
        ("slowa_kluczowe__count = 2", "A"),
        ('tytul_oryginalny = "C" or slowa_kluczowe.name ~ "kardio"', "BC"),
    ],
)
def test_zapytanie_po_slowach_kluczowych(prace, zapytanie, tytuly):
    wynik = wykonaj_zapytanie("rekord", zapytanie)
    assert wynik.error is None
    znalezione = [r.tytul_oryginalny for r in wynik.queryset]
    assert sorted(znalezione) == list(tytuly)
