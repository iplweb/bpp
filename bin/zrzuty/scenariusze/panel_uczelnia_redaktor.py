"""Zrzuty ekranu: scenariusz „panel-uczelnia-redaktor”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_ADMIN
from narzedzia.formularze import TOP_MENU, open_admin_menu, open_fieldset, open_top_menu
from narzedzia.kadry import shot
from narzedzia.oznaczenia import mark, page_box
from narzedzia.przegladarka import VIEWPORT, new_session
from playwright.sync_api import Page


def panel_uczelnia_redaktor(page: Page, base: str, out: Path) -> None:
    """docs/redaktor/uczelnia.md: opening the university settings, PBN section,
    "Obca jednostka". Needs bin/zrzuty/dane/panel-uczelnia.py (superuser zagloba:
    the PBN section is shown to superusers only)."""
    w = VIEWPORT["width"]

    # 1. anonymous visitor: "zaloguj" in the top bar
    anon = new_session(page, base)
    zaloguj = TOP_MENU.format(icon="fi-lock")
    if anon.locator(f"{zaloguj} > ul").count():
        zaloguj = open_top_menu(anon, "fi-lock")
    mark(
        anon,
        [
            {
                "sel": f"{zaloguj} > a",
                "arrow": "right",
                "label": "1. zaloguj",
                "dx": 330,
                "dy": -40,
            },
            {
                "sel": f"{zaloguj} > ul a[href*='login']",
                "arrow": "right",
                "label": "2. logowanie",
                "dx": 60,
                "dy": -20,
            },
        ],
    )
    anon.screenshot(
        path=out / "01-zaloguj.png", clip={"x": 0, "y": 0, "width": w, "height": 330}
    )
    anon.context.close()

    # 2. logged in: "redagowanie" -> "redagowanie" opens the editing module
    adm = new_session(page, base, DEMO_USER_ADMIN)
    li = open_top_menu(adm, "fi-pencil")
    mark(
        adm,
        [
            {
                # box only: a label would cover the "Importy" column
                "sel": f"{li} .menu-columns-wrapper a[href='/admin/']",
            }
        ],
    )
    menu = page_box(adm, f"{li} > .menu-columns-wrapper")
    shot(adm, out / "02-menu-redagowanie.png", 0, menu["y"] + menu["height"] + 30)

    # 3. editing module: Struktura -> Uczelnia
    adm.mouse.move(5, 700)
    adm.goto(f"{base}/admin/")
    adm.wait_for_load_state("networkidle")
    li = open_admin_menu(adm, "menu-icon-structure")
    mark(
        adm,
        [
            {"sel": f"{li} > a"},
            {
                "sel": f"{li} > ul a[href='/admin/bpp/uczelnia/']",
                "arrow": "right",
                "label": "Struktura ➡ Uczelnia",
                "dx": 40,
                "dy": 30,
            },
        ],
    )
    adm.screenshot(
        path=out / "03-menu-struktura.png",
        clip={"x": 0, "y": 0, "width": w, "height": 260},
    )

    # 4. the list has one university: click its name
    adm.mouse.move(5, 700)
    adm.goto(f"{base}/admin/bpp/uczelnia/")
    adm.wait_for_load_state("networkidle")
    mark(
        adm,
        [
            {
                "sel": "#result_list tbody tr:first-child th a, #result_list tbody tr:first-child td a",
                "arrow": "below",
                "label": "kliknij nazwę uczelni",
                "dx": 40,
                "dy": 0,
            }
        ],
    )
    adm.screenshot(
        path=out / "04-lista-uczelni.png",
        clip={"x": 0, "y": 0, "width": w, "height": 400},
    )

    # 5. the "PBN API" section
    adm.locator("#result_list tbody a").first.click()
    adm.wait_for_load_state("networkidle")
    sekcja = open_fieldset(adm, "PBN API")
    mark(
        adm,
        [
            {"sel": ".form-row.pbn_integracja"},
            {
                "sel": ".form-row.pbn_app_token input",
                "arrow": "right",
                "label": "token z PBN (nie jest wyświetlany)",
                "dx": 120,
                "dy": -40,
            },
        ],
    )
    box = page_box(adm, sekcja)
    shot(adm, out / "05-pbn-api.png", box["y"] - 10, box["height"] + 20)

    # 6. "Obca jednostka" at the top of the form
    adm.add_style_tag(content=".grp-fixed-footer{display:none!important}")
    mark(
        adm,
        [
            {
                "sel": ".form-row.obca_jednostka .select2-selection",
                "arrow": "above",
                "label": "Obca jednostka",
                "dx": 300,
                "dy": 50,
            }
        ],
    )
    box = page_box(adm, ".form-row.obca_jednostka")
    shot(adm, out / "06-obca-jednostka.png", 0, box["y"] + box["height"] + 15)

    # 7. the form's tabs
    adm.goto(adm.url.split("#")[0])
    adm.wait_for_load_state("networkidle")
    adm.add_style_tag(content=".grp-fixed-footer{display:none!important}")
    mark(
        adm,
        [
            {
                "sel": ".grp-tabs-nav",
                "arrow": "below",
                "label": "zakładki formularza uczelni",
                "dx": 200,
                "dy": 60,
            }
        ],
    )
    box = page_box(adm, ".grp-tabs-nav")
    shot(adm, out / "07-zakladki.png", 0, box["y"] + box["height"] + 260)
