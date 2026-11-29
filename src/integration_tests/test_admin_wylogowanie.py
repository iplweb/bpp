"""„Wyloguj” w menu modułu redagowania wylogowuje (POST) i to potwierdza."""

import pytest
from playwright.sync_api import Page, expect

from bpp.wylogowanie import KOMUNIKAT
from django_bpp.playwright_util import wait_for_page_load


@pytest.mark.uruchom_tylko_bez_microsoft_auth
def test_wyloguj_z_menu_redagowania(channels_live_server, admin_page: Page):
    page = admin_page
    page.goto(channels_live_server.url + "/admin/")
    wait_for_page_load(page)
    page.evaluate("if (typeof Cookielaw !== 'undefined') { Cookielaw.accept(); }")

    link = page.locator('a[href="#wyloguj"]')
    pozycja = page.locator("#navigation-menu > li", has=link)
    pozycja.hover()
    pozycja.locator(link).click()

    page.wait_for_url(channels_live_server.url + "/")
    expect(page.get_by_text(KOMUNIKAT)).to_be_visible()

    # Sesja naprawdę zakończona.
    page.goto(channels_live_server.url + "/admin/")
    expect(page.locator("#navigation-menu")).to_have_count(0)
