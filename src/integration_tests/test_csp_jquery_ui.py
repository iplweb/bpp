"""Widgety multiseek po aktualizacji jQuery UI pod ostrą polityką CSP."""

import re

from django.urls import reverse
from playwright.sync_api import Page, expect

from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)


def test_multiseek_kalendarz_foundation_po_zmianie_pola(
    channels_live_server, admin_page: Page, uczelnia
):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(admin_page, channels_live_server.url + reverse("multiseek:index"))
    admin_page.evaluate("Cookielaw.accept()")

    # Zmiana pola tworzy widget przez $.widget z jQuery UI. Jego kalendarz
    # ma nadal pochodzić z Foundation, ładowanego do tego samego bundle'a.
    admin_page.select_option("#frame-0 select#type", label="Data utworzenia")
    data = admin_page.locator("#frame-0 input[name=value]")
    data.click()
    kalendarz = admin_page.locator(".datepicker.dropdown-menu:visible")
    expect(kalendarz).to_be_visible()
    kalendarz.locator("td.day:not(.old):not(.new)").filter(
        has_text=re.compile("^15$")
    ).click()
    expect(data).to_have_value(re.compile(r"^\d{4}-\d{2}-15$"))

    _sprawdz_brak_naruszen(admin_page, bledy)
