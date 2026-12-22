"""Menu modułu redagowania na telefonie.

- ikony menu w jednym rzędzie przewijanym palcem w bok (bez drugiego rzędu),
- podmenu otwiera się pod paskiem na całą szerokość ekranu, w jednej kolumnie
  (także menu dwukolumnowe: „Dane systemowe”, „Wprowadzanie danych”, „Mój
  profil”) — wcześniej otwierało się przy swojej ikonie i wychodziło poza
  ekran,
- przesunięcie palcem po pasku przewija go i nie otwiera podmenu; samo
  stuknięcie dalej otwiera (``admin-menu-dotyk.js``).

CSS: ``src/bpp/static/bpp/css/admin-menu.css`` (sekcja „Telefon”).
"""

import pytest
from playwright.sync_api import Page, expect

from django_bpp.playwright_util import wait_for_page_load

TELEFON = dict(
    viewport={"width": 390, "height": 800},
    device_scale_factor=2,
    is_mobile=True,
    has_touch=True,
)

WPROWADZANIE = "#navigation-menu > li.menu-icon-edit"


def _otworz(page: Page, url: str):
    page.goto(url + "/admin/")
    wait_for_page_load(page)
    page.evaluate("if (typeof Cookielaw !== 'undefined') { Cookielaw.accept(); }")
    wait_for_page_load(page)


@pytest.mark.browser_context_args(**TELEFON)
def test_pasek_ikon_w_jednym_rzedzie_przewijanym(
    channels_live_server, admin_page: Page
):
    _otworz(admin_page, channels_live_server.url)

    gory = admin_page.evaluate(
        "[...document.querySelectorAll('#navigation-menu > li')]"
        ".map(li => Math.round(li.getBoundingClientRect().top))"
    )
    assert len(set(gory)) == 1, gory
    pasek = admin_page.locator("#menu-container")
    assert pasek.evaluate("e => e.scrollWidth > e.clientWidth")


@pytest.mark.browser_context_args(**TELEFON)
def test_podmenu_na_cala_szerokosc_w_jednej_kolumnie(
    channels_live_server, admin_page: Page
):
    _otworz(admin_page, channels_live_server.url)
    pozycja = admin_page.locator(WPROWADZANIE)
    pozycja.locator("> a").scroll_into_view_if_needed()
    pozycja.locator("> a").tap()

    podmenu = pozycja.locator("> ul")
    expect(podmenu).to_be_visible()
    r = podmenu.bounding_box()
    assert r["x"] == 0
    assert abs(r["width"] - 390) < 2

    # Jedna kolumna: wszystkie pozycje od tej samej lewej krawędzi.
    lewe = podmenu.evaluate(
        "u => [...u.querySelectorAll(':scope > li')]"
        ".map(li => Math.round(li.getBoundingClientRect().left))"
    )
    assert len(set(lewe)) == 1, lewe


@pytest.mark.browser_context_args(**TELEFON)
def test_przesuniecie_palcem_nie_otwiera_podmenu(
    channels_live_server, admin_page: Page
):
    _otworz(admin_page, channels_live_server.url)
    pozycja = admin_page.locator(WPROWADZANIE)
    box = pozycja.locator("> a").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    cdp = admin_page.context.new_cdp_session(admin_page)
    punkt = [{"x": x, "y": y}]
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": punkt})
    for krok in range(1, 6):
        cdp.send(
            "Input.dispatchTouchEvent",
            {"type": "touchMove", "touchPoints": [{"x": x - krok * 20, "y": y}]},
        )
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    admin_page.wait_for_timeout(300)

    expect(pozycja).not_to_have_class("over")
    expect(pozycja.locator("> ul")).to_be_hidden()
