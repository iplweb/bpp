"""Strona autora: przycisk dzielony „Edycja danych autora” (superużytkownik)
— w prawdziwym Chromium, pod WYMUSZANĄ ostrą polityką CSP.

Menu (bpp/js/przycisk-edycji-autora.js) ma działać myszą, dotykiem
i klawiaturą, a obie części przycisku mają wyglądać jak jeden przycisk.
"""

import pytest
from django.test import Client
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Autor
from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)


@pytest.fixture
def autor(transactional_db, uczelnia):
    return baker.make(Autor, nazwisko="Edycyjny", imiona="Jan")


def _menu(page: Page):
    kontener = page.locator("[data-edycja-autora]")
    return (
        kontener.locator(".edycja-autora__strzalka"),
        kontener.locator(".edycja-autora__menu"),
    )


def test_menu_myszka_i_klawiatura(channels_live_server, admin_page: Page, autor):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(admin_page, channels_live_server.url + autor.get_absolute_url())

    glowny = admin_page.locator(".edycja-autora__glowny")
    expect(glowny).to_have_text("Edycja danych autora")
    expect(glowny).to_have_attribute(
        "href", reverse("admin:bpp_autor_change", args=(autor.pk,))
    )
    strzalka, menu = _menu(admin_page)
    expect(menu).to_be_hidden()

    # Mysz: klik otwiera, klik obok zamyka.
    strzalka.click()
    expect(menu).to_be_visible()
    expect(strzalka).to_have_attribute("aria-expanded", "true")
    expect(menu.get_by_role("menuitem")).to_have_text(
        ["Edycja profilu autora (jako administrator)"]
    )
    admin_page.locator("h1").first.click()
    expect(menu).to_be_hidden()
    expect(strzalka).to_have_attribute("aria-expanded", "false")

    # Klawiatura: Enter otwiera z fokusem na pozycji menu, Esc zamyka
    # i wraca na strzałkę.
    strzalka.focus()
    admin_page.keyboard.press("Enter")
    expect(menu).to_be_visible()
    pozycja = menu.get_by_role("menuitem")
    expect(pozycja).to_be_focused()
    admin_page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    expect(strzalka).to_be_focused()

    # Strzałka w dół na przycisku też otwiera; Enter na pozycji otwiera
    # edycję profilu w adminie (w nowej karcie).
    admin_page.keyboard.press("ArrowDown")
    expect(pozycja).to_be_focused()
    with admin_page.expect_popup() as nowa_karta:
        admin_page.keyboard.press("Enter")
    nowa_karta.value.wait_for_url(
        "**" + reverse("admin:bpp_profilautora_change", args=(autor.pk,))
    )
    _sprawdz_brak_naruszen(admin_page, bledy)


# Najbardziej „wrogie” ustawienia konfiguratora wyglądu i motywów: pigułka
# wymuszana na każdym <button> (ta sama reguła co w _app-konfig.scss), gruba
# ramka i tło przycisków. Arkusz konstruowany w JS — ostra CSP go nie blokuje.
WROGI_MOTYW = """
button:not(.close-button):not(.bpp-support-button):not(.autor-page__slupek) {
  border-radius: 999px !important;
}
.jednostka-edit-button, .jednostka-edit-button:hover {
  border: 3px solid rgb(255, 0, 0); background: rgb(0, 0, 255);
}
"""


def _geometria(page: Page):
    return page.evaluate(
        """() => {
        const k = document.querySelector('[data-edycja-autora]');
        const g = k.querySelector('.edycja-autora__glowny');
        const s = k.querySelector('.edycja-autora__strzalka');
        const styl = (el) => getComputedStyle(el);
        const r = (el) => el.getBoundingClientRect();
        return {
            ramki: [g, s].map((el) => [
                styl(el).borderLeftWidth, styl(el).borderRightWidth,
                styl(el).borderTopWidth, styl(el).borderBottomWidth,
            ]),
            tla: [g, s].map((el) => styl(el).backgroundColor),
            rogiWewnatrz: [
                styl(g).borderTopRightRadius, styl(g).borderBottomRightRadius,
                styl(s).borderTopLeftRadius, styl(s).borderBottomLeftRadius,
            ],
            styk: r(s).left - r(g).right,
            wysokosci: [r(g).height, r(s).height],
            gory: [r(g).top, r(s).top],
            ramkaKontenera: styl(k).borderTopWidth,
        };
    }"""
    )


