"""Telefon: pasek menu chowa się przy przewijaniu w dół i wraca w górę.

Pionowo i poziomo tak samo (pasek-gorny.js, mixin ``bpp-ekran-telefonu``).
Okruszki w poziomie odjeżdżają z treścią. Na komputerze i tablecie oba
paski zostają przyklejone.
"""

import pytest
from model_bakery import baker
from playwright.sync_api import Page

from bpp.models import RodzajJednostki
from bpp.tests.util import any_jednostka
from django_bpp.playwright_util import wait_for_page_load

DOTYK = dict(device_scale_factor=2, is_mobile=True, has_touch=True)
PION = dict(viewport={"width": 390, "height": 740}, **DOTYK)
POZIOM = dict(viewport={"width": 844, "height": 340}, **DOTYK)
TABLET = dict(viewport={"width": 1180, "height": 820}, **DOTYK)

telefon = pytest.mark.parametrize(
    "orientacja",
    [
        pytest.param("pion", marks=pytest.mark.browser_context_args(**PION)),
        pytest.param("poziom", marks=pytest.mark.browser_context_args(**POZIOM)),
    ],
)

# Dolna krawędź paska względem okna: > 0 — widoczny, <= 0 — schowany.
DOL_PASKA = "document.querySelector('nav.sticky-header').getBoundingClientRect().bottom"
GORA_PASKA = "document.querySelector('nav.sticky-header').getBoundingClientRect().top"


def _otworz(page: Page, url: str, sciezka: str = "/bpp/autorzy/") -> None:
    page.goto(url + sciezka)
    wait_for_page_load(page)
    page.evaluate("if (typeof Cookielaw !== 'undefined') { Cookielaw.accept(); }")
    wait_for_page_load(page)
    page.wait_for_function(
        "() => !document.documentElement.classList.contains('bpp-js-init')"
    )
    # Długa strona niezależnie od danych w bazie.
    page.evaluate(
        "() => { const d = document.createElement('div'); d.id = 'dlugi';"
        " d.style.height = '4000px';"
        " document.getElementById('main-content').append(d); }"
    )


def _przewin(page: Page, y: int) -> None:
    page.evaluate("y => window.scrollTo({top: y, behavior: 'instant'})", y)
    page.wait_for_function("y => Math.abs(window.scrollY - y) < 2", arg=y)
    # Zdarzenie „scroll” idzie przed klatką — po dwóch klatkach jest obsłużone.
    page.evaluate(
        "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
    )


def _czekaj_schowany(page: Page) -> None:
    page.wait_for_function(f"() => {DOL_PASKA} <= 0")


def _czekaj_widoczny(page: Page) -> None:
    page.wait_for_function(f"() => Math.abs({GORA_PASKA}) < 1")


@telefon
def test_telefon_pasek_chowa_sie_i_wraca(
    channels_live_server, page: Page, uczelnia, orientacja
):
    _otworz(page, channels_live_server.url)
    _czekaj_widoczny(page)

    _przewin(page, 900)
    _czekaj_schowany(page)

    # Drżenie palca nie pokazuje paska, wyraźny ruch w górę — tak.
    _przewin(page, 896)
    assert page.evaluate(DOL_PASKA) <= 0
    _przewin(page, 860)
    _czekaj_widoczny(page)

    _przewin(page, 1200)
    _czekaj_schowany(page)
    _przewin(page, 0)
    _czekaj_widoczny(page)


@telefon
def test_telefon_otwarte_menu_nie_chowa_sie(
    channels_live_server, page: Page, uczelnia, orientacja
):
    _otworz(page, channels_live_server.url)
    if orientacja == "pion":
        page.locator(".title-bar .menu-icon").tap()
    else:
        page.locator("#example-menu .is-dropdown-submenu-parent > a").first.tap()
    page.wait_for_function(
        "() => document.querySelector("
        "'nav.sticky-header [aria-expanded=\"true\"], nav.sticky-header .is-active')"
    )

    _przewin(page, 900)
    page.wait_for_timeout(400)  # dłużej niż animacja chowania (0,25 s)
    assert abs(page.evaluate(GORA_PASKA)) < 1


@telefon
def test_telefon_po_zamknieciu_menu_pasek_znow_sie_chowa(
    channels_live_server, page: Page, uczelnia, orientacja
):
    """Po stuknięciu fokus zostaje na przycisku — nie może trzymać paska."""
    _otworz(page, channels_live_server.url)
    if orientacja == "pion":
        cel = page.locator(".title-bar .menu-icon")
    else:
        cel = page.locator("#example-menu .is-dropdown-submenu-parent > a").first
    cel.tap()
    page.wait_for_timeout(500)
    cel.tap()
    page.wait_for_timeout(500)

    _przewin(page, 900)
    _czekaj_schowany(page)


