"""Oznaczenie serwera testowego w panelu administracyjnym.

Tło serwera testowego rysuje sam CSS — bez obrazka, którego licencja nie
pozwalała go dystrybuować razem z BPP.
"""

import pytest
from django.test import override_settings
from django.urls import reverse


@pytest.mark.django_db
def test_admin_serwer_testowy_tlo_z_css(admin_client):
    with override_settings(DJANGO_BPP_ENABLE_TEST_CONFIGURATION=True):
        tresc = admin_client.get(reverse("admin:index")).content.decode()
    assert "repeating-linear-gradient" in tresc
    assert "test_server_background" not in tresc


@pytest.mark.django_db
def test_admin_bez_konfiguracji_testowej_bez_tla(admin_client):
    with override_settings(DJANGO_BPP_ENABLE_TEST_CONFIGURATION=False):
        tresc = admin_client.get(reverse("admin:index")).content.decode()
    assert "repeating-linear-gradient" not in tresc


@pytest.mark.django_db
def test_stopka_bez_przypisania_obrazka(client):
    with override_settings(DJANGO_BPP_ENABLE_TEST_CONFIGURATION=True):
        tresc = client.get("/").content.decode()
    assert "Freepik" not in tresc


@pytest.mark.django_db
@pytest.mark.parametrize(
    "adres", ["admin:index", "admin:bpp_autor_changelist", "admin:bpp_autor_add"]
)
def test_admin_serwer_testowy_w_tytule_karty(admin_client, adres):
    """admin/base.html rozszerza szablon grappelli, który ma w <title> sam
    blok — prefiks dokłada blok title z admin/base_site.html."""
    with override_settings(DJANGO_BPP_ENABLE_TEST_CONFIGURATION=True):
        tresc = admin_client.get(reverse(adres)).content.decode()
    tytul = tresc[tresc.index("<title>") : tresc.index("</title>")]
    assert "** SERWER TESTOWY **" in tytul

    with override_settings(DJANGO_BPP_ENABLE_TEST_CONFIGURATION=False):
        tresc = admin_client.get(reverse(adres)).content.decode()
    assert "SERWER TESTOWY" not in tresc[: tresc.index("</title>")]
