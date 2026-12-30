"""Zrzuty ekranu: scenariusz „rozmowa-z-baza”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_ADMIN, DEMO_USER_REDAKTOR
from narzedzia.oznaczenia import mark
from narzedzia.przegladarka import VIEWPORT, close_cookie_banner, new_session
from playwright.sync_api import Page

CZAT = "/ai-search/czat/"


def _otworz(page: Page, adres: str) -> None:
    page.goto(adres)
    page.wait_for_load_state("networkidle")
    close_cookie_banner(page)
    page.wait_for_timeout(500)


def _zrzut(page: Page, sciezka: Path) -> None:
    # Czat zajmuje dokładnie okno, więc bez full_page.
    page.screenshot(path=sciezka, animations="disabled")


def rozmowa_z_baza(page: Page, base: str, out: Path) -> None:
    """docs/redaktor/rozmowa-z-baza-ai.md: czat z bazą przez AI; najpierw
    bin/zrzuty/dane/rozmowa-z-baza.py."""
    red = new_session(page, base, DEMO_USER_REDAKTOR)

    _otworz(red, base + CZAT)
    red.click("button[name=akceptuje]")  # tylko przy pierwszej rozmowie
    red.wait_for_load_state("networkidle")
    mark(
        red,
        [
            {
                "sel": ".ai-czat__przyklady li:first-child button",
                "arrow": "below",
                "label": "kliknij przykład",
                "dx": 60,
                "dy": 130,  # pod kafelkami, w pustym miejscu
            }
        ],
    )
    _zrzut(red, out / "01-start.png")

    rozmowy = red.locator("[data-ai-historia] a")
    adresy = [rozmowy.nth(n).get_attribute("href") for n in range(rozmowy.count())]
    wyniki, osoby, wydzialy, najlepsze = adresy[:4]  # od najnowszej

    _otworz(red, base + osoby)
    _zrzut(red, out / "02-ktora-osoba.png")

    _otworz(red, base + wyniki)
    red.locator("[data-ai-tura]").last.locator("summary").click()
    red.locator("[data-ai-tura]").last.scroll_into_view_if_needed()
    red.locator("[data-ai-przewijane]").evaluate("e => { e.scrollTop = 1e6 }")
    red.wait_for_timeout(400)
    _zrzut(red, out / "03-wyniki.png")

    # Kilka wiadomości naraz: po lewej lista rozmów, po prawej cały dialog.
    red.set_viewport_size({"width": VIEWPORT["width"], "height": 1010})
    for adres, nazwa in (
        (wydzialy, "05-dialog-tabele.png"),
        (najlepsze, "06-dialog-dopytanie.png"),
    ):
        _otworz(red, base + adres)
        red.locator("[data-ai-przewijane]").evaluate("e => { e.scrollTop = 0 }")
        red.wait_for_timeout(300)
        _zrzut(red, out / nazwa)
    red.context.close()

    adm = new_session(page, base, DEMO_USER_ADMIN)
    _otworz(adm, base + "/admin/ai_search/rozmowa/")
    adm.locator("#result_list tbody tr").first.locator("a").first.click()
    adm.wait_for_load_state("networkidle")
    adm.wait_for_timeout(500)
    _zrzut(adm, out / "04-admin-rozmowa.png")
    adm.context.close()