@pytest.mark.browser_context_args(**PION)
def test_telefon_fokus_klawiatury_pokazuje_pasek(
    channels_live_server, page: Page, uczelnia
):
    _otworz(page, channels_live_server.url)
    _przewin(page, 900)
    _czekaj_schowany(page)

    page.evaluate(
        "() => document.querySelector('.title-bar .menu-icon')"
        ".focus({preventScroll: true})"
    )
    _czekaj_widoczny(page)


@pytest.mark.browser_context_args(**POZIOM)
def test_telefon_poziomo_okruszki_odjezdzaja(
    channels_live_server, page: Page, uczelnia
):
    _otworz(page, channels_live_server.url)
    okruszki = page.locator("#breadcrumbs-wrapper")
    assert okruszki.is_visible()
    dol = (
        "document.getElementById('breadcrumbs-wrapper').getBoundingClientRect().bottom"
    )
    assert page.evaluate(dol) > 0

    _przewin(page, 900)
    _przewin(page, 800)
    _czekaj_widoczny(page)
    assert page.evaluate(dol) < 0
    # Zapas dla kotwic obejmuje tylko pasek menu, bez okruszków.
    assert page.evaluate(
        "() => { const s = getComputedStyle(document.documentElement);"
        " return s.getPropertyValue('--bpp-sticky-offset').trim()"
        " === s.getPropertyValue('--bpp-topbar-height').trim(); }"
    )


@pytest.mark.parametrize(
    "ekran",
    [
        pytest.param("tablet", marks=pytest.mark.browser_context_args(**TABLET)),
        pytest.param(
            "niskie okno, mysz",
            marks=pytest.mark.browser_context_args(
                viewport={"width": 1280, "height": 450}
            ),
        ),
    ],
)
def test_komputer_i_tablet_oba_paski_przyklejone(
    channels_live_server, page: Page, uczelnia, ekran
):
    _otworz(page, channels_live_server.url)
    _przewin(page, 900)
    page.wait_for_timeout(400)
    assert abs(page.evaluate(GORA_PASKA)) < 1
    odstep = page.evaluate(
        "document.getElementById('breadcrumbs-wrapper').getBoundingClientRect().top"
        f" - {DOL_PASKA}"
    )
    assert abs(odstep) < 2


@pytest.mark.django_db(transaction=True)
@telefon
def test_telefon_pasek_sekcji_jednostki(
    channels_live_server, page: Page, uczelnia, orientacja
):
    """Pasek sekcji wchodzi w miejsce paska menu i nie zasłania sekcji."""
    glowna = any_jednostka(
        nazwa="Wydział",
        skrot="W",
        parent=None,
        wydzial=None,
        uczelnia=uczelnia,
        widoczna=True,
        rodzaj=baker.make(RodzajJednostki, pokazuj_strukture_podjednostek=True),
    )
    kolo = baker.make(RodzajJednostki, pokazuj_jako_odrebna_sekcje=True)
    zwykla = baker.make(RodzajJednostki, pokazuj_jako_odrebna_sekcje=False)
    for i in range(24):
        any_jednostka(
            nazwa=f"Podjednostka {i}",
            skrot=f"P{i}",
            parent=glowna,
            wydzial=None,
            uczelnia=uczelnia,
            widoczna=True,
            aktualna=True,
            rodzaj=kolo if i % 2 else zwykla,
        )
    glowna.refresh_from_db()
    _otworz(page, channels_live_server.url, glowna.get_absolute_url())
    pasek = page.locator("[data-bpp-sticky-bar]")
    assert pasek.is_visible()

    _przewin(page, 900)
    _czekaj_schowany(page)
    page.wait_for_function(
        "() => Math.abs(document.querySelector('[data-bpp-sticky-bar]')"
        ".getBoundingClientRect().top - 8) < 2"
    )

    # Skok w górę pokazuje pasek menu — nagłówek sekcji ma być pod oboma.
    # click() z DOM: tap() Playwrighta sam przewija stronę przed stuknięciem.
    pasek.locator("a[href='#aktualne']").evaluate("a => a.click()")
    page.wait_for_function(
        "() => { const s = document.getElementById('aktualne')"
        ".getBoundingClientRect().top;"
        " const p = document.querySelector('[data-bpp-sticky-bar]')"
        ".getBoundingClientRect().bottom;"
        f" return Math.abs({GORA_PASKA}) < 1 && s >= p - 1 && s < p + 60; }}"
    )
