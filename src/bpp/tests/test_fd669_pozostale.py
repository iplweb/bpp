"""FD 669: lata, źródła, wydawcy i strony błędów po angielsku (cookie ``en``)."""

import re

import pytest
from django.conf import settings
from django.urls import reverse
from model_bakery import baker


def _pobierz(client, url, jezyk=None, status=200):
    if jezyk:
        client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url, follow=True)
    assert odpowiedz.status_code == status
    tresc = odpowiedz.content.decode("utf-8")
    assert re.search(rf'<html[^>]*lang="{jezyk or "pl"}"', tresc)
    return tresc


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa_url,angielskie,polskie",
    [
        ("bpp:browse_lata", "Browse publications by year", "Przeglądaj publikacje"),
        ("bpp:browse_zrodla", "Index of sources", "Indeks źródeł"),
        ("bpp:browse_wydawcy", "Index of publishers", "Indeks wydawców"),
    ],
)
def test_indeksy_po_angielsku_i_po_polsku(
    client, uczelnia, nazwa_url, angielskie, polskie
):
    url = reverse(nazwa_url)
    tresc_pl = _pobierz(client, url)
    assert polskie in tresc_pl
    assert angielskie not in tresc_pl

    tresc_en = _pobierz(client, url, "en")
    assert angielskie in tresc_en
    assert polskie not in tresc_en


@pytest.mark.django_db
def test_strona_zrodla_po_angielsku(client, uczelnia, zrodlo):
    tresc = _pobierz(client, reverse("bpp:browse_zrodlo", args=(zrodlo.slug,)), "en")
    assert ">Sources</a>" in tresc
    # Nazwa źródła z bazy zostaje bez zmian.
    assert zrodlo.nazwa in tresc


@pytest.mark.django_db
def test_strona_wydawcy_po_angielsku(client, uczelnia):
    wydawca = baker.make("bpp.Wydawca", nazwa="Wydawnictwo Testowe")
    tresc = _pobierz(client, reverse("bpp:browse_wydawca", args=(wydawca.slug,)), "en")
    assert ">Publishers</a>" in tresc
    assert "Wydawnictwo Testowe" in tresc


@pytest.mark.django_db
def test_strona_404_po_angielsku(client, uczelnia):
    tresc = _pobierz(client, "/bpp/nie-ma-takiej-strony/", "en", status=404)
    assert "Page not found" in tresc
    tresc = _pobierz(client, "/bpp/nie-ma-takiej-strony/", "pl", status=404)
    assert "Nie znaleziono strony" in tresc


@pytest.mark.django_db
def test_ulatwienia_dostepu_po_angielsku(client, uczelnia):
    url = reverse("bpp:browse_ulatwienia_dostepu")
    tresc_pl = _pobierz(client, url)
    assert "Wielkość tekstu" in tresc_pl
    assert "Przywróć domyślne" in tresc_pl

    tresc = _pobierz(client, url, "en")
    for tekst in [
        "<h1>Accessibility</h1>",
        "Text size",
        "High contrast",
        "Restore defaults",
        "The settings are remembered only by this browser.",
        ">accessibility</a>",
    ]:
        assert tekst in tresc, tekst
    for tekst in ["Ułatwienia dostępu", "Wielkość tekstu", "Przywróć domyślne"]:
        assert tekst not in tresc, tekst
