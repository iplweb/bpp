"""Zrzuty ekranu: scenariusz „punkty-i-sloty”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_RAPORTY, demo
from narzedzia.formularze import open_top_menu, select2
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page

# A demo record by Aleksandra Billewicz with points and slots (after the slot fix-up of
# the demo DB, docs/deweloper/zrzuty-ekranu.md): demo("rekord_ze_slotami").


def punkty_i_sloty(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/punkty-i-sloty.md: points and slots on the author and record pages, author slot report."""
    rap = new_session(page, base, DEMO_USER_RAPORTY)

    # 1. author page: the points chart is a few screens down
    rap.goto(base + demo("olenka", "url"))
    rap.wait_for_load_state("networkidle")
    rap.wait_for_timeout(1500)  # charts animate in
    top = shot(rap, None, 0, 420)
    mark(rap, [{"sel": "h3", "text": "Punkty MNiSW w latach"}])
    h = page_box(rap, "h3", "Punkty MNiSW w latach")
    bottom = shot(rap, None, h["y"] - 20, 420)
    stitch(
        rap,
        [top, bottom],
        out / "01-strona-autora-punkty.png",
        "przewiń do sekcji „Punkty MNiSW w latach”",
    )

    # 2. record page: who got how many points and slots, per discipline
    rap.goto(base + demo("rekord_ze_slotami", "url"))
    rap.wait_for_load_state("networkidle")
    mark(rap, [{"sel": "h3", "text": "Punkty i sloty autorów"}])
    h = page_box(rap, "h3", "Punkty i sloty autorów")
    top = shot(rap, None, 0, 330)
    bottom = shot(rap, None, h["y"] - 20, 260)
    stitch(
        rap,
        [top, bottom],
        out / "02-strona-pracy-sloty.png",
        "przewiń do tabeli „Punkty i sloty autorów”",
    )

    # 3. ewaluacja menu -> raport slotów - autor
    rap.goto(f"{base}/")
    rap.wait_for_load_state("networkidle")
    li = open_top_menu(rap, "fi-graph-bar")
    mark(
        rap,
        [
            {
                "sel": f"{li} a[href*='raport-slotow-autor']",
                "arrow": "right",
                "label": "punkty i sloty jednej osoby",
                "dx": 40,
            }
        ],
    )
    menu = page_box(rap, f"{li} > .menu-columns-wrapper")
    shot(rap, out / "03-menu-ewaluacja.png", 0, menu["y"] + menu["height"] + 40)

    # 4. the form
    rap.goto(f"{base}/raport_slotow/raport-slotow-autor/")
    rap.wait_for_load_state("networkidle")
    select2(rap, "select[name=obiekt]", "Billewicz Aleksandra")
    rap.fill("[name=od_roku]", "2022")
    rap.fill("[name=do_roku]", "2025")
    rap.mouse.move(5, 5)
    mark(
        rap,
        [
            {
                "sel": "select[name=obiekt] + .select2",
                "arrow": "right",
                "label": "1. autor",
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
                "sel": "input[type=submit][value='Pobierz raport']",
                "arrow": "right",
                "label": "3. Pobierz raport",
                "dx": 20,
                "dy": -40,
            },
        ],
    )
    shot(
        rap,
        out / "04-raport-slotow-autor-formularz.png",
        0,
        bottom_of(rap, "input[type=submit][value='Pobierz raport']", 40),
    )

    # 5. the result: one table per discipline
    rap.click("input[type=submit][value='Pobierz raport']")
    rap.wait_for_load_state("networkidle")
    mark(
        rap,
        [
            {"sel": "a", "text": "pobierz XLS"},
            {
                "sel": "a",
                "text": "pobierz PDF",
                "arrow": "right",
                "label": "Excel albo PDF",
                "dx": 40,
                "dy": -40,
            },
        ],
    )
    shot(rap, out / "05-raport-slotow-autor-wynik.png", 0, 760)
    rap.context.close()
