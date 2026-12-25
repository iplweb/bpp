"""Zrzuty ekranu: scenariusz „import-polon-liczba-n”."""

from __future__ import annotations

import os
from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_REDAKTOR
from narzedzia.formularze import open_top_menu
from narzedzia.kadry import shot
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import VIEWPORT, new_session
from playwright.sync_api import Page

# The fake POL-on export of the demo university (docs/deweloper/dane-demo.md,
# "Plik POL-on do importu"); generate it with
# `manage.py generuj_plik_polon_demo --out <dir>` and point this at it.
PLIK_POLON = os.environ.get("BPP_DOCS_PLIK_POLON", "")


def import_polon_liczba_n(page: Page, base: str, out: Path) -> None:
    """docs/redaktor/import-polon-liczba-n.md: POL-on import (preview, save) and the N number.

    Needs bin/zrzuty/dane/import-polon-liczba-n.py run on the bare demo DB (no other
    bin/zrzuty/dane scripts), BPP_DOCS_PLIK_POLON (the .xlsx generated on that DB) and
    a freshly restored dump: the scenario saves the import for 2022-2025, so a second run on the
    same DB shows no differences.
    """
    if not PLIK_POLON:
        raise SystemExit("Set BPP_DOCS_PLIK_POLON to the demo POL-on .xlsx file.")
    red = new_session(page, base, DEMO_USER_REDAKTOR)

    def czekaj_na_koniec() -> None:
        red.wait_for_selector("#op-result .callout", state="visible", timeout=180_000)
        red.wait_for_timeout(500)

    def importuj(rok: str, zapisz: bool, ukryj: bool = True) -> None:
        red.goto(f"{base}/import_polon/dane/nowy/")
        red.wait_for_load_state("networkidle")
        red.fill("#id_rok", rok)
        red.set_checked("#id_ukryj_niezmatchowanych_autorow", ukryj)
        red.set_checked("#id_zapisz_zmiany_do_bazy", zapisz)
        red.set_input_files("#id_plik", PLIK_POLON)

    # 1. integracje -> Import POL-on XLSX -> import dyscyplin z XLS
    # (file name kept: Freshdesk links it)
    red.goto(f"{base}/")
    red.wait_for_load_state("networkidle")
    li = open_top_menu(red, "fi-link")
    mark(
        red,
        [
            {
                "sel": f"{li} a[href$='/import_polon/dane/']",
                "arrow": "right",
                "label": "import dyscyplin z XLS",
                "dx": 60,
            }
        ],
    )
    menu = page_box(red, f"{li} > .menu-columns-wrapper")
    shot(red, out / "01-menu-operacje.png", 0, menu["y"] + menu["height"] + 40)

    # 2. the form: year, unmatched authors shown, "save" left unchecked
    importuj("2025", zapisz=False, ukryj=False)
    red.mouse.move(5, 5)
    mark(
        red,
        [
            {
                "sel": "#id_rok",
                "arrow": "above",
                "label": "1. rok",
                "dx": 100,
                "dy": 0,
            },
            {
                "sel": "label[for=id_ukryj_niezmatchowanych_autorow]",
                "arrow": "right",
                "label": "2. odznacz, by widzieć błędy",
                "dx": 300,
                "dy": -40,
            },
            {
                "sel": "label[for=id_zapisz_zmiany_do_bazy]",
                "arrow": "right",
                "label": "3. puste = tylko podgląd",
                "dx": 300,
                "dy": -40,
            },
            {
                "sel": "#id_plik",
                "arrow": "below",
                "label": "4. plik .xlsx z POL-on",
                "dx": 200,
                "dy": -60,
            },
            {
                "sel": "#id_submit",
                "arrow": "right",
                "label": "5. Utwórz import",
                "dx": 20,
                "dy": -20,
            },
        ],
    )
    shot(red, out / "02-formularz.png", 0, bottom_of(red, "#id_submit", 60))

    # 3. progress page -> finished panel
    red.click("#id_submit")
    czekaj_na_koniec()
    mark(
        red,
        [
            {
                "sel": "#op-result a",
                "text": "Zobacz wyniki",
                "arrow": "below",
                "label": "najpierw przejrzyj wyniki",
                "dx": 0,
                "dy": -20,
            },
        ],
    )
    shot(red, out / "03-import-zakonczony.png", 0, bottom_of(red, "#op-result", 160))
    wyniki = red.locator("#op-result a", has_text="Zobacz wyniki").get_attribute("href")
    wyniki = base + wyniki
    zapisz_url = red.locator(
        "#op-result a", has_text="Zapisz ten import"
    ).get_attribute("href")

    # 4. results: preview warning, tabs, filters
    red.goto(wyniki)
    red.wait_for_load_state("networkidle")
    mark(
        red,
        [
            {"sel": ".callout.warning h2"},
            {"sel": "ul.tabs"},
            {"sel": ".rodzaje-zmian"},
        ],
    )
    shot(red, out / "04-wyniki-podglad.png", 0, bottom_of(red, "#filter-form", 30))

    # The results table is wider than 1280 px: shoot it in a wider window,
    # clipped to the full page width.
    tabela_sel = "a[name=pager] ~ .bpp-tabela-szeroka table.compact-table"
    red.set_viewport_size({"width": 1600, "height": 800})

    def szeroki(path: Path, box: dict, height: float) -> None:
        """Slice of the page as wide as the results table."""
        red.evaluate("window.scrollTo(0, 0)")
        red.screenshot(
            path=path,
            full_page=True,
            clip={
                "x": max(0, box["x"] - 16),
                "y": max(0, box["y"] - 20),
                "width": box["width"] + 32,
                "height": height,
            },
        )

    # 5. the "Zmiany" tab (default): only the differences
    red.wait_for_selector(f"{tabela_sel} tbody tr")
    mark(red, [{"sel": "th", "text": "Rezultat importu"}])
    tabela = page_box(red, tabela_sel)
    szeroki(out / "05-tylko-roznice.png", tabela, 700)

    # 6. the broken rows of the demo file
    red.goto(f"{wyniki}?widok=sprawdz")
    red.wait_for_load_state("networkidle")
    mark(red, [{"sel": "th", "text": "Rezultat importu"}])
    tabela = page_box(red, tabela_sel)
    szeroki(out / "06-wiersze-z-bledami.png", tabela, tabela["height"] + 40)
    red.set_viewport_size(VIEWPORT)

    # 7. authors with a discipline in BPP who are not in the file
    red.goto(f"{wyniki}?widok=spoza")
    red.wait_for_load_state("networkidle")
    tabs = page_box(red, "ul.tabs")
    shot(red, out / "07-osoby-spoza-pliku.png", tabs["y"] - 10, 520)

    # 8. confirm saving
    red.goto(base + zapisz_url)
    red.wait_for_load_state("networkidle")
    mark(
        red,
        [
            {
                "sel": "#id_submit",
                "arrow": "below",
                "label": "zapis do bazy",
                "dx": 100,
                "dy": -40,
            }
        ],
    )
    shot(red, out / "08-potwierdzenie-zapisu.png", 0, bottom_of(red, "#id_submit", 150))
    red.click("#id_submit")
    czekaj_na_koniec()

    # the remaining years, saved straight away
    for rok in ("2022", "2023", "2024"):
        importuj(rok, zapisz=True)
        red.click("#id_submit")
        czekaj_na_koniec()

    # 9. list of imports with their statistics
    red.goto(f"{base}/import_polon/dane/")
    red.wait_for_load_state("networkidle")
    mark(red, [{"sel": ".importy-table"}])
    shot(red, out / "09-lista-importow.png", 0, bottom_of(red, ".importy-legenda", 20))

    # 10. ewaluacja -> liczba N
    red.goto(f"{base}/")
    red.wait_for_load_state("networkidle")
    li = open_top_menu(red, "fi-graph-bar")
    mark(
        red,
        [
            {
                "sel": f"{li} a[href*='ewaluacja_liczba_n']",
                "arrow": "right",
                "label": "liczba N",
                "dx": 60,
            }
        ],
    )
    menu = page_box(red, f"{li} > .menu-columns-wrapper")
    shot(red, out / "10-menu-ewaluacja.png", 0, menu["y"] + menu["height"] + 40)

    # 11. compute and look at the result
    red.goto(f"{base}/ewaluacja_liczba_n/")
    red.wait_for_load_state("networkidle")
    with red.expect_navigation():
        red.click("#obliczLiczbeNButton")
    red.wait_for_load_state("networkidle")
    red.wait_for_selector("#sankcjeForm")
    mark(
        red,
        [
            {
                "sel": "#obliczLiczbeNButton",
                "arrow": "right",
                "label": "1. Oblicz liczbę N",
                "dx": 40,
                "dy": -20,
            },
            {
                "sel": "a",
                "text": "Weryfikuj poprawność bazy",
                "arrow": "left",
                "label": "kontrola danych",
                "dx": 0,
                "dy": 0,
            },
        ],
    )
    shot(
        red,
        out / "11-liczba-n-gora.png",
        0,
        bottom_of(red, ".ewaluacja-liczba-n__actions-callout", 60),
    )

    mark(
        red,
        [
            {"sel": "#sankcjeForm table"},
            {"sel": ".callout.alert"},
        ],
    )
    h = page_box(red, "h3", "Liczba N dla poszczególnych dyscyplin")
    nier = page_box(red, ".callout.alert")
    shot(
        red,
        out / "12-liczba-n-tabela.png",
        h["y"] - 20,
        nier["y"] + nier["height"] + 30 - (h["y"] - 20),
    )
    red.context.close()
