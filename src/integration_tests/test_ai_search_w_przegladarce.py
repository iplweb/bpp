"""Dostępność (axe) obu ekranów wyszukiwania przez AI: formularza i instrukcji.

Serwer testowy działa w osobnym procesie i nie widzi zmienionych ustawień,
więc stronę renderuje klient Django, a przeglądarka dostaje ją pod właściwym
adresem (style i skrypty idą normalnie z serwera). Modelu nic tu nie wywołuje.
"""

import pytest
from django.urls import reverse
from playwright.sync_api import Page, expect

from integration_tests import axe_helper


@pytest.mark.parametrize("wlaczone", [True, False])
def test_ekrany_ai_bez_naruszen_axe(
    channels_live_server, admin_page: Page, admin_client, uczelnia, settings, wlaczone
):
    settings.BPP_AI_SEARCH_ENABLED = wlaczone
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_API_KEY = "zmyslony" + "-klucz"
    url = reverse("ai_search:index")
    html = admin_client.get(url).content.decode()

    admin_page.route(
        "**" + url,
        lambda route: route.fulfill(body=html, content_type="text/html; charset=utf-8"),
    )
    admin_page.goto(channels_live_server.url + url)
    expect(admin_page.locator("[data-ai-search-form]")).to_have_count(int(wlaczone))

    wynik = axe_helper.skanuj(admin_page)
    assert not wynik["violations"], axe_helper.opisz_naruszenia(wynik)
