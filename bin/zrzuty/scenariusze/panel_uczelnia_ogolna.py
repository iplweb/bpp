"""Zrzuty ekranu: scenariusz „panel-uczelnia-ogolna”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_ADMIN, DEMO_USER_REDAKTOR, demo
from narzedzia.formularze import open_admin_menu, open_fieldset
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import mark, page_box
from narzedzia.przegladarka import VIEWPORT, new_session
from playwright.sync_api import Page


def panel_uczelnia_ogolna(page: Page, base: str, out: Path) -> None:
    """docs/administrator/ogolna.md: author visibility, tab "Wygląd strony",
    the author page tile editor and the column picker.

    Needs bin/zrzuty/dane/panel-uczelnia.py (accounts skrzetuski and zagloba).
    """
    w = VIEWPORT["width"]
    red = new_session(page, base, DEMO_USER_REDAKTOR)
    adm = new_session(page, base, DEMO_USER_ADMIN)

    # 1. author form: "Pokazuj na stronie jednostki" in "Widoczność"
    red.goto(f"{base}/admin/bpp/autor/{demo('helena', 'pk')}/change/")
    red.wait_for_load_state("networkidle")
    sekcja = open_fieldset(red, "Widoczność")
    mark(
        red,
        [
            {
                "sel": ".form-row.pokazuj_na_stronie_jednostki label",
                "arrow": "right",
                "label": "odznacz, by ukryć autora",
                "dx": 200,
                "dy": -40,
            }
        ],
    )
    box = page_box(red, sekcja)
    shot(
        red,
        out / "01-pokazuj-na-stronie-jednostki.png",
        box["y"] - 15,
        box["height"] + 30,
    )

    # 2. university form, tab "Wygląd strony": who sees what (record page,
    # rankings and slot reports)
    uczelnia = f"{base}/admin/bpp/uczelnia/"
    adm.goto(uczelnia)
    adm.wait_for_load_state("networkidle")
    adm.locator("#result_list tbody a").first.click()
    adm.wait_for_load_state("networkidle")
    mark(
        adm,
        [
            {
                "sel": "#grp-tab-wyglad-strony",
                "arrow": "right",
                "label": "zakładka „Wygląd strony”",
                "dx": 120,
                "dy": 0,
            },
            {
                "sel": ".form-row.pokazuj_status_korekty select",
                "arrow": "right",
                "label": "zawsze / zalogowani / zespół / nigdy",
                "dx": 40,
                "dy": 10,
            },
            {"sel": ".form-row.pokazuj_ranking_autorow select"},
        ],
    )
    zakladki = page_box(adm, ".grp-tabs-nav")
    od = page_box(adm, ".form-row.pokazuj_status_korekty")
    do = page_box(adm, ".form-row.pokazuj_tabele_slotow_na_stronie_rekordu")
    rankingi = open_fieldset(adm, "Rankingi i raporty slotów")
    rb = page_box(adm, rankingi)
    stitch(
        adm,
        [
            shot(adm, None, 0, zakladki["y"] + zakladki["height"] + 90),
            shot(adm, None, od["y"] - 10, do["y"] + do["height"] - od["y"] + 20),
            shot(adm, None, rb["y"] - 10, rb["height"] + 20),
        ],
        out / "02-strona-wizualna.png",
        "niżej na tej samej zakładce",
    )

    # 3. "Profil autora (podstrona)": the tile editor
    sekcja = open_fieldset(adm, "Profil autora (podstrona)")
    kafelek = ".uklad-profilu-kafelek[data-klucz]"
    mark(
        adm,
        [
            {
                "sel": f"{kafelek}:nth-child(2) .uklad-uchwyt",
                "arrow": "left",
                "label": "1",
                "dx": 40,
                "dy": -40,
            },
            {
                "sel": f"{kafelek}:nth-child(3) .uklad-widoczna",
                "arrow": "left",
                "label": "2",
                "dx": 40,
                "dy": 30,
            },
            {
                "sel": f"{kafelek}:nth-child(4) .uklad-szerokosc-select",
                "arrow": "right",
                "label": "3",
                "dx": 260,
                "dy": -60,
            },
            {
                "sel": f"{kafelek}:nth-child(6) .uklad-limit-select",
                "arrow": "right",
                "label": "4",
                "dx": 120,
                "dy": 0,
            },
        ],
    )
    box = page_box(adm, sekcja)
    shot(adm, out / "03-profil-autora-kafelki.png", box["y"] - 10, box["height"] + 20)

    # 4. any list in the editing module: the "Kolumny" button
    lista = f"{base}/admin/bpp/wydawnictwo_ciagle/"
    adm.goto(lista)
    adm.wait_for_load_state("networkidle")
    mark(
        adm,
        [
            {
                "sel": "#dyncol-button",
                "arrow": "below",
                "label": "Kolumny",
                "dx": -220,
                "dy": 20,
            }
        ],
    )
    adm.screenshot(
        path=out / "04-przycisk-kolumny.png",
        clip={"x": 0, "y": 0, "width": w, "height": 420},
    )

    # 5. the column picker (superuser: also the global defaults)
    adm.click("#dyncol-button")
    adm.wait_for_selector(
        "#dyncol-modal:not([hidden]) #dyncol-list li", state="visible"
    )
    adm.wait_for_timeout(800)
    mark(
        adm,
        [
            {
                "sel": ".dyncol-scope",
                "arrow": "right",
                "label": "1. dla mnie / dla wszystkich",
                "dx": -170,
                "dy": -110,
            },
            {
                "sel": "#dyncol-list li:nth-child(3) .dyncol-handle, #dyncol-list li:nth-child(3) [class*=handle]",
                "arrow": "left",
                "label": "2. przeciągnij",
                "dx": -40,
                "dy": -20,
            },
            {
                "sel": "#dyncol-list li:nth-child(8) input[type=checkbox]",
                "arrow": "left",
                "label": "3. pokaż / ukryj",
                "dx": -40,
                "dy": 20,
            },
            {
                "sel": "#dyncol-save",
                "arrow": "right",
                "label": "4. Zapisz",
                "dx": 40,
                "dy": -60,
            },
        ],
    )
    adm.screenshot(path=out / "05-okno-kolumn.png")
    adm.keyboard.press("Escape")

    # 6. Administracja -> Kolumny w module redagowania: saved layouts
    adm.goto(f"{base}/admin/")
    adm.wait_for_load_state("networkidle")
    li = open_admin_menu(adm, "menu-icon-admin")
    mark(
        adm,
        [
            {
                "sel": f"{li} > ul a[href*='dynamic_admin_columns']",
                "arrow": "left",
                "label": "Kolumny w module redagowania",
                "dx": 0,
                "dy": -180,
            }
        ],
    )
    menu = page_box(adm, f"{li} > ul")
    adm.screenshot(
        path=out / "06-menu-kolumny.png",
        clip={"x": 0, "y": 0, "width": w, "height": menu["y"] + menu["height"] + 60},
    )
