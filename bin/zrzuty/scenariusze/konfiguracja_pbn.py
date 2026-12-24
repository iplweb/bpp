"""Zrzuty ekranu: scenariusz „konfiguracja-pbn”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_ADMIN
from narzedzia.formularze import fieldset_shot, open_top_menu, otworz_uczelnie
from narzedzia.kadry import shot
from narzedzia.oznaczenia import bottom_of, mark
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page


def konfiguracja_pbn(page: Page, base: str, out: Path) -> None:
    """docs/administrator/konfiguracja-pbn.md: the "PBN API" section of the university, menu "autoryzuj PBN API"."""
    adm = new_session(page, base, DEMO_USER_ADMIN)

    # 1. Uczelnia form, "PBN API" section (fake app name and token)
    otworz_uczelnie(adm, base)
    mark(
        adm,
        [
            {
                "sel": "label[for=id_pbn_integracja]",
                "arrow": "right",
                "label": "1. włącz integrację",
                "dx": 560,
                "dy": -40,
            },
            {
                "sel": "#id_pbn_app_name",
                "arrow": "right",
                "label": "2. nazwa i token",
                "dx": -70,
                "dy": 0,
            },
            {"sel": "#id_pbn_app_token"},
            {
                "sel": "#id_pbn_api_user",
                "arrow": "right",
                "label": "3. konto do pracy w tle",
                "dy": -50,
            },
        ],
    )
    fieldset_shot(adm, out / "01-sekcja-pbn-api.png", "PBN API")

    # 2. top bar on the main page: "PBN" -> "autoryzuj PBN API"
    adm.goto(f"{base}/")
    adm.wait_for_load_state("networkidle")
    li = open_top_menu(adm, "fi-link")
    mark(
        adm,
        [
            {"sel": f"{li} > a"},
            {
                "sel": f"{li} a[href*='authorize']",
                "arrow": "left",
                "label": "PBN → autoryzuj PBN API",
                "dx": -20,
                "dy": 190,
            },
        ],
    )
    shot(
        adm,
        out / "02-menu-autoryzuj.png",
        0,
        bottom_of(adm, f"{li} .column-1 li:last-child", 2),
    )
    adm.context.close()
