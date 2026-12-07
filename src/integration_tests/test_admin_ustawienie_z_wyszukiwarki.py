"""Ustawienie Uczelni wybrane w szybkim wyszukiwaniu: strona edycji uczelni
rozwija zwiniętą sekcję, przewija do pola i je podświetla
(``admin-ustawienie-z-wyszukiwarki.js``)."""

import re

from django.urls import reverse
from playwright.sync_api import Page, expect

from django_bpp.playwright_util import wait_for_page_load


def test_wybor_ustawienia_z_wyszukiwarki(
    channels_live_server, admin_page: Page, uczelnia
):
    param = f"ustawienie:uczelnia:{uczelnia.pk}:pokazuj_raport_autora_za_4_lata"

    admin_page.goto(
        channels_live_server.url
        + reverse("global-nav-redir", args=(param,))
        + "?source=admin"
    )
    wait_for_page_load(admin_page)

    assert admin_page.url.endswith("#ustawienie-pokazuj_raport_autora_za_4_lata")
    wiersz = admin_page.locator(".grp-row.pokazuj_raport_autora_za_4_lata")
    expect(wiersz).to_have_class(re.compile(r"\bbpp-ustawienie-podswietlone\b"))
    expect(wiersz).to_be_visible()
    expect(wiersz).to_be_in_viewport()
