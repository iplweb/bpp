"""Tabelki (inline) w formularzach admina nie rozpychają strony na monitorze.

``admin-style.css`` daje każdemu polu select2 co najmniej 600 px. W tabelce
z kilkoma kolumnami robiło to stronę szerszą od ekranu: formularz projektu miał
2445 px.
"""

import pytest
from playwright.sync_api import Page

from django_bpp.playwright_util import wait_for_page_load


@pytest.mark.browser_context_args(viewport={"width": 1700, "height": 1000})
def test_formularz_projektu_miesci_sie_na_monitorze(
    channels_live_server, admin_page: Page
):
    admin_page.goto(channels_live_server.url + "/admin/bpp/projekt/add/")
    wait_for_page_load(admin_page)
    admin_page.get_by_text("Dodaj osobę w projekcie", exact=True).first.click()
    admin_page.get_by_text("Dodaj finansowanie", exact=True).first.click()

    for pole in ("projekt_autor_set-0-autor", "finansowanie_set-0-instytucja"):
        select2 = admin_page.locator(f"[name='{pole}'] + .select2")
        assert 250 <= select2.bounding_box()["width"] <= 350

    waluta = admin_page.locator("[name='finansowanie_set-0-waluta']")
    assert waluta.bounding_box()["width"] < 80

    scroll = admin_page.evaluate("document.documentElement.scrollWidth")
    assert scroll <= 1700, f"strona szersza od ekranu: {scroll} px"
