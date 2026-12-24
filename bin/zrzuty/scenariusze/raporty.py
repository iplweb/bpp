"""Zrzuty ekranu: scenariusz „raporty”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_RAPORTY, demo
from narzedzia.formularze import open_top_menu, select2
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page


def raporty(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/raporty-krok-po-kroku.md: the report guide (account in "generowanie raportów")."""
    rap = new_session(page, base, DEMO_USER_RAPORTY)
    submit = "input[type=submit]"

    def lata(od: str = "2022", do: str = "2025") -> None:
        rap.fill("[name=od_roku]", od)
        rap.fill("[name=do_roku]", do)

    # 1. "raporty" menu
    li = open_top_menu(rap, "fi-graph-trend")
    mark(
        rap,
        [
            {
                "sel": f"{li} > ul a",
                "text": "Raport jednostek",
                "arrow": "right",
                "label": "listy prac: wydział, jednostka, autor",
                "dx": 40,
            },
            {
                "sel": f"{li} > ul a",
                "text": "ranking",
                "arrow": "right",
                "label": "ranking autorów",
                "dx": 40,
                "dy": 10,
            },
        ],
    )
    menu = page_box(rap, f"{li} > ul")
    shot(rap, out / "01-menu-raporty.png", 0, menu["y"] + menu["height"] + 40)

    # 2. Raport jednostek: unit + years
    rap.goto(f"{base}/nowe_raporty/raport-jednostek/")
    rap.wait_for_load_state("networkidle")
    select2(rap, "select[name=obiekt]", demo("olenka_jednostka", "nazwa"))
    lata()
    rap.mouse.move(5, 5)
    mark(
        rap,
        [
            {
                "sel": "select[name=obiekt] + .select2",
                "arrow": "right",
                "label": "1. jednostka",
                "dx": 0,
                "dy": -40,
            },
            {
                "sel": "[name=do_roku]",
                "arrow": "right",
                "label": "2. lata",
                "dx": 0,
                "dy": -40,
            },
            {
                "sel": "select[name=_export]",
                "arrow": "below",
                "label": "ekran, Word albo Excel",
                "dx": 100,
                "dy": -50,
            },
            {
                "sel": f"{submit}[value='Pobierz raport']",
                "arrow": "right",
                "label": "3. Pobierz raport",
                "dx": 20,
                "dy": -40,
            },
        ],
    )
    shot(
        rap,
        out / "02-raport-jednostek-formularz.png",
        0,
        bottom_of(rap, f"{submit}[value='Pobierz raport']", 40),
    )

    # 3. its result, with Word/Excel downloads
    rap.click(f"{submit}[value='Pobierz raport']")
    rap.wait_for_load_state("networkidle")
    mark(
        rap,
        [
            {
                "sel": "a",
                "text": "pobierz jako MS Word",
                "arrow": "left",
                "label": "pobierz plik",
                "dx": 0,
                "dy": -40,
            },
            {"sel": "a", "text": "pobierz jako XLSX"},
        ],
    )
    shot(rap, out / "03-raport-jednostek-wynik.png", 0, 700)

    # 4. Ranking autorów
    rap.goto(f"{base}/bpp/raporty/ranking-autorow/wybierz/")
    rap.wait_for_load_state("networkidle")
    lata()
    rap.mouse.move(5, 5)
    mark(
        rap,
        [
            {
                "sel": "[name=do_roku]",
                "arrow": "right",
                "label": "1. lata",
                "dx": 0,
                "dy": -40,
            },
            {
                "sel": f"{submit}[value='Otwórz']",
                "arrow": "right",
                "label": "2. Otwórz",
                "dx": 20,
                "dy": -40,
            },
        ],
    )
    box = page_box(rap, f"{submit}[value='Otwórz']")
    top = shot(rap, None, 0, 520)
    bottom = shot(rap, None, box["y"] - 200, 280)
    stitch(
        rap,
        [top, bottom],
        out / "04-ranking-formularz.png",
        "niżej: filtry (opcjonalne) — przewiń do przycisku „Otwórz”",
    )

    # 5. ranking result
    rap.click(f"{submit}[value='Otwórz']")
    rap.wait_for_load_state("networkidle")
    mark(
        rap,
        [
            {
                "sel": "a",
                "text": "Pobierz XLSX",
                "arrow": "left",
                "label": "do Excela",
                "dx": 0,
                "dy": -40,
            }
        ],
    )
    shot(rap, out / "05-ranking-wynik.png", 0, 700)

    # 6. Raport slotów - zerowy: who has a discipline but no slots
    rap.goto(f"{base}/raport_slotow/raport-slotow-zerowy/")
    rap.wait_for_load_state("networkidle")
    lata()
    rap.click(f"{submit}[value='Wyślij formularz']")
    rap.wait_for_load_state("networkidle")
    mark(
        rap,
        [
            {
                "sel": "input[value='Pobierz XLS']",
                "arrow": "above",
                "label": "do Excela",
                "dx": -200,
                "dy": 50,
            }
        ],
    )
    shot(rap, out / "06-raport-zerowy-wynik.png", 0, 700)

    # 7. Raport slotów - ewaluacja: every author x work x discipline
    rap.goto(f"{base}/raport_slotow/raport-slotow-ewaluacja/")
    rap.wait_for_load_state("networkidle")
    lata()
    rap.click(f"{submit}[value='Pobierz raport']")
    rap.wait_for_load_state("networkidle")
    mark(
        rap,
        [
            {
                "sel": "input[value='Pobierz XLS']",
                "arrow": "above",
                "label": "do Excela",
                "dx": -200,
                "dy": 50,
            }
        ],
    )
    shot(rap, out / "07-raport-ewaluacja-wynik.png", 0, 700)
    rap.context.close()
