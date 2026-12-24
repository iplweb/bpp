"""Zrzuty ekranu: scenariusz „tabela-krzyzowa”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import demo
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import bottom_of, mark, page_box
from playwright.sync_api import Page


def pivot_ustaw(page: Page, **wybor: str) -> None:
    """Set the cross-table selects (pivot_row/pivot_col/pivot_val) one by one;
    each change reloads the results."""
    for name, label in wybor.items():
        sel = f"select[name={name}]"
        if page.locator(f"{sel} option:checked").inner_text().strip() == label:
            continue
        with page.expect_navigation():
            page.select_option(sel, label=label)
        page.wait_for_load_state("networkidle")


def zaznacz_lata(page: Page, od: str, do: str) -> None:
    """Pick a year range on the author/unit page: first year, then last."""
    for rok in (od, do):
        page.locator(f"label.autor-page__chip:has(input[value='{rok}'])").click()
    page.mouse.move(5, 5)  # no hover highlight on the last clicked chip


def tabela_krzyzowa(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/tabela-krzyzowa.md: cross table (pivot) in the multiseek search."""
    sekcja = ".autor-page__pas-cela"

    # 1. author page: years 2002-2025, then "Szukaj publikacji"
    page.goto(base + demo("olenka", "url"))
    page.wait_for_load_state("networkidle")
    zaznacz_lata(page, "2002", "2025")
    mark(
        page,
        [
            {"sel": "label.autor-page__chip:has(input[value='2025'])"},
            {
                "sel": "label.autor-page__chip:has(input[value='2002'])",
                "arrow": "below",
                "label": "1. kliknij pierwszy i ostatni rok",
                # under the right column of units: the left one has more rows
                "dx": -140,
                "dy": 0,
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
    box = page_box(page, sekcja, "Wyszukaj publikacje autora")
    shot(page, out / "01-strona-autora-lata.png", box["y"] - 20, box["height"] + 40)

    # 2. the form with the conditions; pick "tabela krzyżowa"
    page.click("button.autor-page__search-btn")
    page.wait_for_load_state("networkidle")
    page.select_option("#id_report_type", label="tabela krzyżowa")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    mark(
        page,
        [
            {
                # label right of "Dodaj ramkę", so the arrow passes below it
                "sel": "#id_report_type",
                "arrow": "above",
                "label": "3. Raport: tabela krzyżowa",
                "dx": 350,
                "dy": 55,
            },
            {
                "sel": "#multiseek-szukaj",
                "arrow": "below",
                "label": "4. Wyświetl wyniki",
                "dx": 175,
                "dy": -60,
            },
        ],
    )
    shot(
        page,
        out / "02-formularz-rodzaj-raportu.png",
        0,
        bottom_of(page, "#multiseek-szukaj", 110),
    )

    # 3. results: rows / columns / value
    page.click("#multiseek-szukaj")
    page.wait_for_load_state("networkidle")
    pivot_ustaw(
        page,
        pivot_row="Jednostka",
        pivot_col="Charakter formalny",
        pivot_val="Σ punkty PK",
    )
    mark(
        page,
        [
            {
                "sel": "select[name=pivot_row]",
                "arrow": "below",
                "label": "5. Wiersze",
                "dx": -110,
                "dy": -60,
            },
            {
                "sel": "select[name=pivot_col]",
                "arrow": "right",
                "label": "6. Kolumny",
                "dx": 60,
                "dy": -60,
            },
            {
                "sel": "select[name=pivot_val]",
                "arrow": "right",
                "label": "7. W komórce",
                "dx": 60,
                "dy": -40,
            },
        ],
    )
    ctrl = page_box(page, ".multiseek-pivot-controls")
    shot(
        page,
        out / "03-wiersze-kolumny-wartosc.png",
        ctrl["y"] - 150,
        ctrl["height"] + 190,
    )

    # 4. the result, RAZEM row and column, the note below the table
    mark(
        page,
        [
            # just a box: an arrow to an inner cell would cross the table
            # (the page text explains the cell)
            {
                "sel": (
                    "table.multiseek-pivot tbody tr:first-child td:not(.pivot-total)"
                )
            },
            {
                "sel": "table.multiseek-pivot thead th.pivot-total",
                "arrow": "right",
                "label": "suma wiersza",
                "dx": -70,  # unit names (and the table) can be long
                "dy": -30,
            },
            {
                "sel": "table.multiseek-pivot tfoot tr",
                "arrow": "right",
                "label": "suma kolumny",
                "dx": -70,
                "dy": -40,
            },
        ],
    )
    tabela = page_box(page, ".multiseek-pivot-scroll")
    shot(page, out / "04-wynik-razem.png", tabela["y"] - 20, tabela["height"] + 110)

    # 5. export (logged-in users only)
    mark(
        page,
        [
            {
                # right of it: below would cover the RAZEM column
                "sel": ".multiseek-pivot-export",
                "arrow": "right",
                "label": "Excel lub CSV",
                "dx": -70,
                "dy": 0,
            }
        ],
    )
    shot(page, out / "05-eksport.png", ctrl["y"] - 20, ctrl["height"] + 170)

    # 6. example: year x kind of work, number of works, same search
    pivot_ustaw(page, pivot_row="Rok", pivot_val="Liczba prac")
    mark(
        page,
        [
            {"sel": "select[name=pivot_row]"},
            {"sel": "select[name=pivot_col]"},
            {"sel": "select[name=pivot_val]"},
        ],
    )
    # top rows, then the last three years and the RAZEM row
    koniec = bottom_of(page, "table.multiseek-pivot tbody tr:nth-child(12)", 0)
    gora = shot(page, None, ctrl["y"] - 20, koniec - ctrl["y"] + 20)
    od = page_box(page, "table.multiseek-pivot tbody tr:nth-last-child(3)")["y"]
    dol = shot(page, None, od, bottom_of(page, "table.multiseek-pivot", 20) - od)
    stitch(page, [gora, dol], out / "06-rok-charakter.png", "kolejne lata, aż do 2002")

    # 7. example: a unit's works - authors x years, sorted by RAZEM
    page.goto(base + demo("olenka_jednostka", "url"))
    page.wait_for_load_state("networkidle")
    zaznacz_lata(page, "2020", "2025")
    page.click("button.autor-page__search-btn")
    page.wait_for_load_state("networkidle")
    page.select_option("#id_report_type", label="tabela krzyżowa")
    page.wait_for_load_state("networkidle")
    page.click("#multiseek-szukaj")
    page.wait_for_load_state("networkidle")
    pivot_ustaw(
        page,
        pivot_row="Autor",
        pivot_col="Rok",
        pivot_val="Liczba prac",
        pivot_per_page="25",
    )
    with page.expect_navigation():
        page.click("table.multiseek-pivot thead th.pivot-total a")
    page.wait_for_load_state("networkidle")
    mark(
        page,
        [
            {
                "sel": "table.multiseek-pivot thead th.pivot-total",
                "arrow": "right",
                "label": "posortowane wg RAZEM ▼",
                "dx": 20,
                "dy": -20,
            },
        ],
    )
    ctrl = page_box(page, ".multiseek-pivot-controls")
    dol = bottom_of(page, ".multiseek-pivot-note", 20)
    shot(
        page,
        out / "07-jednostka-autorzy-lata.png",
        ctrl["y"] - 20,
        dol - ctrl["y"] + 20,
    )
