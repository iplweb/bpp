"""Zrzuty ekranu: scenariusz „wyszukiwanie-precyzyjne-wyniki”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.kadry import shot
from narzedzia.multiseek import MS_AUTOR, ms_dodaj, ms_reset, ms_warunek
from narzedzia.oznaczenia import bottom_of, mark, page_box
from playwright.sync_api import Page


def wyszukiwanie_precyzyjne_wyniki(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/wyszukiwanie-precyzyjne-wyniki.md: the results page."""
    ms_reset(page, base)
    ms_warunek(page, 0, "Nazwisko i imię", "równe", MS_AUTOR, szukaj="Billewicz Ale")
    ms_dodaj(page)
    ms_warunek(page, 1, "Zakres lat", "w zakresie", ["2020", "2024"])
    page.click("#multiseek-szukaj")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(800)
    wiersz = ".multiseek-list-report li.multiseek-row:nth-child({})"

    # 1. the results page: title, print, export, remove control
    page.evaluate(
        "sel => { document.querySelector(sel).style.marginBottom = '110px' }",
        wiersz.format(2),
    )
    page.hover(wiersz.format(2))
    page.wait_for_timeout(400)
    mark(
        page,
        [
            {
                "sel": "#edit-activator",
                "arrow": "left",
                "label": "zmień tytuł",
                "dx": -60,
                "dy": -40,
            },
            {
                "sel": ".multiseek-pagination-wrapper a",
                "text": "Drukuj",
                "arrow": "below",
                "label": "drukuj",
                "dx": -260,
                "dy": -40,
            },
            {
                "sel": "button.dropdown[data-toggle='multiseek-export-menu']",
                "arrow": "below",
                "label": "pobierz plik",
                "dx": -40,
                "dy": -40,
            },
            {
                "sel": wiersz.format(2) + " .multiseek-remove-from-results a",
                "arrow": "below",
                "label": "usuń z wyników",
                "dx": -330,
                "dy": -20,
            },
        ],
    )
    top = page_box(page, ".multiseek-report-title")["y"] - 20
    shot(page, out / "01-wyniki.png", top, bottom_of(page, wiersz.format(2), 115) - top)
    page.evaluate(
        "sel => { document.querySelector(sel).style.marginBottom = '' }",
        wiersz.format(2),
    )

    # 2. editing the title: type, then click outside the field to save
    page.evaluate("document.getElementById('kb-overlay')?.remove()")
    page.mouse.move(5, 5)
    page.click("#edit-activator")
    page.wait_for_timeout(500)
    pole = page.locator(".multiseek-report-title textarea")
    pole.fill("Aleksandra Billewicz — publikacje 2020–2024")
    mark(
        page,
        [
            {
                "sel": ".multiseek-report-title textarea",
                "arrow": "below",
                "label": "wpisz tytuł, kliknij obok",
                "dx": -200,
                "dy": -70,
            }
        ],
    )
    top = page_box(page, ".multiseek-report-title")["y"] - 20
    shot(
        page,
        out / "02-edycja-tytulu.png",
        top,
        bottom_of(page, ".multiseek-report-title", 50) - top,
    )
    page.evaluate("document.getElementById('kb-overlay')?.remove()")
    page.mouse.click(1200, 700)
    page.wait_for_timeout(1000)

    # 3. hand-removed records: the panel above the list
    for n in (2, 3):
        page.hover(wiersz.format(n))
        page.click(wiersz.format(n) + " .multiseek-remove-from-results a", force=True)
        page.wait_for_timeout(600)
    page.reload()
    page.wait_for_load_state("networkidle")
    print("  tytuł po odświeżeniu:", page.inner_text(".bpp-multiseek-title"))
    page.click("#pokaz-jakie")
    page.wait_for_timeout(500)
    mark(
        page,
        [
            {
                "sel": "#panel-removed-by-hand .removed-actions",
                "arrow": "above",
                "label": "pokaż / przywróć / wydrukuj",
                "dx": -100,
                "dy": 70,
            },
            {
                "sel": "#rekordy-usuniete li:nth-child(2) a",
                "arrow": "below",
                "label": "przywróć ten jeden",
                "dx": 100,
                "dy": -75,
            },
        ],
    )
    panel = page_box(page, "#panel-removed-by-hand")
    shot(page, out / "03-usuniete-recznie.png", panel["y"] - 20, panel["height"] + 120)
    page.goto(f"{base}/multiseek/reenable-removed-ids/")
