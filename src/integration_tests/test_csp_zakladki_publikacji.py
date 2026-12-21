"""Formularz edycji publikacji z zakładkami (``grp_tabs``) pod WYMUSZANĄ
ostrą polityką CSP w prawdziwym Chromium.

Sprawdza to, czego nie widać w HTML-u z serwera: przełączanie zakładek
(``jquery.grp_tabs.js`` z forka grappelli), przyciski czytające pola z innej
zakładki (``admin-pokaz-pole.js``) i powrót na tę samą zakładkę po
„Zapisz i kontynuuj edycję”.
"""

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Zrodlo
from integration_tests.test_csp_admin import _otworz_admin
from integration_tests.test_csp_ostra_w_przegladarce import (
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)

PUNKTACJA = "[data-grp-tab='punktacja-i-ewaluacja']"
OPIS = "[data-grp-tab='opis']"


@pytest.fixture
def formularz_ciaglego(
    channels_live_server, uczelnia, wydawnictwo_ciagle, autor_jan_kowalski, jednostka
):
    wydawnictwo_ciagle.zrodlo = baker.make(Zrodlo, nazwa="Czasopismo zakładek")
    wydawnictwo_ciagle.save()
    wydawnictwo_ciagle.dodaj_autora(autor_jan_kowalski, jednostka)
    return channels_live_server.url + reverse(
        "admin:bpp_wydawnictwo_ciagle_change", args=[wydawnictwo_ciagle.pk]
    )


def test_zakladki_formularza_pod_ostra_polityka(admin_page: Page, formularz_ciaglego):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(admin_page, formularz_ciaglego)

    expect(admin_page.locator(".grp-tabs.grp-tabs-enabled")).to_have_count(1)
    expect(admin_page.locator(OPIS)).to_have_attribute("aria-selected", "true")
    # Każda sekcja formularza jest w którejś zakładce — także „Repozytorium
    # DSpace” dokładane przy edycji przez DSpaceLinkAdminMixin.
    assert (
        admin_page.evaluate(
            "[...document.querySelectorAll('form fieldset.grp-module, "
            "form .inline-group')].filter(e => !e.closest('.grp-tab-panel')).length"
        )
        == 0
    )
    expect(
        admin_page.locator(
            "[data-grp-tab-panel='repozytorium'] input[name^='dspace_link_']"
        )
    ).to_have_count(1)

    admin_page.locator("[data-grp-tab='autorzy']").click()
    expect(admin_page.locator("#id_autorzy_set-0-autor + .select2")).to_be_visible()
    expect(admin_page.locator("#id_tytul_oryginalny")).to_be_hidden()

    # „Uzupełnij punktację” bez źródła: po komunikacie widać pole „Źródło”
    # z zakładki „Opis”.
    admin_page.evaluate("django.jQuery('#id_zrodlo').val(null).trigger('change')")
    admin_page.locator(PUNKTACJA).click()
    komunikaty = []
    admin_page.on("dialog", lambda d: (komunikaty.append(d.message), d.accept()))
    admin_page.locator("#id_wypelnij_pola_punktacji_button").click()
    expect(admin_page.locator(OPIS)).to_have_attribute("aria-selected", "true")
    expect(admin_page.locator("#id_zrodlo + .select2")).to_be_visible()
    assert komunikaty == ["Najpierw wybierz jakieś źródło."]

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_zapisz_i_kontynuuj_zostaje_na_zakladce(admin_page: Page, formularz_ciaglego):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(admin_page, formularz_ciaglego)

    admin_page.locator(PUNKTACJA).click()
    admin_page.locator("input[name=_continue]").click()
    admin_page.wait_for_load_state("load")

    # Zapis się udał (bez błędów walidacji), a strona wróciła na zakładkę.
    expect(admin_page.locator(".errornote")).to_have_count(0)
    expect(admin_page).to_have_url(formularz_ciaglego + "#tab-punktacja-i-ewaluacja")
    expect(admin_page.locator(PUNKTACJA)).to_have_attribute("aria-selected", "true")
    expect(admin_page.locator("#id_punkty_kbn")).to_be_visible()

    _sprawdz_brak_naruszen(admin_page, bledy)
