"""Formularz rekordu w adminie na telefonie — pod WYMUSZANĄ ostrą polityką CSP
w prawdziwym Chromium.

- dolny pasek przycisków to „Zapisz” + „Więcej”, reszta w szufladzie
  (``admin-szuflada-zapisu.js``); na szerokim ekranie pasek bez zmian,
- przyciski nad formularzem („Wzbogać”, „Autorzy”, „Historia”…) mają
  naturalną szerokość, a rozwijane menu otwiera się zaraz pod swoim
  przyciskiem na całą szerokość paska (``admin/wydawnictwo/menu_narzedzi.html``),
- przycisk klawiatury znaków 🌐 stoi z prawej strony pola, nie pod nim
  (``charmap-keypad.js``).
"""

import re

import pytest
from django.urls import reverse
from playwright.sync_api import Page, expect

from integration_tests.test_csp_admin import _otworz_admin
from integration_tests.test_csp_ostra_w_przegladarce import (
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)

TELEFON = {"width": 390, "height": 800}
PRZELACZNIK = ".bpp-szuflada-przelacznik input"


@pytest.fixture
def formularz_ciaglego(channels_live_server, uczelnia, wydawnictwo_ciagle):
    # DOI — żeby było menu „Wzbogać” (z CrossRef).
    wydawnictwo_ciagle.doi = "10.1234/waski-ekran"
    wydawnictwo_ciagle.save()
    return channels_live_server.url + reverse(
        "admin:bpp_wydawnictwo_ciagle_change", args=[wydawnictwo_ciagle.pk]
    )


def _prostokat(page: Page, selektor: str):
    return page.locator(selektor).first.evaluate(
        "e => { const r = e.getBoundingClientRect();"
        " return {left: r.left, right: r.right, top: r.top, width: r.width}; }"
    )


