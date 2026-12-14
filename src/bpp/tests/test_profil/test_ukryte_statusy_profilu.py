"""Profil autora nie zdradza informacji pochodzących WYŁĄCZNIE z prac
o statusach korekty ukrytych przed oglądającym (kanał „podglad”).

Dotyczy danych liczonych poza „indeksem prac” profilu: rankingu
współautorów (``AuthorConnection`` liczy globalnie), filtrów lat i jednostek
w wyszukiwarce na profilu, sekcji „Cytowania” i „Stopnie naukowe”.
Redakcja (``moze_wprowadzac_dane``) widzi wszystko.
"""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Status_Korekty, Ukryj_Status_Korekty
from bpp.profil_autora_dane import _wspolautorzy
from fixtures.conftest_publications import (
    _doktorat_maker,
    _wydawnictwo_ciagle_maker,
)
from powiazania_autorow.core import calculate_author_connections

pytestmark = pytest.mark.django_db


@pytest.fixture
def ukryty_status(uczelnia):
    status = baker.make(Status_Korekty, nazwa="ukryty-profil")
    Ukryj_Status_Korekty.objects.create(
        uczelnia=uczelnia,
        status_korekty=status,
        multiwyszukiwarka=False,
        podglad=True,
        raporty=False,
        rankingi=False,
        sloty=False,
        api=False,
        cerif=False,
    )
    return status


@pytest.fixture
def dorobek(
    uczelnia,
    autor_jan_nowak,
    jednostka,
    druga_jednostka,
    ukryty_status,
    charaktery_formalne,
    typy_odpowiedzialnosci,
    jezyki,
    statusy_korekt,
    typy_kbn,
):
    """Autor z dwiema widocznymi pracami (2020, z „Widocznym”) i dwiema
    ukrytymi (2021, z „Ukrytowskim”, w drugiej jednostce, z cytowaniami)."""
    widoczny = baker.make(Autor, nazwisko="Widoczny", imiona="Adam")
    ukryty = baker.make(Autor, nazwisko="Ukrytowski", imiona="Bogdan")
    for nr in range(2):
        praca = _wydawnictwo_ciagle_maker(
            tytul_oryginalny=f"Widoczna {nr}", rok=2020, liczba_cytowan=3
        )
        praca.dodaj_autora(autor_jan_nowak, jednostka)
        praca.dodaj_autora(widoczny, jednostka)
    for nr in range(2):
        praca = _wydawnictwo_ciagle_maker(
            tytul_oryginalny=f"Ukryta {nr}",
            rok=2021,
            status_korekty=ukryty_status,
            liczba_cytowan=500,
        )
        praca.dodaj_autora(autor_jan_nowak, druga_jednostka)
        praca.dodaj_autora(ukryty, druga_jednostka)
    calculate_author_connections()
    return autor_jan_nowak


def _strona(client, autor):
    return client.get(reverse("bpp:browse_autor", args=(autor.slug,)))


def test_wspolautorzy_anonim_bez_wspolautorow_z_ukrytych_prac(rf, dorobek):
    from django.contrib.auth.models import AnonymousUser

    request = rf.get("/")
    request.user = AnonymousUser()
    dane = _wspolautorzy(dorobek, 10, request)
    assert [(w["autor"].nazwisko, w["liczba"]) for w in dane["wspolautorzy"]] == [
        ("Widoczny", 2)
    ]


def test_wspolautorzy_redakcja_widzi_wszystkich(rf, dorobek, admin_user):
    request = rf.get("/")
    request.user = admin_user
    dane = _wspolautorzy(dorobek, 10, request)
    assert sorted(
        (w["autor"].nazwisko, w["liczba"]) for w in dane["wspolautorzy"]
    ) == [("Ukrytowski", 2), ("Widoczny", 2)]


def test_strona_autora_anonim_nie_widzi_danych_z_ukrytych_prac(
    client, dorobek, druga_jednostka, uczelnia
):
    uczelnia.pokazuj_liczbe_cytowan_na_stronie_autora = "always"
    uczelnia.save()
    tresc = _strona(client, dorobek).content.decode()
    assert "Widoczny" in tresc
    # Ranking współautorów.
    assert "Ukrytowski" not in tresc
    # Filtry wyszukiwarki: rok i jednostka tylko z ukrytych prac.
    assert 'value="2021"' not in tresc
    assert f'id="jednostka_{druga_jednostka.pk}"' not in tresc
    # Cytowania: tylko z widocznych prac (2 × 3), bez 2 × 500.
    assert "1006" not in tresc
    assert "<strong>Liczba cytowań:</strong> 6" in tresc


def test_strona_autora_redakcja_widzi_dane_z_ukrytych_prac(
    admin_client, dorobek, druga_jednostka, uczelnia, jednostka
):
    uczelnia.pokazuj_liczbe_cytowan_na_stronie_autora = "always"
    uczelnia.save()
    tresc = _strona(admin_client, dorobek).content.decode()
    assert "Ukrytowski" in tresc
    assert 'value="2021"' in tresc
    assert f'id="jednostka_{druga_jednostka.pk}"' in tresc
    assert "<strong>Liczba cytowań:</strong> 1006" in tresc


def test_stopnie_naukowe_bez_ukrytego_doktoratu(
    client, admin_client, dorobek, jednostka, ukryty_status
):
    _doktorat_maker(
        tytul_oryginalny="Doktorat ukryty",
        autor=dorobek,
        jednostka=jednostka,
        status_korekty=ukryty_status,
    )
    assert "Doktorat ukryty" not in _strona(client, dorobek).content.decode()
    assert "Doktorat ukryty" in _strona(admin_client, dorobek).content.decode()
