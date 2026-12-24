"""Zrzuty ekranu: scenariusz „wyszukiwanie-precyzyjne-zapisane”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_ADMIN, DEMO_USER_REDAKTOR
from narzedzia.kadry import shot
from narzedzia.multiseek import ms_dodaj, ms_jednostka, ms_reset, ms_warunek
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page


def wyszukiwanie_precyzyjne_zapisane(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/wyszukiwanie-precyzyjne-zapisane.md: saved search forms."""
    red = new_session(page, base, DEMO_USER_REDAKTOR)

    # 1. "Zapisz formularz" (staff only)
    ms_reset(red, base)
    ms_warunek(red, 0, "Jednostka", "równa", *ms_jednostka())
    ms_dodaj(red)
    ms_warunek(red, 1, "Charakter formalny ogólny", "równy", "artykuł")
    # "Zapisz formularz…" sits in the "Formularz" drop-down
    red.click("#multiseekFormularzMenu")
    red.locator("#saveFormButton").wait_for(state="visible")
    red.wait_for_timeout(400)
    mark(
        red,
        [
            {"sel": "#multiseekFormularzMenu"},
            {
                # the menu opens at the right edge: label left of it
                "sel": "#saveFormButton",
                "arrow": "left",
                "label": "Zapisz formularz…",
                "dx": -40,
                "dy": 0,
            },
        ],
    )
    top = page_box(red, "#frame-0")["y"] - 20
    shot(
        red,
        out / "01-zapisz-formularz.png",
        top,
        bottom_of(red, "#saveFormButton", 120) - top,
    )

    # save it: name prompt, then "public?" confirm (answered: no)
    pytania = []

    def odpowiedz(dialog):
        pytania.append(f"{dialog.type}: {dialog.message}")
        if dialog.type == "prompt":
            dialog.accept(f"{ms_jednostka()[0]} — artykuły")
        elif "dostępny dla wszystkich" in dialog.message:
            dialog.dismiss()
        else:
            dialog.accept()

    red.on("dialog", odpowiedz)
    red.evaluate("mark => document.getElementById('kb-overlay')?.remove()", None)
    if not red.locator("#saveFormButton").is_visible():
        # "Zapisz formularz…" sits in the "Formularz" drop-down
        red.click("#multiseekFormularzMenu")
        red.locator("#saveFormButton").wait_for(state="visible")
    red.click("#saveFormButton")
    red.wait_for_timeout(3500)
    for p in pytania:
        print("  ", p)

    # 2. "Wczytaj formularz" list
    red.goto(f"{base}/multiseek/")
    red.wait_for_load_state("networkidle")
    red.evaluate(
        "() => { document.getElementById('saveFormButton')"
        ".closest('.grid-x').style.marginTop = '80px' }"
    )
    red.click("button[data-toggle='multiseek-form-menu']")
    red.wait_for_selector("#multiseek-form-menu", state="visible")
    red.wait_for_timeout(500)
    mark(
        red,
        [
            {
                # "Formularz" sits at the right edge: labels go left of it
                "sel": "button[data-toggle='multiseek-form-menu']",
                "arrow": "left",
                "label": "1. Formularz",
                "dx": -60,
                "dy": -35,
            },
            {
                "sel": "#multiseek-form-menu li a[data-load-form-id]",
                "arrow": "left",
                "label": "2. wybierz zapisany",
                "dx": -40,
                "dy": 0,
            },
        ],
    )
    menu = page_box(red, "#multiseek-form-menu")
    top = page_box(red, "#saveFormButton")["y"] - 110
    shot(
        red,
        out / "02-wczytaj-formularz.png",
        top,
        menu["y"] + menu["height"] + 60 - top,
    )
    red.context.close()

    # 3. admin list of saved forms (deleting, owner, "public")
    adm = new_session(page, base, DEMO_USER_ADMIN)
    adm.goto(f"{base}/admin/multiseek/searchform/")
    adm.wait_for_load_state("networkidle")
    mark(
        adm,
        [
            {
                "sel": "#result_list",
                "arrow": "below",
                "label": "nazwa, właściciel, publiczny",
                "dx": 100,
                "dy": -20,
            }
        ],
    )
    lista = page_box(adm, "#result_list")
    shot(adm, out / "03-lista-w-panelu.png", 0, lista["y"] + lista["height"] + 120)
    adm.context.close()