def test_szuflada_dolnego_paska_na_telefonie(admin_page: Page, formularz_ciaglego):
    admin_page.set_viewport_size(TELEFON)
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(admin_page, formularz_ciaglego)

    zapisz = admin_page.locator(".grp-submit-row input[name='_save']")
    kontynuuj = admin_page.locator(".grp-submit-row input[name='_continue']")
    przelacznik = admin_page.locator(PRZELACZNIK)

    expect(zapisz).to_be_visible()
    expect(przelacznik).to_be_visible()
    expect(przelacznik).to_have_attribute("aria-expanded", "false")
    expect(kontynuuj).to_be_hidden()

    przelacznik.click()
    expect(przelacznik).to_have_attribute("aria-expanded", "true")
    expect(kontynuuj).to_be_visible()
    # „Zapisz” i „Zwiń” na dole szuflady, pod kciukiem.
    assert (
        _prostokat(admin_page, PRZELACZNIK)["top"]
        > _prostokat(admin_page, ".grp-submit-row input[name='_continue']")["top"]
    )

    admin_page.keyboard.press("Escape")
    expect(kontynuuj).to_be_hidden()

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_szeroki_ekran_bez_szuflady(admin_page: Page, formularz_ciaglego):
    admin_page.set_viewport_size({"width": 1280, "height": 800})
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(admin_page, formularz_ciaglego)

    expect(admin_page.locator(PRZELACZNIK)).to_be_hidden()
    expect(
        admin_page.locator(".grp-submit-row input[name='_continue']")
    ).to_be_visible()

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_przyciski_i_menu_nad_formularzem_na_telefonie(
    admin_page: Page, formularz_ciaglego
):
    admin_page.set_viewport_size(TELEFON)
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(admin_page, formularz_ciaglego)

    # Krótkie przyciski nie są rozciągane na całą szerokość paska.
    pasek = _prostokat(admin_page, ".grp-object-tools")
    historia = _prostokat(admin_page, ".grp-object-tools a[href*='/history/']")
    assert historia["width"] < pasek["width"] / 2

    # Menu „Wzbogać” na telefonie: cała szerokość paska, zaraz pod przyciskiem
    # (jak podmenu strony głównej) — w granicach okna.
    admin_page.locator(".bpp-menu-narzedzi summary").first.click()
    menu = admin_page.locator(".bpp-menu-narzedzi details[open] > ul")
    expect(menu).to_be_visible()
    przycisk = admin_page.locator(".bpp-menu-narzedzi summary").first.bounding_box()
    r = menu.bounding_box()
    pasek = _prostokat(admin_page, ".grp-object-tools")
    assert r["x"] >= 0
    assert r["x"] + r["width"] <= TELEFON["width"]
    assert abs(r["x"] - pasek["left"]) < 2
    assert abs(r["x"] + r["width"] - pasek["right"]) < 2
    assert przycisk["y"] + przycisk["height"] <= r["y"] <= przycisk["y"] + 40

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_klawiatura_znakow_z_prawej_strony_pola(admin_page: Page, formularz_ciaglego):
    admin_page.set_viewport_size(TELEFON)
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(admin_page, formularz_ciaglego)

    pole = _prostokat(admin_page, "#id_tytul_oryginalny")
    ikona = _prostokat(admin_page, "#id_tytul_oryginalny ~ .keypad-trigger")
    assert ikona["left"] >= pole["right"]
    assert abs(ikona["top"] - pole["top"]) < 10
    assert ikona["right"] <= TELEFON["width"]

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_menu_na_szerokim_ekranie_pod_przyciskiem(admin_page: Page, formularz_ciaglego):
    """Szeroki ekran: menu pod przyciskiem (wyśrodkowane, przesunięte od
    krawędzi okna), w granicach okna — nie na całą szerokość paska."""
    admin_page.set_viewport_size({"width": 1280, "height": 800})
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(admin_page, formularz_ciaglego)

    admin_page.locator(".bpp-menu-narzedzi summary").first.click()
    # Przesunięcie ustawia skrypt w zdarzeniu „toggle” (przychodzi po otwarciu).
    admin_page.wait_for_function(
        "() => document.querySelector("
        "'.bpp-menu-narzedzi details[open] > ul').style.marginLeft !== ''"
    )
    przycisk = _prostokat(admin_page, ".bpp-menu-narzedzi summary")
    r = _prostokat(admin_page, ".bpp-menu-narzedzi details[open] > ul")
    assert r["left"] >= 0
    assert r["right"] <= 1280
    assert r["left"] < przycisk["right"] and r["right"] > przycisk["left"]
    assert r["width"] < 1280 / 2

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_zakladki_w_jednym_rzedzie_przewijanym(admin_page: Page, formularz_ciaglego):
    """Telefon: zakładki w jednym rzędzie przewijanym w bok; wybrana zakładka
    (tu z adresu #tab-adnotacje, na końcu rzędu) jest na widoku."""
    admin_page.set_viewport_size(TELEFON)
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(admin_page, formularz_ciaglego + "#tab-adnotacje")

    nav = admin_page.locator(".grp-tabs-nav")
    gory = nav.evaluate(
        "n => [...n.querySelectorAll(':scope > li')]"
        ".map(li => Math.round(li.getBoundingClientRect().top))"
    )
    assert len(set(gory)) == 1, gory
    assert nav.evaluate("n => n.scrollWidth > n.clientWidth")

    wybrana = admin_page.locator("[data-grp-tab='adnotacje']")
    expect(wybrana).to_have_attribute("aria-selected", "true")
    admin_page.wait_for_function(
        "() => document.querySelector('.grp-tabs-nav').scrollLeft > 0"
    )
    r = wybrana.bounding_box()
    assert r["x"] >= 0
    assert r["x"] + r["width"] <= TELEFON["width"]
    expect(nav).to_have_class(re.compile("bpp-zakladki-dalej-lewo"))

    _sprawdz_brak_naruszen(admin_page, bledy)
