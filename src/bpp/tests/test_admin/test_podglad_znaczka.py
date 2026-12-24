"""Podgląd wyglądu znaczków Altmetric i PlumX pod listami w adminie uczelni."""

import html
import json
import re

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from bpp.admin.widgets.podglad_znaczka import sciezka_obrazka
from bpp.models.uczelnia import TypZnaczkaAltmetric, WygladPlumX

LISTY = [("altmetric", TypZnaczkaAltmetric), ("plumx", WygladPlumX)]


@pytest.mark.parametrize(
    "serwis,wartosc",
    [(serwis, w) for serwis, choices in LISTY for w in choices.values],
)
def test_kazda_opcja_ma_obrazek(serwis, wartosc):
    """Nowa opcja na liście bez zrzutu w static wywala ten test."""
    assert finders.find(sciezka_obrazka(serwis, wartosc)), (
        f"Brak obrazka podglądu {sciezka_obrazka(serwis, wartosc)} — zrób zrzut "
        "widżetu i dodaj go do src/bpp/static/"
    )


@pytest.mark.django_db
def test_strona_uczelni_ma_podglad(admin_app, uczelnia):
    uczelnia.altmetric_typ_znaczka = TypZnaczkaAltmetric.LARGE_DONUT
    uczelnia.plumx_wyglad = WygladPlumX.SUMMARY
    uczelnia.save()

    res = admin_app.get(reverse("admin:bpp_uczelnia_change", args=(uczelnia.pk,)))
    tresc = res.text

    assert tresc.count('class="bpp-podglad-znaczka"') == 2
    # Nazwy w static mają hash (ManifestStaticFilesStorage).
    assert re.search(r"bpp/js/admin-podglad-znaczka\.(\w+\.)?js", tresc)
    assert re.search(r'src="[^"]*/altmetric-large-donut\.(\w+\.)?png"', tresc)
    assert re.search(r'src="[^"]*/plumx-summary\.(\w+\.)?png"', tresc)

    # Mapa obrazków dla JS ma wpis dla każdej opcji obu list.
    mapy = [
        json.loads(html.unescape(kawalek.split('"', 1)[0]))
        for kawalek in tresc.split('data-obrazki="')[1:]
    ]
    assert set(mapy[0]) == set(TypZnaczkaAltmetric.values)
    assert set(mapy[1]) == set(WygladPlumX.values)
