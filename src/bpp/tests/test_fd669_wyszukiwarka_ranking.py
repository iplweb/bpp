"""FD 669: wyszukiwarka (multiseek) i ranking autorów po angielsku.

Etykiety PÓL wyszukiwarki zostają po polsku — multiseek rozpoznaje pole po
etykiecie (zapisane formularze). Tłumaczymy resztę strony, typy raportu
i sortowanie. Operator zapisany w formularzu w jednym języku działa po
przełączeniu na drugi (``dawne_etykiety._przetlumacz_warunek``).
"""

import json

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import translation
from multiseek.views import MULTISEEK_SESSION_KEY

from bpp.models import OpcjaWyswietlaniaField
from bpp.multiseek_registry import registry
from bpp.multiseek_registry.dawne_etykiety import popraw_formularz


def _jezyk(client, kod):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = kod


def _pobierz(client, url, jezyk=None):
    if jezyk:
        _jezyk(client, jezyk)
    odpowiedz = client.get(url)
    assert odpowiedz.status_code == 200
    return odpowiedz.content.decode("utf-8")


# --- Wyszukiwarka --------------------------------------------------------------


@pytest.mark.django_db
def test_wyszukiwarka_po_angielsku(client, uczelnia):
    tresc = _pobierz(client, reverse("multiseek:index"), "en")
    for tekst in ("Show results", "Clear form", "ascending", "Report"):
        assert tekst in tresc, tekst
    # Typ raportu i sortowanie też po angielsku.
    assert ">list</option>" in tresc
    assert ">year</option>" in tresc


@pytest.mark.django_db
def test_wyszukiwarka_po_polsku_bez_zmian(client, uczelnia):
    for jezyk in (None, "pl"):
        tresc = _pobierz(client, reverse("multiseek:index"), jezyk)
        for tekst in ("Wyświetl wyniki", "Wyczyść formularz", "rosnąco"):
            assert tekst in tresc, tekst
        assert ">lista</option>" in tresc
        assert "Show results" not in tresc


@pytest.mark.django_db
def test_wyniki_wyszukiwania_po_angielsku(client, uczelnia):
    tresc = _pobierz(client, reverse("multiseek:results"), "en")
    assert "Search results" in tresc
    assert "Rezultaty wyszukiwania" not in tresc


def _formularz(operator):
    return json.dumps(
        {
            "form_data": [
                None,
                {
                    "field": "Punkty MNiSW",
                    "operator": operator,
                    "value": 777,
                    "prev_op": None,
                },
            ],
            "ordering": {"order_0": "2"},
            "report_type": "0",
        }
    )


def _operator(kod):
    pole = registry.get_field_by_name("Punkty MNiSW")
    with translation.override(kod):
        return str(pole.ops[0])


@pytest.mark.parametrize("z_jezyka,na_jezyk", [("pl", "en"), ("en", "pl")])
def test_operator_z_innego_jezyka_jest_tlumaczony(z_jezyka, na_jezyk):
    """Formularz zbudowany po polsku działa po przełączeniu na angielski
    (i odwrotnie): operator dostaje brzmienie języka bieżącego."""
    with translation.override(na_jezyk):
        poprawiony = popraw_formularz(_formularz(_operator(z_jezyka)))
    assert poprawiony is not None
    assert json.loads(poprawiony)["form_data"][1]["operator"] == _operator(na_jezyk)


def test_operator_w_biezacym_jezyku_bez_zmian():
    with translation.override("pl"):
        assert popraw_formularz(_formularz(_operator("pl"))) is None


@pytest.mark.django_db
def test_polski_formularz_w_sesji_dziala_po_angielsku(client, uczelnia):
    sesja = client.session
    sesja[MULTISEEK_SESSION_KEY] = _formularz(_operator("pl"))
    sesja.save()

    _jezyk(client, "en")
    odpowiedz = client.get(reverse("multiseek:results"))

    assert odpowiedz.status_code == 200
    zapisany = json.loads(client.session[MULTISEEK_SESSION_KEY])
    assert zapisany["form_data"][1]["operator"] == _operator("en")


# --- Ranking autorów -----------------------------------------------------------


@pytest.fixture
def ranking_publiczny(uczelnia):
    uczelnia.pokazuj_ranking_autorow = OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE
    uczelnia.save()
    return uczelnia


@pytest.mark.django_db
def test_ranking_formularz_po_angielsku(client, ranking_publiczny):
    tresc = _pobierz(client, reverse("bpp:ranking_autorow_formularz"), "en")
    for tekst in ("Author ranking", "From year", "Output format"):
        assert tekst in tresc, tekst
    assert "Ranking autorów" not in tresc


@pytest.mark.django_db
def test_ranking_formularz_po_polsku_bez_zmian(client, ranking_publiczny):
    tresc = _pobierz(client, reverse("bpp:ranking_autorow_formularz"))
    for tekst in ("Ranking autorów", "Od roku", "Format wyjściowy"):
        assert tekst in tresc, tekst


@pytest.mark.django_db
def test_ranking_wyniki_po_angielsku(client, ranking_publiczny):
    url = reverse("bpp:ranking-autorow", args=(2020, 2022))
    tresc = _pobierz(client, url, "en")
    for tekst in ("Author ranking for 2020 - 2022", "MNiSW points", "Year range:"):
        assert tekst in tresc, tekst


@pytest.mark.django_db
def test_ranking_wyniki_po_polsku_bez_zmian(client, ranking_publiczny):
    url = reverse("bpp:ranking-autorow", args=(2020, 2022))
    tresc = _pobierz(client, url)
    for tekst in ("Ranking autorów za lata 2020 - 2022", "Punkty MNiSW"):
        assert tekst in tresc, tekst
