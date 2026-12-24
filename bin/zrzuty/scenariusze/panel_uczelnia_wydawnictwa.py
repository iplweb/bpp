"""Zrzuty ekranu: scenariusz „panel-uczelnia-wydawnictwa”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_REDAKTOR, demo
from narzedzia.kadry import shot
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page

# Demo article with three authors, for reordering them:
# demo("oswiadczenia", "rekord") (praca Andrzeja Kmicica z 2023 r.).


def panel_uczelnia_wydawnictwa(page: Page, base: str, out: Path) -> None:
    """docs/redaktor/wydawnictwa.md: form tabs, the profile setting for the old look, author order."""
    red = new_session(page, base, DEMO_USER_REDAKTOR)
    red.goto(
        f"{base}/admin/bpp/wydawnictwo_ciagle/{demo('oswiadczenia', 'rekord', 'pk')}"
        "/change/"
    )
    red.wait_for_load_state("networkidle")
    nav = ".grp-tabs-nav"

    # 2. the tab bar at the top of the form (tab "Opis" open)
    mark(
        red,
        [
            {
                "sel": nav,
                "arrow": "above",
                "label": "zakładki formularza",
                "dx": -370,
                "dy": 70,
            },
        ],
    )
    pasek = page_box(red, nav)
    shot(
        red,
        out / "02-zakladki-formularza.png",
        0,
        pasek["y"] + pasek["height"] + 120,
    )

    # 1. tab "Autorzy": collapsed authors are easier to reorder
    red.reload()
    red.wait_for_load_state("networkidle")
    grupa = "#autorzy_set-group"
    red.click("#grp-tab-autorzy")
    red.wait_for_timeout(300)
    red.click(f"{grupa} > .grp-tools .grp-close-handler")
    red.wait_for_timeout(600)
    mark(
        red,
        [
            {
                "sel": "#grp-tab-autorzy",
                "arrow": "right",
                "label": "zakładka „Autorzy”",
                "dx": 118,
                "dy": -83,
            },
            {
                "sel": "#autorzy_set1 .grp-drag-handler",
                "arrow": "left",
                "label": "chwyć i przeciągnij w górę lub w dół",
                "dx": -100,
                "dy": 40,
            },
            {
                "sel": f"{grupa} a.grp-add-handler:not(.grp-icon)",
                "arrow": "right",
                "label": "dodaj autora",
                "dx": 200,
                "dy": 0,
            },
        ],
    )
    top = page_box(red, "#grp-content-title h1, h1")["y"] - 20
    box = page_box(red, grupa)
    shot(
        red,
        out / "01-kolejnosc-autorow.png",
        top,
        box["y"] + box["height"] + 60 - top,
    )

    # 3. profile: back to the old look (the setting is for staff only)
    red.goto(f"{base}/bpp/profil/")
    red.wait_for_load_state("networkidle")
    pole = "#id_zakladki_w_formularzach"
    red.select_option(pole, label="Wszystkie sekcje na jednej stronie")
    # room for the box: the field label sits right above the select
    red.add_style_tag(content=f"{pole}{{margin-top:8px}}")
    mark(
        red,
        [
            {
                "sel": pole,
                "arrow": "above",
                "label": "dawny wygląd: jedna strona",
                "dx": -120,
                "dy": 96,
            },
            {"sel": "form.callout button[type=submit]"},
        ],
    )
    sekcja = page_box(red, "h3", "Ustawienia wyświetlania")
    shot(
        red,
        out / "03-profil-wyglad-formularzy.png",
        sekcja["y"] - 8,
        bottom_of(red, "form.callout button[type=submit]", 40) - sekcja["y"] + 8,
    )
    red.context.close()
