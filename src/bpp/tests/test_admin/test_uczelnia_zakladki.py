"""Formularz Uczelni w adminie podzielony na zakładki (``grp_tabs``,
django-grappelli)."""

import re

from django.contrib import admin
from django.urls import reverse

from bpp.admin.uczelnia import UczelniaAdmin
from bpp.models import Uczelnia


def test_kazda_sekcja_uczelni_jest_w_zakladce():
    """Sekcja, której nie wymienia żadna zakładka, wypadłaby nad pasek
    zakładek — pilnuje literówek w tytułach i nowych fieldsetów."""
    w_zakladkach = {
        pozycja for _, pozycje in UczelniaAdmin.grp_tabs for pozycja in pozycje
    }
    for nazwa, _ in UczelniaAdmin.fieldsets:
        assert nazwa in w_zakladkach, nazwa
    for inline in UczelniaAdmin.inlines:
        assert any(
            isinstance(p, type) and issubclass(inline, p) for p in w_zakladkach
        ), inline


def test_zakladki_wymieniaja_istniejace_sekcje():
    tytuly = {nazwa for nazwa, _ in UczelniaAdmin.fieldsets}
    for _, pozycje in UczelniaAdmin.grp_tabs:
        for pozycja in pozycje:
            if isinstance(pozycja, str):
                assert pozycja in tytuly, pozycja


def test_formularz_uczelni_ma_zakladki(admin_client, uczelnia):
    assert isinstance(admin.site._registry[Uczelnia], UczelniaAdmin)
    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk]))
    assert res.status_code == 200
    tresc = res.content.decode()
    zakladki = re.findall(r'data-grp-tab="([^"]+)"', tresc)
    assert zakladki == [
        "ogolne",
        "wyglad-strony",
        "strona-rekordu",
        "profil-autora",
        "wydruki",
        "redakcja",
        "ewaluacja",
        "pbn",
        "udostepnianie-danych",
        "integracje",
        "adnotacje",
    ]
    # Pole trafia do panelu swojej zakładki.
    assert (
        tresc.index('id="grp-tabpanel-pbn"')
        < tresc.index('name="pbn_api_root"')
        < tresc.index('id="grp-tabpanel-udostepnianie-danych"')
    )