@pytest.mark.parametrize("wrogi_motyw", [False, True])
def test_czesci_tworza_jeden_przycisk(
    channels_live_server, admin_page: Page, autor, wrogi_motyw
):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(admin_page, channels_live_server.url + autor.get_absolute_url())
    if wrogi_motyw:
        admin_page.evaluate(
            """(css) => {
            const arkusz = new CSSStyleSheet();
            arkusz.replaceSync(css);
            document.adoptedStyleSheets = [...document.adoptedStyleSheets, arkusz];
        }""",
            WROGI_MOTYW,
        )
    for najechanie in (False, True):
        if najechanie:
            admin_page.locator(".edycja-autora__glowny").hover()
        g = _geometria(admin_page)
        # Żadnej ramki ani własnego tła na częściach — ma je tylko całość.
        assert g["ramki"] == [["0px"] * 4] * 2, g
        assert g["tla"] == ["rgba(0, 0, 0, 0)"] * 2, g
        assert g["rogiWewnatrz"] == ["0px"] * 4, g
        assert g["ramkaKontenera"] == "1px", g
        # Części stykają się bez szczeliny i mają tę samą wysokość.
        assert abs(g["styk"]) < 0.5, g
        assert g["wysokosci"][0] == g["wysokosci"][1], g
        assert g["gory"][0] == g["gory"][1], g
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_menu_dotykiem(channels_live_server, browser, admin_user, autor):
    klient = Client()
    klient.force_login(admin_user)
    kontekst = browser.new_context(
        has_touch=True, is_mobile=True, viewport={"width": 390, "height": 844}
    )
    kontekst.add_cookies(
        [
            {
                "name": "sessionid",
                "value": klient.cookies["sessionid"].value,
                "domain": "localhost",
                "path": "/",
            }
        ]
    )
    page = kontekst.new_page()
    try:
        bledy = _wymus_ostra_polityke(page)
        _otworz(page, channels_live_server.url + autor.get_absolute_url())
        # Telefon: trzy przyciski jeden pod drugim, na całą szerokość rzędu,
        # tej samej wysokości.
        rzad = page.locator(".autor-page__actions").bounding_box()
        przyciski = [
            page.locator(sel).bounding_box()
            for sel in (
                ".autor-page__actions .udostepnij__przycisk",
                ".autor-page__actions .jednostka-remap-button",
                ".autor-page__actions .edycja-autora",
            )
        ]
        for gorny, dolny in zip(przyciski, przyciski[1:], strict=False):
            assert dolny["y"] >= gorny["y"] + gorny["height"], przyciski
        for p in przyciski:
            assert abs(p["x"] - rzad["x"]) < 1, przyciski
            assert abs(p["width"] - rzad["width"]) < 1, przyciski
            assert abs(p["height"] - przyciski[0]["height"]) < 1, przyciski

        strzalka, menu = _menu(page)
        strzalka.tap()
        expect(menu).to_be_visible()
        # Menu mieści się na ekranie telefonu.
        ramka = menu.bounding_box()
        assert ramka["x"] >= 0
        assert ramka["x"] + ramka["width"] <= 390
        # … i ma szerokość przycisku (całego rzędu; wewnątrz ramki 1 px).
        assert abs(ramka["width"] - rzad["width"]) <= 2
        page.locator("h1").first.tap()
        expect(menu).to_be_hidden()
        _sprawdz_brak_naruszen(page, bledy)
    finally:
        kontekst.close()
