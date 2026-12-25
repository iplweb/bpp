"""Formularze admina na wąskim ekranie (telefon) bez poziomego przewijania.

Grappelli ma układ desktopowy na sztywno (moduł formularza 960 px, pola
758 px, wiersz formularza jako tabela), a admin nie miał znacznika
``<meta name="viewport">`` — telefon renderował go jak ekran ~980 px.
Teraz poniżej 768 px etykieta stoi nad polem, pola mają szerokość ekranu,
zakładki się zawijają, a tabelki inline przewijają się w swoim module
(``src/bpp/static/bpp/scss/_admin-waskie-ekrany.scss``).

Kontekst ``is_mobile`` sprawia, że Chromium respektuje znacznik viewport
jak prawdziwy telefon — bez znacznika strona dostałaby szerokość 980 px.
"""

import pytest
from playwright.sync_api import Page

from django_bpp.playwright_util import wait_for_page_load

TELEFON = dict(
    viewport={"width": 375, "height": 800},
    is_mobile=True,
    has_touch=True,
)

PRZEPELNIENIE = """() => [
    document.documentElement.scrollWidth,
    document.documentElement.clientWidth,
]"""


def _otworz(page: Page, url: str):
    page.goto(url)
    wait_for_page_load(page)
    page.wait_for_load_state("networkidle")


def _bez_poziomego_przewijania(page: Page):
    scroll, klient = page.evaluate(PRZEPELNIENIE)
    assert klient == 375
    assert scroll <= klient, f"strona szersza od ekranu: {scroll} > {klient}"


@pytest.mark.browser_context_args(**TELEFON)
def test_formularz_uczelni_wszystkie_zakladki(
    channels_live_server, admin_page: Page, uczelnia
):
    _otworz(
        admin_page,
        channels_live_server.url + f"/admin/bpp/uczelnia/{uczelnia.pk}/change/",
    )
    zakladki = admin_page.locator(".grp-tabs-nav .grp-tab")
    assert zakladki.count() > 5

    for nr in range(zakladki.count()):
        zakladka = zakladki.nth(nr)
        zakladka.click()
        # Pasek dojeżdża płynnie do klikniętej zakładki — czekamy na koniec.
        admin_page.wait_for_function(
            """el => {
                const r = el.getBoundingClientRect();
                return r.left >= 0 && r.right <= 375;
            }""",
            arg=zakladka.element_handle(),
            timeout=5000,
        )
        _bez_poziomego_przewijania(admin_page)


@pytest.mark.browser_context_args(**TELEFON)
def test_formularz_wydawnictwa_ciaglego_dodawanie(
    channels_live_server, admin_page: Page
):
    _otworz(admin_page, channels_live_server.url + "/admin/bpp/wydawnictwo_ciagle/add/")
    _bez_poziomego_przewijania(admin_page)

    # Etykieta nad polem, pole na całą szerokość modułu — razem z przyciskiem
    # klawiatury znaków 🌐, który stoi z prawej strony pola (.bpp-charmap-pole).
    etykieta = admin_page.locator(".grp-row.tytul_oryginalny .c-1").bounding_box()
    pole = admin_page.locator("#id_tytul_oryginalny").bounding_box()
    wiersz = admin_page.locator(".bpp-charmap-pole:has(#id_tytul_oryginalny)")
    assert etykieta["y"] + etykieta["height"] <= pole["y"] + 1
    assert wiersz.bounding_box()["width"] > 375 * 0.75


@pytest.mark.browser_context_args(**TELEFON)
def test_formularz_wydawnictwa_ciaglego_edycja(
    channels_live_server, admin_page: Page, wydawnictwo_ciagle
):
    _otworz(
        admin_page,
        channels_live_server.url
        + f"/admin/bpp/wydawnictwo_ciagle/{wydawnictwo_ciagle.pk}/change/",
    )
    _bez_poziomego_przewijania(admin_page)


@pytest.mark.browser_context_args(viewport={"width": 1400, "height": 900})
def test_szeroki_ekran_etykieta_obok_pola(channels_live_server, admin_page: Page):
    _otworz(admin_page, channels_live_server.url + "/admin/bpp/wydawnictwo_ciagle/add/")

    etykieta = admin_page.locator(".grp-row.tytul_oryginalny .c-1").bounding_box()
    pole = admin_page.locator("#id_tytul_oryginalny").bounding_box()
    assert etykieta["x"] + etykieta["width"] <= pole["x"]
    assert abs(etykieta["y"] - pole["y"]) < 20
