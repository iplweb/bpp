"""Zrzuty ekranu: scenariusz „pobieranie-listy”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import demo
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import mark, page_box
from playwright.sync_api import Page


def pobieranie_listy(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/pobieranie-listy-publikacji.md: export one's own publication list."""
    page.goto(base + demo("olenka", "url"))
    page.wait_for_load_state("networkidle")
    sekcja = ".autor-page__pas-cela"
    w = "Wyszukaj publikacje autora"

    # 1. author page search form: tick the years, then "Szukaj publikacji"
    top = shot(page, None, 0, 420)
    for rok in ("2024", "2025"):
        page.locator(f"label.autor-page__chip:has(input[value='{rok}'])").click()
    page.mouse.move(5, 5)  # no hover highlight on the last clicked chip
    page.wait_for_timeout(600)  # ... and let its colour transition end
    mark(
        page,
        [
            {
                "sel": "label.autor-page__chip:has(input[value='2025'])",
                "arrow": "below",
                "label": "1. zaznacz lata",
                "dx": 260,
                "dy": -70,
            },
            {
                # left of it: the empty end of "Tytuł wyników" (above it
                # are the author's units, as many as the demo data has)
                "sel": "button.autor-page__search-btn",
                "arrow": "left",
                "label": "2. Szukaj publikacji",
                "dx": -60,
                "dy": -40,
            },
        ],
    )
    box = page_box(page, sekcja, w)
    bottom = shot(page, None, box["y"] - 20, box["height"] + 40)
    stitch(
        page,
        [top, bottom],
        out / "01-strona-autora-szukaj.png",
        "przewiń do sekcji „Wyszukaj publikacje autora”",
    )

    # 2. results with the "Eksport" menu open
    page.click("button.autor-page__search-btn")
    page.wait_for_load_state("networkidle")
    page.click("#multiseek-szukaj")
    page.wait_for_load_state("networkidle")
    page.click("button.dropdown[data-toggle='multiseek-export-menu']")
    page.wait_for_selector("#multiseek-export-menu", state="visible")
    page.wait_for_timeout(500)
    mark(
        page,
        [
            {
                "sel": "button.dropdown[data-toggle='multiseek-export-menu']",
                "arrow": "left",
                "label": "3. Eksport",
                "dx": -20,
            },
            {
                "sel": "#multiseek-export-menu a",
                "text": "MS Word (portret)",
                "arrow": "right",
                "label": "4. Word",
                "dy": 10,
            },
            {
                "sel": "#multiseek-export-menu a",
                "text": "XLS: opis",
                "arrow": "right",
                "label": "albo Excel",
                "dy": -60,
            },
        ],
    )
    menu = page_box(page, "#multiseek-export-menu")
    shot(page, out / "02-wyniki-eksport.png", 0, menu["y"] + menu["height"] + 80)

    # 3. the ready-made export buttons on the author page
    page.goto(base + demo("olenka", "url"))
    page.wait_for_load_state("networkidle")
    mark(
        page,
        [
            {
                "sel": "a[href*='/eksport/xlsx']",
                "arrow": "below",
                "label": "wszystkie prace z punktacją (Excel)",
                "dx": -250,
                "dy": -60,
            },
        ],
    )
    box = page_box(page, sekcja, "Eksport publikacji")
    shot(page, out / "03-strona-autora-eksport.png", box["y"] - 20, box["height"] + 110)
