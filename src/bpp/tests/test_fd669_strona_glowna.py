"""FD 669: strona główna uczelni po angielsku (ciasteczko języka ``en``)."""

import pytest
from django.conf import settings


def _strona_glowna(client, jezyk=None):
    if jezyk:
        client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get("/")
    assert odpowiedz.status_code == 200
    return odpowiedz.content.decode("utf-8")


ANGIELSKIE = (
    "Browse the latest works",
    "Text search",
    "Browse the publication database",
    ">Authors</h4>",
    ">Units</h4>",
    ">Sources</h4>",
    ">Publishers</h4>",
    ">Years</h4>",
    "Browse by year of publication",
    "Discover Bibliografia Publikacji Pracowników",
    "BPP tips:",
)

POLSKIE = (
    "Przeglądaj najnowsze prace",
    "Wyszukaj tekstem",
    "Przeglądaj bazę publikacji",
    ">Autorzy</h4>",
    ">Jednostki</h4>",
    ">Źródła</h4>",
    ">Wydawcy</h4>",
    ">Lata</h4>",
    "Przeglądaj według roku wydania",
    "</i>Poznaj Bibliografię Publikacji Pracowników",
    "Porady BPP:",
)


@pytest.mark.django_db
def test_strona_glowna_po_angielsku(client, uczelnia):
    tresc = _strona_glowna(client, "en")
    for tekst in ANGIELSKIE:
        assert tekst in tresc, tekst
    for tekst in POLSKIE:
        assert tekst not in tresc, tekst


@pytest.mark.django_db
@pytest.mark.parametrize("jezyk", [None, "pl"])
def test_strona_glowna_po_polsku_bez_zmian(client, uczelnia, jezyk):
    tresc = _strona_glowna(client, jezyk)
    for tekst in POLSKIE:
        assert tekst in tresc, tekst
    for tekst in ANGIELSKIE:
        assert tekst not in tresc, tekst


@pytest.mark.django_db
def test_wybor_jednostki_po_angielsku(client, uczelnia, jednostka):
    """Nagłówek „Wybierz jednostkę” — po angielsku z angielską nazwą struktury."""
    uczelnia.pokazuj_jednostki_na_pierwszej_stronie = True
    uczelnia.save()

    assert "Wybierz jednostkę" in _strona_glowna(client)
    tresc = _strona_glowna(client, "en")
    assert "Choose a unit" in tresc
