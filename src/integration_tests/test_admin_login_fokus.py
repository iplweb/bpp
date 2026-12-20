"""Strona logowania do panelu nie zgłasza błędów JavaScriptu i ustawia fokus
na polu z nazwą użytkownika (szablon grappelli robił to wywołaniem
``$(window).load(fn)``, usuniętym w jQuery 3)."""

from playwright.sync_api import Page, expect


def test_logowanie_do_panelu_fokus_bez_bledow_js(
    channels_live_server, page: Page, transactional_db
):
    bledy = []
    page.on("pageerror", lambda blad: bledy.append(str(blad)))

    page.goto(channels_live_server.url + "/admin/login/")

    expect(page.locator("#id_username")).to_be_visible(timeout=10000)
    expect(page.locator("#id_username")).to_be_focused(timeout=10000)
    # Strona jest domyślnie niewidoczna (anti-FOUC z base_site.html) — cały
    # formularz musi się w końcu pokazać.
    expect(page.locator("#id_password")).to_be_visible()
    assert bledy == []
