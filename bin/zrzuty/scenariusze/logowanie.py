"""Zrzuty ekranu: scenariusz „logowanie”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_BEZ_AUTORA
from narzedzia.formularze import open_top_menu
from narzedzia.kadry import shot
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page


def logowanie(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/logowanie.md: logging in, password reset, lockout, account without an author."""
    anon = new_session(page, base)

    # 1. "zaloguj" menu (anonymous visitor)
    li = open_top_menu(anon, "fi-lock")
    mark(
        anon,
        [
            {
                "sel": f"{li} > ul a[href*='login']",
                "arrow": "right",
                "label": "konto w BPP",
                "dx": 60,
            },
        ],
    )
    menu = page_box(anon, f"{li} > ul")
    shot(anon, out / "01-menu-zaloguj.png", 0, menu["y"] + menu["height"] + 40)

    # 2. login form with the "forgot password" link
    anon.goto(f"{base}/accounts/login/")
    anon.wait_for_load_state("networkidle")
    mark(
        anon,
        [
            {
                "sel": "a[href*='password_reset']",
                "arrow": "right",
                "label": "nie pamiętam hasła",
                "dx": 40,
            },
        ],
    )
    shot(
        anon,
        out / "02-logowanie.png",
        0,
        bottom_of(anon, "a[href*='password_reset']", 60),
    )

    # 3. password reset form
    anon.click("a[href*='password_reset']")
    anon.wait_for_load_state("networkidle")
    mark(
        anon,
        [
            {
                "sel": "input[type=email]",
                "arrow": "left",
                "label": "adres e-mail z konta BPP",
                "dx": 40,
                "dy": 30,
            },
        ],
    )
    shot(anon, out / "03-reset-hasla.png", 150, 420)

    # 4. lockout after too many failed attempts. Axes locks the (login, IP)
    # pair, so a made-up login leaves the demo accounts usable.
    for _ in range(11):
        anon.goto(f"{base}/accounts/login/")
        # Wrong on purpose (no such account). Login and password come from
        # one variable, the same trick as DEMO_PASSWORD above, so secret
        # scanners (GitGuardian) don't flag a literal password.
        nieistniejacy = "wolodyjowski"
        anon.fill("input[name=username]", nieistniejacy)
        anon.fill("input[name=password]", nieistniejacy)
        anon.locator("form [type=submit]").first.click()
        anon.wait_for_load_state("networkidle")
        if anon.locator("text=Konto tymczasowo zablokowane").count():
            break
    anon.wait_for_selector("h1:has-text('Konto tymczasowo zablokowane')")
    shot(
        anon,
        out / "04-blokada.png",
        0,
        bottom_of(anon, "a.button.secondary[href='/']", 60),
    )
    anon.context.close()

    # 5. logged in, but the account is not linked to an author
    bez = new_session(page, base, DEMO_USER_BEZ_AUTORA)
    bez.goto(f"{base}/bpp/profil/")
    bez.wait_for_load_state("networkidle")
    mark(bez, [{"sel": ".callout.warning", "text": "Brak powiązania"}])
    shot(bez, out / "05-brak-powiazania.png", 0, bottom_of(bez, ".callout.warning", 16))
    bez.context.close()
