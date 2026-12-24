"""Tabelki (inline) w formularzach admina nie rozpychają strony na monitorze.

``admin-style.css`` daje każdemu polu select2 co najmniej 600 px. W tabelce
z kilkoma kolumnami robiło to stronę dużo szerszą od ekranu.
"""

import pytest
from playwright.sync_api import Page

from django_bpp.playwright_util import wait_for_page_load

MONITOR = dict(viewport={"width": 1700, "height": 1000})


@pytest.mark.browser_context_args(**MONITOR)
def test_select2_w_tabelce_autora_nie_ma_600_px(
    channels_live_server, admin_page: Page, autor_jan_kowalski
):
    admin_page.goto(
        channels_live_server.url + f"/admin/bpp/autor/{autor_jan_kowalski.pk}/change/"
    )
    wait_for_page_load(admin_page)

    jednostka = admin_page.locator(
        "[name='autor_jednostka_set-0-jednostka'] + .select2"
    )
    assert 250 <= jednostka.bounding_box()["width"] <= 350


@pytest.mark.browser_context_args(**MONITOR)
def test_formularz_projektu_pola_jedno_pod_drugim(
    channels_live_server, admin_page: Page
):
    admin_page.goto(channels_live_server.url + "/admin/bpp/projekt/add/")
    wait_for_page_load(admin_page)

    # Pusta osoba i puste finansowanie czekają od razu, bez klikania „Dodaj”.
    for gora, dol in (
        ("projekt_autor_set-0-rola", "projekt_autor_set-0-od"),
        ("finansowanie_set-0-kwota", "finansowanie_set-0-waluta"),
    ):
        pole_gorne = admin_page.locator(f"[name='{gora}']").bounding_box()
        pole_dolne = admin_page.locator(f"[name='{dol}']").bounding_box()
        assert pole_gorne["y"] + pole_gorne["height"] <= pole_dolne["y"]

    scroll = admin_page.evaluate("document.documentElement.scrollWidth")
    assert scroll <= 1700, f"strona szersza od ekranu: {scroll} px"
