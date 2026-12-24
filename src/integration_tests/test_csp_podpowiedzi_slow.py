"""Podpowiedzi angielskich słów kluczowych pod ostrą polityką CSP."""

import pytest
from django.urls import reverse
from playwright.sync_api import Page, expect

from django_bpp.playwright_util import przejdz_do_zakladki
from integration_tests.test_csp_admin import _otworz_admin
from integration_tests.test_csp_ostra_w_przegladarce import (
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)


@pytest.mark.django_db(transaction=True)
def test_podpowiedz_podmienia_tylko_biezace_slowo(
    channels_live_server, admin_page: Page, uczelnia, wydawnictwo_ciagle, denorms
):
    wydawnictwo_ciagle.slowa_kluczowe_eng = ["lung cancer", "2,4-D"]
    wydawnictwo_ciagle.save()
    denorms.flush()

    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(
        admin_page,
        channels_live_server.url + reverse("admin:bpp_wydawnictwo_ciagle_add"),
    )
    pole = admin_page.locator("#id_slowa_kluczowe_eng")
    przejdz_do_zakladki(
        admin_page,
        pole.evaluate("e => e.closest('[data-grp-tab-panel]').dataset.grpTabPanel"),
    )
    podpowiedz = admin_page.locator(".ui-autocomplete:visible .ui-menu-item")

    pole.press_sequentially("heart, canc")
    expect(podpowiedz).to_have_text(["lung cancer"])
    podpowiedz.first.click()
    expect(pole).to_have_value("heart, lung cancer, ")

    # Słowo z przecinkiem przełącza listę na średniki; wybór klawiaturą.
    pole.press_sequentially("4-D")
    expect(podpowiedz).to_have_text(["2,4-D"])
    pole.press("ArrowDown")
    expect(pole).to_have_value("heart, lung cancer, 4-D")
    pole.press("Enter")
    expect(pole).to_have_value("heart; lung cancer; 2,4-D; ")

    _sprawdz_brak_naruszen(admin_page, bledy)
