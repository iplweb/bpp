"""Zrzuty ekranu: scenariusz „admin-zglaszanie-publikacji”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_ADMIN, DEMO_USER_REDAKTOR, demo
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import mark, page_box
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page


def admin_zglaszanie_publikacji(page: Page, base: str, out: Path) -> None:
    """docs/administrator/zglaszanie-publikacji.md: form visibility, login and fee options, per-faculty notifications (superuser); run bin/zrzuty/dane/admin-zglaszanie-publikacji.py first."""
    adm = new_session(page, base, DEMO_USER_ADMIN)

    # 1. university settings, tab "Redakcja", section "Zgłaszanie
    # publikacji": who sees the button
    adm.goto(f"{base}/admin/bpp/uczelnia/")
    adm.wait_for_load_state("networkidle")
    adm.locator("#result_list tbody a").first.click()
    adm.wait_for_load_state("networkidle")
    mark(
        adm,
        [
            {
                "sel": "#grp-tab-redakcja",
                "arrow": "right",
                "label": "1. zakładka „Redakcja”",
                "dx": 120,
                "dy": 0,
            },
            {
                "sel": "#id_pokazuj_formularz_zglaszania_publikacji",
                "arrow": "right",
                "label": "2. zawsze / tylko dla zalogowanych / nigdy",
                "dy": -40,
            },
        ],
    )
    adm.add_style_tag(content=".grp-fixed-footer{display:none!important}")
    zakladki = page_box(adm, ".grp-tabs-nav")
    sekcja = page_box(adm, "fieldset.grp-module", "Zgłaszanie publikacji")
    stitch(
        adm,
        [
            shot(adm, None, 0, zakladki["y"] + zakladki["height"] + 90),
            shot(adm, None, sekcja["y"] - 8, sekcja["height"] + 16),
        ],
        out / "01-widocznosc-przycisku.png",
        "przewiń w dół",
    )

    # 2. "Zgłaszanie publikacji": login required, fee questions per type
    mark(
        adm,
        [
            {
                "sel": "label[for=id_wymagaj_logowania_zglos_publikacje]",
                "arrow": "right",
                "label": "1. tylko zalogowani",
                "dx": 320,
                "dy": -45,
            },
            *(
                {"sel": f"label[for=id_wymagaj_oplatach_{rodzaj}]"}
                for rodzaj in ("artykul", "monografia", "rozdzial", "inne")
            ),
            {
                "sel": "label[for=id_wymagaj_oplatach_monografia]",
                "arrow": "right",
                "label": "2. pytaj o opłaty dla tych rodzajów",
                "dx": 300,
                "dy": -40,
            },
        ],
    )
    fs = page_box(adm, "fieldset.grp-module", "Wymagaj informacji o opłatach")
    shot(adm, out / "02-zglaszanie-publikacji.png", fs["y"] - 10, fs["height"] + 20)

    # 3. Administracja -> "Obsługa zgłoszeń prac - wydziały" -> add
    adm.goto(f"{base}/admin/zglos_publikacje/obslugujacy_zgloszenia_wydzialow/add/")
    adm.wait_for_load_state("networkidle")
    opcja = adm.locator("#id_user option", has_text=f"({DEMO_USER_REDAKTOR})")
    adm.select_option("#id_user", value=opcja.get_attribute("value"))
    adm.select_option("#id_wydzial", label=demo("wydzial_zgloszen"))
    mark(
        adm,
        [
            {
                "sel": "#id_user",
                "arrow": "right",
                "label": "1. kto dostaje powiadomienia",
                "dy": -40,
            },
            {
                "sel": "#id_wydzial",
                "arrow": "right",
                "label": "2. wydział razem z jednostkami podrzędnymi",
                "dx": 80,
                "dy": 0,
            },
        ],
    )
    shot(adm, out / "03-obsluga-zgloszen-wydzialy.png", 0, 290)
    adm.context.close()
