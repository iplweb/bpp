"""Zamknięcie powiadomienia w przeglądarce oznacza je jako przeczytane —
komunikaty.js wysyła POST z tokenem CSRF (serwer nie przyjmuje GET-a)."""

from messages_extends.models import Message
from playwright.sync_api import Page

from django_bpp.playwright_util import wait_for_page_load


def test_zamkniecie_powiadomienia_oznacza_przeczytane(
    admin_page: Page, admin_user, channels_live_server
):
    wiadomosc = Message.objects.create(
        user=admin_user, message="Powiadomienie do zamknięcia", level=20
    )
    with admin_page.expect_response(
        lambda r: f"/messages/mark_read/{wiadomosc.pk}/" in r.url
    ) as odpowiedz:
        admin_page.goto(channels_live_server.url + "/")
        wait_for_page_load(admin_page)
        komunikat = admin_page.locator(".ajax-on-close").filter(
            has_text="Powiadomienie do zamknięcia"
        )
        komunikat.locator(".close-button").click()

    assert odpowiedz.value.request.method == "POST"
    assert odpowiedz.value.status == 200
    wiadomosc.refresh_from_db()
    assert wiadomosc.read
