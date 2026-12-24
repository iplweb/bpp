"""Strona główna nie ma poziomego paska przewijania przy żadnej szerokości okna.

Zamknięte podmenu paska (zwykłe, np. „konto”, i wielokolumnowe, np.
„ewaluacja”, „operacje”) są niewidoczne, ale zostają w układzie strony,
otwarte w prawo od swojej pozycji. Przy pozycji blisko prawego brzegu
wystawały za okno — po zwężeniu okna strona dostawała poziomy pasek
przewijania i pusty margines po prawej (``nav.sticky-header``
w ``src/bpp/static/scss/top_bar.scss``).

Który element wystaje, zależy od szerokości (zawijanie paska), więc
sprawdzamy gęsto cały zakres.
"""

from playwright.sync_api import Page

from django_bpp.playwright_util import wait_for_page_load

# Od szerokiego do wąskiego, jak przy zwężaniu okna przeglądarki.
SZEROKOSCI = range(1440, 319, -20)

# Elementy, których prawa krawędź wychodzi poza okno — do komunikatu błędu.
WYSTAJACE = """() => {
    const szer = document.documentElement.clientWidth;
    return [...document.querySelectorAll('body *')]
        .filter((el) => el.getBoundingClientRect().right > szer + 0.5)
        .slice(0, 5)
        .map((el) => el.tagName + '.' + String(el.className).slice(0, 60));
}"""


def _przepelnienie(page: Page, url: str) -> dict:
    page.set_viewport_size({"width": SZEROKOSCI[0], "height": 800})
    page.goto(url + "/")
    wait_for_page_load(page)
    page.wait_for_function(
        "() => !document.documentElement.classList.contains('bpp-js-init')"
    )
    wynik = {}
    for szerokosc in SZEROKOSCI:
        page.set_viewport_size({"width": szerokosc, "height": 800})
        scroll, klient = page.evaluate(
            "() => new Promise((ok) => requestAnimationFrame(() => ok(["
            "document.documentElement.scrollWidth,"
            " document.documentElement.clientWidth])))"
        )
        if scroll > klient:
            wynik[szerokosc] = (scroll, klient, page.evaluate(WYSTAJACE))
    return wynik


def test_strona_glowna_bez_poziomego_przewijania_zalogowany(
    channels_live_server, admin_page: Page, uczelnia
):
    assert _przepelnienie(admin_page, channels_live_server.url) == {}


def test_strona_glowna_bez_poziomego_przewijania_anonim(
    channels_live_server, page: Page, uczelnia
):
    assert _przepelnienie(page, channels_live_server.url) == {}
