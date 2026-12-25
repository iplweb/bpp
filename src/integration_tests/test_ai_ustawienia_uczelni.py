"""Zakładka „AI” uczelni w Chromium: szacunek liczby pytań idzie za modelem."""

import pytest
from playwright.sync_api import Page, expect


@pytest.mark.django_db(transaction=True)
def test_szacunek_pytan_zmienia_sie_z_modelem(
    channels_live_server, admin_page: Page, uczelnia
):
    admin_page.goto(
        f"{channels_live_server.url}/admin/bpp/uczelnia/{uczelnia.pk}/change/#tab-ai"
    )
    panel = admin_page.locator("#grp-tabpanel-ai")
    widoczne = panel.locator("[data-ai-szacunek]:visible")
    expect(widoczne).to_contain_text(["Mistral 5 Flash:"] * 2)

    model = panel.locator("select[data-ai-model]:visible")
    model.select_option("mistral-5-nano")
    expect(widoczne).to_contain_text(["Mistral 5 Nano:"] * 2)

    # „inny”: cen nie znamy, więc bez szacunku.
    model.select_option("inny")
    expect(widoczne).to_have_count(0)
