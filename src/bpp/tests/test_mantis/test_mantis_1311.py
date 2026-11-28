"""Mantis 1311: podpowiedzi „Wpisz, aby wyszukać” pokazują funkcję autora,
która nie ma się pokazywać za nazwiskiem (``pokazuj_za_nazwiskiem=False``)."""

import pytest
from model_bakery import baker

from bpp.models import Autor, Funkcja_Autora
from bpp.views.autocomplete.navigation import GlobalNavigationAutocomplete


@pytest.mark.django_db
def test_funkcja_ukryta_nie_pokazuje_sie_w_podpowiedzi():
    funkcja = baker.make(
        Funkcja_Autora, nazwa="kierownik tajny", pokazuj_za_nazwiskiem=False
    )
    autor = baker.make(
        Autor, imiona="Jan", nazwisko="Kowalski", aktualna_funkcja=funkcja
    )
    label = GlobalNavigationAutocomplete().get_result_label(autor)
    assert "kierownik tajny" not in label


@pytest.mark.django_db
def test_funkcja_jawna_pokazuje_sie_w_podpowiedzi():
    funkcja = baker.make(
        Funkcja_Autora, nazwa="profesor uczelni", pokazuj_za_nazwiskiem=True
    )
    autor = baker.make(
        Autor, imiona="Jan", nazwisko="Kowalski", aktualna_funkcja=funkcja
    )
    label = GlobalNavigationAutocomplete().get_result_label(autor)
    assert "profesor uczelni" in label
