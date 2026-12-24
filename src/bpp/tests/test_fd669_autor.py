"""FD 669: strona autora i indeks autorów po angielsku (ciasteczko języka)."""

from datetime import date

import pytest
from django.conf import settings
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Autor_Jednostka

pytestmark = pytest.mark.django_db


@pytest.fixture
def autor_w_jednostce(uczelnia, jednostka, wydawnictwo_ciagle, wydawnictwo_zwarte):
    autor = baker.make(Autor, nazwisko="Angielski", imiona="Jan")
    Autor_Jednostka.objects.create(
        autor=autor, jednostka=jednostka, rozpoczal_prace=date(2020, 1, 1)
    )
    # Dwie prace — przy mniejszej liczbie strona nie pokazuje wyszukiwarki.
    wydawnictwo_ciagle.dodaj_autora(autor, jednostka)
    wydawnictwo_zwarte.dodaj_autora(autor, jednostka)
    return autor


def _pobierz(client, adres, jezyk=None):
    if jezyk:
        client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(adres)
    assert odpowiedz.status_code == 200
    return odpowiedz.content.decode("utf-8")


def _adres_autora(autor):
    return reverse("bpp:browse_autor", args=(autor.slug,))


def test_strona_autora_po_angielsku(client, autor_w_jednostce):
    tresc = _pobierz(client, _adres_autora(autor_w_jednostce), "en")
    assert '<html class="no-js" lang="en"' in tresc
    for tekst in (
        ">Authors</a>",
        "Show all works (",
        "Search the author",
        "Search publications",
        "Results title",
        "Current unit",
        "Share",
        # Nazwa sekcji z Pythona (katalog sekcji strony autora).
        "Summary of research output in the database",
    ):
        assert tekst in tresc, tekst
    assert "Pokaż wszystkie prace" not in tresc
    assert "Wyszukaj publikacje autora" not in tresc


@pytest.mark.parametrize("jezyk", [None, "pl"])
def test_strona_autora_po_polsku_bez_zmian(client, autor_w_jednostce, jezyk):
    tresc = _pobierz(client, _adres_autora(autor_w_jednostce), jezyk)
    for tekst in (
        ">Autorzy</a>",
        "Pokaż wszystkie prace (",
        "Wyszukaj publikacje autora",
        "Szukaj publikacji",
        "Tytuł wyników",
        "Aktualna jednostka",
        "Udostępnij",
        "Podsumowanie dorobku w bazie danych",
    ):
        assert tekst in tresc, tekst
    assert "Show all works" not in tresc


def test_indeks_autorow_po_angielsku(client, autor_w_jednostce):
    tresc = _pobierz(client, reverse("bpp:browse_autorzy"), "en")
    assert "Author index" in tresc
    assert "Indeks autorów" not in tresc
    assert "Angielski" in tresc  # dane z bazy bez zmian


@pytest.mark.parametrize("jezyk", [None, "pl"])
def test_indeks_autorow_po_polsku_bez_zmian(client, autor_w_jednostce, jezyk):
    tresc = _pobierz(client, reverse("bpp:browse_autorzy"), jezyk)
    assert "Indeks autorów" in tresc
    assert "Author index" not in tresc
