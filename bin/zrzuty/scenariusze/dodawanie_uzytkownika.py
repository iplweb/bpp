"""Zrzuty ekranu: scenariusz „dodawanie-uzytkownika”."""

from __future__ import annotations

import secrets
from pathlib import Path

from narzedzia.formularze import open_admin_menu, open_fieldset
from narzedzia.kadry import shot
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import VIEWPORT, new_session
from playwright.sync_api import Page


def dodawanie_uzytkownika(page: Page, base: str, out: Path) -> None:
    """docs/administrator/dodawanie-uzytkownika.md: nowe konto, uprawnienia, blokada konta.

    Zakłada konto ``mwolodyjowski`` i dezaktywuje ``charlamp`` — przed każdym
    przebiegiem uruchom bin/zrzuty/dane/dodawanie-uzytkownika.py.
    """
    adm = new_session(page, base, "podbipieta")
    w = VIEWPORT["width"]

    # 1. menu Administracja -> Użytkownicy
    adm.goto(f"{base}/admin/")
    adm.wait_for_load_state("networkidle")
    li = open_admin_menu(adm, "menu-icon-admin")
    mark(
        adm,
        [
            {
                "sel": f"{li} > ul a[href$='/bpp/bppuser/']",
                "arrow": "right",
                "label": "Użytkownicy",
            }
        ],
    )
    menu = page_box(adm, f"{li} > ul")
    shot(adm, out / "01-menu-administracja.png", 0, menu["y"] + menu["height"] + 40)

    # 2. lista, przycisk „Dodaj użytkownik”
    adm.goto(f"{base}/admin/bpp/bppuser/")
    adm.wait_for_load_state("networkidle")
    mark(
        adm,
        [
            {
                "sel": "a[href$='/bpp/bppuser/add/']",
                "arrow": "left",
                "label": "dodaj nowe konto",
                "dy": -50,
            }
        ],
    )
    shot(adm, out / "02-dodaj-uzytkownika.png", 0, bottom_of(adm, "#result_list", 60))

    # 3. pierwszy krok: login i hasło
    adm.goto(f"{base}/admin/bpp/bppuser/add/")
    adm.wait_for_load_state("networkidle")
    haslo = secrets.token_urlsafe(18)
    adm.fill("#id_username", "mwolodyjowski")
    adm.fill("#id_password1", haslo)
    adm.fill("#id_password2", haslo)
    mark(
        adm,
        [
            {"sel": "#id_username", "arrow": "right", "label": "1. login", "dy": -30},
            {
                "sel": "#id_password1",
                "arrow": "right",
                "label": "2. hasło tymczasowe",
                "dx": 380,
                "dy": -45,
            },
            {
                "sel": "#id_password2",
                "arrow": "right",
                "label": "3. to samo hasło",
                "dx": 380,
                "dy": -45,
            },
            {
                "sel": "input[name=_continue]",
                "arrow": "above",
                "label": "4. zapisz i kontynuuj",
                "dx": -150,
            },
        ],
    )
    shot(adm, out / "03-login-i-haslo.png", 0, VIEWPORT["height"])
    adm.click("input[name=_continue]")
    adm.wait_for_load_state("networkidle")
    adm.wait_for_selector("#id_first_name")

    # 4.-6. drugi krok: dane, uprawnienia, uczelnia (wysokie okno, żeby
    # przyklejony pasek zapisu nie zasłaniał pól)
    adm.set_viewport_size({"width": w, "height": 2800})
    adm.wait_for_timeout(500)
    adm.fill("#id_first_name", "Michał")
    adm.fill("#id_last_name", "Wołodyjowski")
    adm.fill("#id_email", "m.wolodyjowski@example.com")
    adm.check("#id_is_staff")
    adm.select_option("#id_groups_from", label="wprowadzanie danych")
    adm.click("#id_groups_add")
    adm.select_option(
        "select[name=accessible_uczelnie]",
        adm.locator("select[name=accessible_uczelnie] option").first.get_attribute(
            "value"
        ),
    )

    def kadr(nazwa, od, do, marks):
        adm.evaluate("document.getElementById('kb-overlay')?.remove()")
        # pole wyboru do środka etykiety: ramka obejmuje wtedy jedno i drugie
        adm.evaluate(
            """['is_active', 'is_staff'].forEach(n => document.querySelector(
            `label[for=id_${n}]`).prepend(document.getElementById(`id_${n}`)))"""
        )
        mark(adm, marks)
        a, b = page_box(adm, od), page_box(adm, do)
        y = max(0, a["y"] - 3)
        adm.screenshot(
            path=out / nazwa,
            clip={"x": 0, "y": y, "width": w, "height": b["y"] + b["height"] + 6 - y},
        )

    osobiste = open_fieldset(adm, "Informacje osobiste")
    kadr(
        "04-dane-osobowe.png",
        osobiste,
        osobiste,
        [
            {
                "sel": "#id_email",
                "arrow": "right",
                "label": "adres e-mail",
                "dy": -70,
                "dx": -20,
            }
        ],
    )
    kadr(
        "05-uprawnienia.png",
        open_fieldset(adm, "Uprawnienia"),
        "#id_groups_add_all",
        [
            {
                "sel": "label[for=id_is_staff]",
                "arrow": "right",
                "label": "1. dostęp do modułu redagowania",
                "dx": 390,
                "dy": -50,
            },
            {
                "sel": "#id_groups_to",
                "arrow": "right",
                "label": "2. grupy konta",
                "dx": -20,
            },
        ],
    )
    uczelnia = open_fieldset(adm, "Dostęp do uczelni")
    kadr(
        "06-dostep-do-uczelni.png",
        uczelnia,
        uczelnia,
        [
            {
                "sel": "select[name=accessible_uczelnie]",
                "arrow": "right",
                "label": "wskaż uczelnię",
            }
        ],
    )
    adm.evaluate("document.getElementById('kb-overlay')?.remove()")
    adm.set_viewport_size(VIEWPORT)
    adm.click("input[name=_save]")
    adm.wait_for_load_state("networkidle")

    # 7. gotowe konto na liście
    mark(
        adm,
        [{"sel": "#result_list tbody tr", "text": "mwolodyjowski"}],
    )
    shot(adm, out / "07-konto-na-liscie.png", 0, bottom_of(adm, "#result_list", 40))

    # 8. blokada konta: „Aktywny” odznaczone
    adm.goto(f"{base}/admin/bpp/bppuser/?q=charlamp")
    adm.wait_for_load_state("networkidle")
    adm.locator("#result_list a", has_text="charlamp").first.click()
    adm.wait_for_load_state("networkidle")
    adm.set_viewport_size({"width": w, "height": 2800})
    adm.wait_for_timeout(500)
    adm.uncheck("#id_is_active")
    kadr(
        "08-dezaktywacja.png",
        open_fieldset(adm, "Uprawnienia"),
        "#id_is_staff",
        [
            {
                "sel": "label[for=id_is_active]",
                "arrow": "right",
                "label": "odznacz „Aktywny” i zapisz",
                "dx": 390,
                "dy": -55,
            }
        ],
    )
    adm.context.close()
