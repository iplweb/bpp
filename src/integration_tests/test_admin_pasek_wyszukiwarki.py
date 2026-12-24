"""Pasek nawigacji admina: wyszukiwarka obok ikon menu i odstęp treści.

Dawniej poniżej 1200 px wyszukiwarka zawsze dostawała osobny wiersz, choć
obok ikon menu zostawało sporo wolnego miejsca, a odstęp treści od nagłówka
był wpisany na sztywno pod progi szerokości — przy ok. 400 px tytuł strony
wchodził pod okruszki. Teraz wyszukiwarka zajmuje miejsce za ostatnią ikoną
aż do prawej krawędzi (``admin-menu.css``), a odstęp liczy
``admin-wysokosc-naglowka.js`` z faktycznej wysokości nagłówka.
"""

import pytest
from playwright.sync_api import Page

from django_bpp.playwright_util import wait_for_page_load


def _pomiary(page: Page, url: str):
    page.goto(url + "/admin/bpp/wydawnictwo_ciagle/")
    wait_for_page_load(page)
    page.locator("#search-container .select2-container").wait_for(state="visible")
    page.wait_for_timeout(200)  # ResizeObserver ustawia odstęp po układzie
    return page.evaluate(
        """() => {
            const r = s => document.querySelector(s).getBoundingClientRect();
            const ikony = [...document.querySelectorAll('#navigation-menu > li')]
                .map(e => e.getBoundingClientRect());
            const ostatnia = ikony[ikony.length - 1];
            return {
                szerokosc: document.documentElement.clientWidth,
                wyszukiwarka: r('#search-container'),
                ostatnia_ikona: {top: ostatnia.top, right: ostatnia.right},
                okruszki_dol: r('#grp-context-navigation').bottom,
                tytul_gora: r('#grp-content-title').top,
            };
        }"""
    )


@pytest.mark.browser_context_args(viewport={"width": 800, "height": 700})
def test_wyszukiwarka_obok_ikon_do_prawej_krawedzi(
    channels_live_server, admin_page: Page
):
    m = _pomiary(admin_page, channels_live_server.url)

    w = m["wyszukiwarka"]
    # Ten sam wiersz co ikony, zaraz za ostatnią z nich, do prawej krawędzi.
    assert w["top"] < m["ostatnia_ikona"]["top"] + 34
    assert w["left"] >= m["ostatnia_ikona"]["right"] - 1
    assert abs(w["right"] - m["szerokosc"]) <= 1
    assert w["width"] >= 200


@pytest.mark.parametrize("szerokosc", [402, 800, 1100, 1400])
def test_tytul_strony_ponizej_naglowka(
    channels_live_server, admin_page: Page, szerokosc
):
    admin_page.set_viewport_size({"width": szerokosc, "height": 700})
    m = _pomiary(admin_page, channels_live_server.url)

    assert m["tytul_gora"] >= m["okruszki_dol"]
    assert abs(m["wyszukiwarka"]["right"] - m["szerokosc"]) <= 1
