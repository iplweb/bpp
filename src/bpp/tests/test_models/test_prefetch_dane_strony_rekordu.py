"""Autorzy na stronie rekordu: uczelnia jednostki i dyscyplina doklejane
osobnym zapytaniem, a nie złączeniem w zapytaniu o autorów.

Złączenie z ``bpp_uczelnia`` (ok. 130 kolumn) i z dyscypliną wydłużało
planowanie zapytania o autorów (na produkcji 6–9 ms na stronę), a wiersz
Uczelni powtarzał się przy każdym autorze.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from model_bakery import baker

from bpp.models import (
    Autor,
    Autor_Dyscyplina,
    Dyscyplina_Naukowa,
    Jednostka,
    Rekord,
    Wydawnictwo_Ciagle,
)
from bpp.models.util import prefetch_dane_strony_rekordu

# ``dodaj_autora`` potrzebuje typu „autor”; transakcyjny sąsiad w tym samym
# workerze potrafi wymieść słownik (TRUNCATE).
pytestmark = pytest.mark.usefixtures("typy_odpowiedzialnosci")


def _praca_z_autorami(uczelnia, liczba=3):
    praca = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Praca", rok=2020)
    jednostka = baker.make(Jednostka, uczelnia=uczelnia, skupia_pracownikow=True)
    dyscyplina = baker.make(Dyscyplina_Naukowa)
    for i in range(liczba):
        autor = baker.make(Autor, nazwisko=f"Nazwisko{i}", imiona="Jan")
        if i:
            Autor_Dyscyplina.objects.create(
                autor=autor, rok=praca.rok, dyscyplina_naukowa=dyscyplina
            )
        praca.dodaj_autora(
            autor,
            jednostka,
            kolejnosc=i,
            dyscyplina_naukowa=dyscyplina if i else None,
        )
    return praca, dyscyplina


@pytest.mark.django_db
def test_zapytanie_o_autorow_bez_zlaczenia_z_uczelnia(uczelnia):
    praca, _ = _praca_z_autorami(uczelnia)

    with CaptureQueriesContext(connection) as zapytania:
        prefetch_dane_strony_rekordu(praca)

    o_autorow = [
        q["sql"] for q in zapytania if 'FROM "bpp_wydawnictwo_ciagle_autor"' in q["sql"]
    ]
    assert len(o_autorow) == 1
    assert '"bpp_uczelnia"' not in o_autorow[0]
    assert '"bpp_dyscyplina_naukowa"' not in o_autorow[0]


@pytest.mark.django_db
def test_uczelnia_i_dyscyplina_dostepne_bez_zapytan(
    uczelnia, django_assert_num_queries
):
    praca, dyscyplina = _praca_z_autorami(uczelnia)

    prefetch_dane_strony_rekordu(praca)
    wpisy = praca.autorzy_dla_opisu()

    with django_assert_num_queries(0):
        assert [w.jednostka.uczelnia.nazwa for w in wpisy] == [uczelnia.nazwa] * 3
        assert [w.dyscyplina_naukowa for w in wpisy] == [None, dyscyplina, dyscyplina]
    # Jedna instancja uczelni dla wszystkich wpisów, nie kopia na autora.
    assert len({id(w.jednostka.uczelnia) for w in wpisy}) == 1


@pytest.mark.django_db
def test_skrocony_bez_prefetchu_tez_dokleja_uczelnie(
    uczelnia, django_assert_num_queries
):
    praca, dyscyplina = _praca_z_autorami(uczelnia)

    box = praca.autorzy_dla_opisu_skrocony(uczelnia=uczelnia)

    with django_assert_num_queries(0):
        assert all(w.jednostka.uczelnia == uczelnia for w in box["wszyscy"])
        assert box["wszyscy"][1].dyscyplina_naukowa == dyscyplina
    assert all(w.czy_nasz for w in box["wszyscy"])


@pytest.mark.django_db
@pytest.mark.parametrize(
    "procenty,oczekiwane",
    [([None, None, None], False), ([None, 0, None], False), ([None, 50, 0], True)],
)
def test_ma_procenty_z_prefetchu_bez_zapytan(
    uczelnia, django_assert_num_queries, procenty, oczekiwane
):
    praca, _ = _praca_z_autorami(uczelnia)
    for wpis, procent in zip(
        praca.autorzy_set.order_by("kolejnosc"), procenty, strict=True
    ):
        wpis.procent = procent
        wpis.save()
    # Ścieżka bez prefetchu (zapytanie EXISTS) daje ten sam wynik.
    assert praca.ma_procenty() is oczekiwane

    prefetch_dane_strony_rekordu(praca)
    with django_assert_num_queries(0):
        assert praca.ma_procenty() is oczekiwane


@pytest.mark.django_db
@pytest.mark.parametrize("przypieta,oczekiwane", [(True, False), (False, True)])
def test_ma_odpiete_dyscypliny_z_prefetchu_bez_zapytan(
    uczelnia, django_assert_num_queries, przypieta, oczekiwane
):
    praca, _ = _praca_z_autorami(uczelnia)
    # Autor bez dyscypliny i z odznaczonym "przypięciem" się nie liczy.
    bez_dyscypliny = praca.autorzy_set.get(kolejnosc=0)
    bez_dyscypliny.przypieta = False
    bez_dyscypliny.save()
    z_dyscyplina = praca.autorzy_set.get(kolejnosc=1)
    z_dyscyplina.przypieta = przypieta
    z_dyscyplina.save()

    assert Rekord.objects.get_for_model(praca).ma_odpiete_dyscypliny is oczekiwane

    rekord = Rekord.objects.get_for_model(praca)
    prefetch_dane_strony_rekordu(rekord.original)
    with django_assert_num_queries(0):
        assert rekord.ma_odpiete_dyscypliny is oczekiwane
