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
        "en",
        "wyglad",
        "rekord",
        "profil",
        "druk",
        "redakcja",
        "ewaluacja",
        "pbn",
        "pol-on",
        "ai",
        "dspace",
        "udostepnianie-danych",
        "integracje",
        "adnotacje",
    ]
    assert (
        tresc.index('id="grp-tabpanel-ai"')
        < tresc.index('name="mcp_wlaczone"')
        < tresc.index('id="grp-tabpanel-dspace"')
    )
    # Pole trafia do panelu swojej zakładki.
    assert (
        tresc.index('id="grp-tabpanel-pbn"')
        < tresc.index('name="pbn_api_root"')
        < tresc.index('id="grp-tabpanel-udostepnianie-danych"')
    )


def test_grupy_w_zakladkach_uczelni_sa_rozwiniete(admin_client, uczelnia):
    """Zakładki porządkują formularz — żadna grupa (fieldset ani inline,
    także „Adnotacje” i tabele liczb N) nie jest zwinięta, poza
    rzadko używaną sekcją „Inny model” wyszukiwania AI."""
    from model_bakery import baker

    from ewaluacja_liczba_n.models import LiczbaNDlaUczelni

    baker.make(LiczbaNDlaUczelni, uczelnia=uczelnia, liczba_n=12)
    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk]))
    tresc = res.content.decode()
    assert "Adnotacje" in tresc
    assert "Liczby N dla uczelni" in tresc
    # Sekcje (fieldset) i grupy inline'ów — bez nagłówka użytkownika
    # i wzorca pustego wiersza inline'u, które grappelli zwija zawsze.
    grupy = re.findall(
        r'<(?:fieldset|div)[^>]*class="([^"]*\bgrp-(?:module|group)\b[^"]*)"',
        tresc,
    )
    zwiniete = [
        k for k in grupy if "grp-closed" in k.split() and "grp-empty-form" not in k
    ]
    assert grupy
    # Jedyny wyjątek: „Inny model” w zakładce „AI”.
    assert len(zwiniete) == tresc.count(">Inny model<")


def test_zapis_uczelni_laczy_z_pbn_tylko_po_zmianie_konfiguracji(
    admin_client, uczelnia, mocker
):
    """Próbne zapytanie do PBN (sieć) idzie tylko wtedy, gdy zmieniła się
    konfiguracja połączenia, nie przy każdym zapisie formularza."""
    from bpp.admin.uczelnia import UczelniaAdmin as Admin

    Uczelnia.objects.filter(pk=uczelnia.pk).update(
        pbn_integracja=True, pbn_app_name="aplikacja"
    )
    uczelnia.refresh_from_db()
    klient = mocker.patch.object(Uczelnia, "pbn_client")
    admin_obj = Admin(Uczelnia, admin.site)
    request = mocker.Mock(user=mocker.Mock(is_superuser=True))
    mocker.patch("bpp.admin.uczelnia.messages")

    uczelnia.nazwa = uczelnia.nazwa + " (zmiana)"
    admin_obj.save_model(request, uczelnia, form=mocker.Mock(), change=True)
    klient.assert_not_called()

    uczelnia.pbn_app_name = "inna aplikacja"
    admin_obj.save_model(request, uczelnia, form=mocker.Mock(), change=True)
    klient.assert_called_once()
