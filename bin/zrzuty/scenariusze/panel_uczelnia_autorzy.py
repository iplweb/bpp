"""Zrzuty ekranu: scenariusz „panel-uczelnia-autorzy”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_REDAKTOR, demo
from narzedzia.kadry import shot
from narzedzia.oznaczenia import mark, page_box
from narzedzia.przegladarka import VIEWPORT, new_session
from playwright.sync_api import Page

# Demo author with three workplaces (bin/zrzuty/dane/panel-uczelnia.py):
# demo("helena").


def panel_uczelnia_autorzy(page: Page, base: str, out: Path) -> None:
    """docs/redaktor/autorzy.md: "Aktualna jednostka" and the author's workplaces.
    Needs bin/zrzuty/dane/panel-uczelnia.py."""
    red = new_session(page, base, DEMO_USER_REDAKTOR)
    red.goto(f"{base}/admin/bpp/autor/{demo('helena', 'pk')}/change/")
    red.wait_for_load_state("networkidle")
    red.add_style_tag(content=".grp-fixed-footer{display:none!important}")

    # 1. read-only "Aktualna jednostka"
    mark(
        red,
        [
            {
                "sel": ".form-row.aktualna_jednostka .grp-readonly, .form-row.aktualna_jednostka a",
                "arrow": "right",
                "label": "wyliczane z miejsc pracy",
                "dx": 60,
                "dy": -30,
            }
        ],
    )
    box = page_box(red, ".form-row.aktualna_jednostka")
    shot(red, out / "01-aktualna-jednostka.png", box["y"] - 140, box["height"] + 200)

    # 2. the workplaces table - wider than the window, so widen it for this shot
    szer = 1720
    red.set_viewport_size({"width": szer, "height": VIEWPORT["height"]})
    red.wait_for_timeout(500)
    grupa = "#autor_jednostka_set-group"
    mark(
        red,
        [
            {
                "sel": "#autor_jednostka_set0 .grp-td.zakonczyl_prace input",
                "arrow": "below",
                "label": "praca zakończona",
                "dx": -330,
                "dy": 70,
            },
            {
                "sel": "#autor_jednostka_set1 .grp-td.podstawowe_miejsce_pracy select",
                "arrow": "left",
                "label": "podstawowe miejsce pracy",
                "dx": 0,
                "dy": 160,
            },
        ],
    )
    box = page_box(red, grupa)
    red.evaluate("window.scrollTo(0, 0)")
    red.screenshot(
        path=out / "02-miejsca-pracy.png",
        full_page=True,
        clip={"x": 0, "y": box["y"] - 10, "width": szer, "height": box["height"] + 100},
    )
    red.set_viewport_size(VIEWPORT)
