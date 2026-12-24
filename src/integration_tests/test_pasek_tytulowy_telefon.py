"""Pasek tytułowy strony publicznej na telefonie (top_bar.html).

Ikona menu i napis „Menu” stoją po lewej, a pigułka trybu kolorów
i przycisk ułatwień dostępu — po prawej stronie paska. Napis „Menu”
otwiera i zamyka menu tak samo jak ikona. Na szerokim ekranie paska
tytułowego nie ma, a przyciski są po prawej stronie paska menu.
"""

import re

import pytest
from playwright.sync_api import Page, expect

from django_bpp.playwright_util import wait_for_page_load

TELEFON = dict(
    viewport={"width": 375, "height": 740},
    device_scale_factor=2,
    is_mobile=True,
    has_touch=True,
)

# Odstęp przycisków od prawej krawędzi paska — z zapasem na zaokrąglenia
# i padding paska Foundation (0.5rem).
MAKS_ODSTEP_OD_PRAWEJ = 24


def _otworz(page: Page, url: str) -> None:
    page.goto(url + "/")
    wait_for_page_load(page)
    page.evaluate("if (typeof Cookielaw !== 'undefined') { Cookielaw.accept(); }")
    wait_for_page_load(page)
    page.wait_for_function(
        "() => !document.documentElement.classList.contains('bpp-js-init')"
    )


def _prostokat(locator) -> dict:
    return locator.evaluate(
        "e => { const r = e.getBoundingClientRect();"
        " return {left: r.left, right: r.right, top: r.top, bottom: r.bottom}; }"
    )


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_menu_po_lewej_przyciski_po_prawej(
    channels_live_server, page: Page, uczelnia
):
    _otworz(page, channels_live_server.url)

    pasek = _prostokat(page.locator(".title-bar"))
    ikona = _prostokat(page.locator(".title-bar .menu-icon"))
    napis = _prostokat(page.locator(".title-bar .title-bar-title"))
    pigulka = page.locator(".title-bar .bpp-pigulka")
    dostepnosc = page.locator(".title-bar .bpp-dostepnosc__przycisk")
    expect(pigulka).to_be_visible()
    expect(dostepnosc).to_be_visible()
    p = _prostokat(pigulka)
    d = _prostokat(dostepnosc)

    srodek = (pasek["left"] + pasek["right"]) / 2
    # Menu po lewej połowie paska...
    assert ikona["right"] < srodek
    assert napis["right"] < srodek
    # ...przyciski w prawej, dociśnięte do prawej krawędzi.
    assert p["left"] > srodek, (p, pasek)
    assert d["left"] > p["right"]
    assert pasek["right"] - d["right"] <= MAKS_ODSTEP_OD_PRAWEJ, (d, pasek)
    # Wszystko w jednym wierszu paska.
    for r in (ikona, napis, p, d):
        assert pasek["top"] <= r["top"] and r["bottom"] <= pasek["bottom"] + 4


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_napis_menu_otwiera_i_zamyka_menu(
    channels_live_server, page: Page, uczelnia
):
    _otworz(page, channels_live_server.url)

    menu = page.locator("#example-menu")
    ikona = page.locator(".title-bar .menu-icon")
    expect(menu).to_be_hidden()

    page.locator(".title-bar .title-bar-title").tap()
    expect(menu).to_be_visible()
    expect(ikona).to_have_attribute("aria-expanded", "true")

    page.locator(".title-bar .title-bar-title").tap()
    expect(menu).to_be_hidden()
    expect(ikona).to_have_attribute("aria-expanded", "false")


def test_szeroki_ekran_przyciski_na_pasku_menu_po_prawej(
    channels_live_server, page: Page, uczelnia
):
    page.set_viewport_size({"width": 1366, "height": 800})
    _otworz(page, channels_live_server.url)

    expect(page.locator(".title-bar")).to_be_hidden()
    pasek = _prostokat(page.locator("#example-menu"))
    miejsce = page.locator("#example-menu > .bpp-pigulka-miejsce")
    expect(miejsce).to_be_visible()
    m = _prostokat(miejsce)
    assert m["left"] > (pasek["left"] + pasek["right"]) / 2
    assert pasek["right"] - m["right"] <= MAKS_ODSTEP_OD_PRAWEJ, (m, pasek)


def test_waskie_okno_mysz_rozwija_zwykle_podmenu(
    channels_live_server, page: Page, uczelnia
):
    """Wąskie okno bez ekranu dotykowego: Foundation nie obsługuje wtedy
    kliknięcia pozycji z podmenu, a najechanie w akordeonie jest
    zablokowane — kliknięcie „przeglądaj” nic nie rozwijało."""
    page.set_viewport_size({"width": 375, "height": 740})
    _otworz(page, channels_live_server.url)
    assert not page.evaluate("'ontouchstart' in window")

    page.locator(".title-bar .menu-icon").click()
    expect(page.locator("#example-menu")).to_be_visible()

    for nazwa in ("przeglądaj", "zaloguj"):
        link = page.locator(
            "#example-menu .dropdown.menu > li > a", has_text=nazwa
        ).first
        li = link.locator("xpath=..")
        podmenu = li.locator("xpath=./ul").first
        link.click()
        expect(li).to_have_class(re.compile(r"\bis-active\b"))
        expect(podmenu).to_be_visible()
        link.click()
        expect(li).not_to_have_class(re.compile(r"\bis-active\b"))
        expect(podmenu).to_be_hidden()

    przegladaj = page.locator(
        "#example-menu .dropdown.menu > li > a", has_text="przeglądaj"
    ).first
    przegladaj.click()
    cel = przegladaj.locator("xpath=..").locator("ul a", has_text="autorzy").first
    href = cel.get_attribute("href")
    cel.click()
    page.wait_for_url(f"**{href}")
