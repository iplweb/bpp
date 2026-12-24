"""Zrzuty ekranu: scenariusz „wyszukiwanie”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import demo
from narzedzia.formularze import open_top_menu
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import mark, page_box
from narzedzia.przegladarka import VIEWPORT
from playwright.sync_api import Page


def wyszukiwanie(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/przegladanie-i-wyszukiwanie.md: menus, quick search, author and record pages."""
    page.goto(f"{base}/")
    page.wait_for_load_state("networkidle")

    # 1. "szukaj" menu: two ways of searching
    li = open_top_menu(page, "fi-magnifying-glass")
    mark(
        page,
        [
            {
                "sel": f"{li} a[data-action=open-global-search]",
                "arrow": "right",
                "label": "szybko — tytuł, nazwisko, DOI",
                "dy": -30,
            },
            {
                "sel": f"{li} a[href$='/multiseek/']",
                "arrow": "right",
                "label": "precyzyjnie — wiele warunków",
                "dy": 20,
            },
        ],
    )
    shot(page, out / "01-menu-szukaj.png", 0, 300)

    # 2. quick search window (key "/")
    page.mouse.move(640, 700)
    page.goto(f"{base}/")
    page.wait_for_load_state("networkidle")
    page.keyboard.press("/")
    page.wait_for_selector("#globalSearchInput", state="visible")
    page.click("#globalSearchInput")
    # a word found in a unit name and in titles (bpp.demo_data.zrzuty)
    page.keyboard.type(demo("slowo_wyszukiwania"), delay=60)
    page.locator(".search-result-group-title", has_text="ednostk").first.wait_for()
    page.wait_for_timeout(800)
    mark(
        page,
        [
            {
                "sel": "#globalSearchInput",
                "arrow": "above",
                "label": "tytuł, nazwisko, jednostka, DOI…",
                "dx": -100,
                "dy": 60,
            }
        ],
    )
    page.screenshot(
        path=out / "02-szukaj-szybko.png",
        clip={"x": 0, "y": 0, "width": VIEWPORT["width"], "height": 670},
    )
    page.keyboard.press("Escape")

    # 3. "przeglądaj" menu
    page.goto(f"{base}/")
    page.wait_for_load_state("networkidle")
    li = open_top_menu(page, "fi-list")
    mark(
        page,
        [
            {
                "sel": f"{li} > ul",
                "arrow": "right",
                "label": "lista jednostek, autorów, czasopism…",
                "dy": -60,
            }
        ],
    )
    menu = page_box(page, f"{li} > ul")
    shot(page, out / "03-menu-przegladaj.png", 0, menu["y"] + menu["height"] + 30)

    # 4. author page at a glance: top, search form, export (stitched)
    page.mouse.move(640, 700)
    page.goto(base + demo("olenka", "url"))
    page.wait_for_load_state("networkidle")
    sekcja = ".autor-page__pas-cela"
    mark(
        page,
        [
            {
                # right of it stand the period and "sieć powiązań" buttons:
                # the label goes above, next to the author's name
                "sel": ".autor-page__show-all-btn",
                "text": "Pokaż wszystkie prace",
                "arrow": "above",
                "label": "wszystkie prace autora",
                "dx": 260,
                "dy": 10,
            },
            {"sel": sekcja, "text": "Podsumowanie dorobku"},
        ],
    )
    top = shot(page, None, 0, 700)
    mark(page, [{"sel": sekcja, "text": "Wyszukaj publikacje autora"}])
    box = page_box(page, sekcja, "Wyszukaj publikacje autora")
    middle = shot(page, None, box["y"] - 12, box["height"] + 24)
    mark(
        page,
        [
            {
                "sel": sekcja,
                "text": "Eksport publikacji",
                "arrow": "left",
                "label": "pobierz plik",
                "dx": 60,
                "dy": -100,
            }
        ],
    )
    box = page_box(page, sekcja, "Eksport publikacji")
    bottom = shot(page, None, box["y"] - 20, box["height"] + 40)
    stitch(
        page,
        [top, middle, bottom],
        out / "04-strona-autora.png",
        "dalej na tej samej stronie",
    )

    # 5. record (publication) page
    # pick the first listed publication that has a DOI (the "Otwórz" button)
    hrefs = page.eval_on_selector_all(
        "a[href*='/bpp/rekord/']", "els => [...new Set(els.map(e => e.href))]"
    )
    for href in hrefs:
        page.goto(href)
        page.wait_for_load_state("networkidle")
        if page.locator("button[title='Otwórz stronę DOI']").count():
            break
    mark(
        page,
        [
            {
                "sel": "button[title='Otwórz stronę DOI']",
                "arrow": "below",
                "label": "pełny tekst (DOI)",
                "dx": -190,
                "dy": 10,
            },
            {
                "sel": ".praca-mono__card",
                "text": "Metryki",
                "arrow": "left",
                "label": "punkty",
                "dy": 200,
            },
            {
                "sel": "#bibtex-toggle-btn",
                "arrow": "left",
                "label": "do Zotero / Mendeley",
            },
        ],
    )
    page.screenshot(path=out / "05-strona-publikacji.png", full_page=True)
