"""Napisy „Dodaj/Zmień …” w adminie: nazwa modelu w bierniku."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from django.utils.translation import override
from model_bakery import baker

from bpp.models import Wydawca
from bpp.templatetags.odmiana import (
    dodaj_w_bierniku,
    odmien_fraze_filter,
    tytul_w_bierniku,
)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "model,napis",
    [
        ("wydawca", "Dodaj wydawcę"),
        ("autor", "Dodaj autora"),
        ("jednostka", "Dodaj jednostkę"),
        ("konferencja", "Dodaj konferencję"),
        ("dyscyplina_naukowa", "Dodaj dyscyplinę naukową"),
        ("praca_doktorska", "Dodaj pracę doktorską"),
        ("typ_odpowiedzialnosci", "Dodaj typ odpowiedzialności"),
        ("wydawnictwo_ciagle", "Dodaj wydawnictwo ciągłe"),
    ],
)
def test_przycisk_dodaj_nad_lista_w_bierniku(admin_client, model, napis):
    res = admin_client.get(reverse(f"admin:bpp_{model}_changelist"))
    assert res.status_code == 200
    assert napis in " ".join(res.content.decode().split())


@pytest.mark.parametrize(
    "nazwa,biernik",
    [
        ("typ MNiSW", "typ MNiSW"),
        ("Rodzaj autora", "Rodzaj autora"),
        ("Źródło danych", "Źródło danych"),
        ("Organ przyznający nagrodę", "Organ przyznający nagrodę"),
        ("użytkownik", "użytkownika"),
    ],
)
def test_biernik_nazw_modeli(nazwa, biernik):
    with override("pl"):
        assert odmien_fraze_filter(nazwa, "biernik") == biernik


def _formularz_dodawania(client, model):
    res = client.get(reverse(f"admin:bpp_{model}_add"))
    assert res.status_code == 200
    return BeautifulSoup(res.content, "html.parser")


@pytest.mark.django_db
def test_tytul_i_sciezka_formularza_dodawania(admin_client):
    strona = _formularz_dodawania(admin_client, "wydawca")
    assert "Dodaj wydawcę" in strona.title.text
    assert "Dodaj wydawcę" in [h.text.strip() for h in strona.find_all("h1")]
    assert "Dodaj wydawcę" in [li.text.strip() for li in strona.find_all("li")]
    assert "Dodaj wydawca" not in strona.text


@pytest.mark.django_db
def test_przycisk_dodawania_wiersza_i_dymek_plusa(admin_client):
    strona = _formularz_dodawania(admin_client, "wydawnictwo_zwarte")
    przyciski = {a.text.strip() for a in strona.select("a.grp-add-handler strong")}
    assert "Dodaj nagrodę" in przyciski
    dymki = {a.get("title") for a in strona.select("a.add-related")}
    assert "Dodaj licencję OpenAccess" in dymki
    for napis in przyciski | dymki:
        assert "kolejne(go)" not in napis


def test_wlasny_tytul_zostaje():
    assert tytul_w_bierniku("Własny tytuł", Wydawca._meta) == "Własny tytuł"


def test_dodaj_w_bierniku_po_angielsku_bez_zmian():
    with override("en"):
        assert dodaj_w_bierniku("Add another nagroda", "nagroda") == (
            "Add another nagroda"
        )


@pytest.mark.django_db
def test_tytul_edycji_i_listy(admin_client):
    wydawca = baker.make(Wydawca, nazwa="Czytelnik")
    res = admin_client.get(reverse("admin:bpp_wydawca_change", args=(wydawca.pk,)))
    strona = BeautifulSoup(res.content, "html.parser")
    assert "Zmień wydawcę" in strona.title.text
    assert "Zmień wydawcę" in [h.text.strip() for h in strona.find_all("h1")]

    res = admin_client.get(reverse("admin:bpp_wydawca_changelist"))
    strona = BeautifulSoup(res.content, "html.parser")
    assert "Wybierz wydawcę do zmiany" in strona.title.text


def test_dodaj_w_bierniku_nie_oznacza_zwyklego_tekstu_jako_bezpieczny():
    from django.utils.safestring import SafeString

    from bpp.templatetags.odmiana import dodaj_w_bierniku

    wynik = dodaj_w_bierniku("<script>x</script>", "nagroda")

    assert wynik == "<script>x</script>"
    assert not isinstance(wynik, SafeString)
