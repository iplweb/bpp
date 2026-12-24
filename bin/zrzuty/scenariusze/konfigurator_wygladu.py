"""Zrzuty ekranu: scenariusz „konfigurator-wygladu”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_ADMIN
from narzedzia.formularze import open_admin_menu, open_top_menu, otworz_uczelnie
from narzedzia.kadry import shot
from narzedzia.konfigurator import (
    KONF_CZCIONKA,
    KONF_GLOWNY,
    KONF_PASEK,
    KONF_ZA_JASNY,
    KONFIGURATOR,
    konf_czekaj,
    konf_krok,
    konf_otworz,
    konf_paleta,
    konf_panel,
    konf_podglady_na_gore,
    konf_pole,
    konf_przewin,
    konf_ramki,
    konf_ustaw_kolor,
    konf_wybierz,
)
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import VIEWPORT, close_cookie_banner, new_session
from playwright.sync_api import Page

from scenariusze.konfigurator_okolicznosci import konf_okolicznosci


def konfigurator_wygladu(page: Page, base: str, out: Path) -> None:
    """docs/administrator/konfigurator-wygladu.md + KB 'Jak zmienić wygląd i kolorystykę systemu'.

    Superuser zagloba (bin/zrzuty/dane/panel-uczelnia.py): "Zastosuj dla
    wszystkich" is for superusers only. The scenario applies the example
    theme twice and at the end restores the theme from before the
    configurator ("Wróć do motywu sprzed konfiguratora"), so the demo DB
    keeps its look for the other scenarios. The history shot expects an
    empty history (fresh demo DB); after earlier runs clear it first:
    `MotywWersja.objects.all().delete()` in `manage.py shell`.
    """
    w = VIEWPORT["width"]
    adm = new_session(page, base, DEMO_USER_ADMIN)

    # 1. where: menu "redagowanie" on the site
    li = open_top_menu(adm, "fi-pencil")
    mark(
        adm,
        [
            {
                "sel": f"{li} a[href='{KONFIGURATOR}']",
                "arrow": "left",
                "label": "Konfigurator wyglądu",
                "dx": -40,
                "dy": 30,
            }
        ],
    )
    # two-column menu: a wrapper with lists, not a single <ul>
    dol = bottom_of(adm, f"{li} > .menu-columns-wrapper", 30)
    shot(adm, out / "01-menu-redagowanie.png", 0, dol)

    # 2. where: editing module, "WWW"
    adm.goto(f"{base}/admin/")
    adm.wait_for_load_state("networkidle")
    li = open_admin_menu(adm, "menu-icon-web")
    mark(
        adm,
        [
            {
                "sel": f"{li} a[href='{KONFIGURATOR}']",
                "arrow": "right",
                "label": "WWW → Konfigurator wyglądu",
                "dx": 40,
                "dy": 0,
            }
        ],
    )
    shot(adm, out / "02-redagowanie-www.png", 0, bottom_of(adm, f"{li} > ul", 60))

    # 3. where: university -> "Motyw kolorystyczny"
    otworz_uczelnie(adm, base)
    mark(
        adm,
        [
            {
                "sel": ".form-row.theme_name",
                "arrow": "below",
                "label": "lista motywów + link do konfiguratora",
                "dx": 120,
                "dy": -30,
            }
        ],
    )
    box = page_box(adm, ".form-row.theme_name")
    shot(adm, out / "03-uczelnia-motyw.png", box["y"] - 60, box["height"] + 200)

    # 4. overview: actions, wizard steps, option search, ready-made themes
    konf_otworz(adm, base)
    konf_ramki(adm)
    konf_krok(adm, "start")
    mark(
        adm,
        [
            {
                "sel": ".akcje .przyciski",
                "arrow": "right",
                "label": "1. zastosuj / zapisz / testuj",
                "dx": 40,
                "dy": 70,
            },
            {
                # the grid with the steps; nav.kroki has no box (display: contents)
                "sel": ".nawigacja",
                "arrow": "right",
                "label": "2. kroki kreatora",
                "dx": 40,
                "dy": 70,
            },
            {
                "sel": "#szukaj-opcji",
                "arrow": "right",
                "label": "3. szukaj opcji",
                "dx": 40,
                "dy": 95,
            },
            {
                "sel": "#kafelki-motywow",
                "arrow": "right",
                "label": "4. gotowe motywy — kliknij, by wczytać",
                "dx": 40,
                "dy": -60,
            },
        ],
    )
    adm.screenshot(path=out / "04-panel-ustawien.png")
    mark(
        adm,
        [
            {
                "sel": ".zakladki[aria-label='Rodzaj ekranu']",
                "arrow": "below",
                "label": "komputer / telefon / tablet",
                "dx": -60,
                "dy": 60,
            },
            {
                "sel": ".zakladki[aria-label='Kto ogląda stronę']",
                "arrow": "below",
                "label": "anonim / zalogowany",
                "dx": 40,
                "dy": 150,
            },
            {
                "sel": ".zakladki[aria-label='Ile stron w podglądzie']",
                "arrow": "below",
                "label": "ile stron naraz",
                "dx": 120,
                "dy": 60,
            },
            {"sel": ".zakladki[aria-label='Wersja kolorystyczna w podglądzie']"},
            {"sel": "#inspektor"},
        ],
    )
    adm.screenshot(path=out / "05-podglady.png")

    # 5. colours + readability check: too light main colour; the preview is
    # blurred under a red card that says what to fix
    konf_krok(adm, "kolory")
    konf_ustaw_kolor(adm, "kolor_glowny", KONF_ZA_JASNY)
    adm.wait_for_selector("#blad-kolor_glowny button")
    adm.wait_for_selector("#bledy-podgladu:not([hidden]) .popraw")
    adm.evaluate(
        "(sel) => document.querySelector(sel).scrollIntoView({block: 'center'})",
        konf_pole("kolor_glowny"),
    )
    mark(
        adm,
        [
            {
                "sel": "#blad-kolor_glowny button",
                "arrow": "right",
                "label": "jeden klik",
                "dx": 20,
                "dy": -60,
            },
            {"sel": "#bledy-podgladu"},
        ],
    )
    adm.screenshot(path=out / "06-czytelnosc.png")
    adm.click("#blad-kolor_glowny button")
    konf_czekaj(adm)

    # 6. example: navy menu bar, main colour, Montserrat, automatic mode
    konf_ustaw_kolor(adm, "kolor_naglowka", KONF_PASEK)
    konf_ustaw_kolor(adm, "kolor_glowny", KONF_GLOWNY)
    konf_czekaj(adm)
    konf_krok(adm, "kolory")
    mark(
        adm,
        [
            {
                "sel": konf_pole("kolor_naglowka") + " .kolor",
                "arrow": "right",
                "label": "wpisz kod koloru",
                "dx": 60,
                "dy": -80,
            },
            {
                "sel": konf_pole("kolor_glowny") + " .reset-pola",
                "arrow": "right",
                "label": "przywróć domyślny",
                "dx": 0,
                "dy": 30,
            },
        ],
    )
    konf_panel(adm, out / "07-kolory.png")

    konf_krok(adm, "czcionki", "Nagłówki i źródło czcionek")
    adm.select_option(konf_pole("czcionka") + " select", KONF_CZCIONKA)
    konf_czekaj(adm)
    konf_przewin(adm, "czcionka")
    mark(
        adm,
        [
            {"sel": konf_pole("czcionka") + " select"},
            {
                "sel": konf_pole("zrodlo_czcionek") + " .wybor",
                "arrow": "right",
                "label": "zgodnie z RODO",
                "dx": 0,
                "dy": 0,
            },
        ],
    )
    konf_panel(adm, out / "08-czcionka.png")

    # 7. inspector: click the menu bar in the first preview
    konf_krok(adm, "start")
    adm.click("#inspektor")
    ramka = adm.frame_locator("#siatka iframe").first
    # a synthetic click on the bar itself: a real mouse click would hover a
    # menu item and leave its dropdown open on the screenshot
    ramka.locator(".top-bar").first.dispatch_event("click")
    adm.mouse.move(150, 780)  # away from the previews: no hovered dropdowns
    adm.wait_for_timeout(1500)  # dropdown close animation
    mark(
        adm,
        [
            {"sel": "#inspektor"},
            {"sel": ".pole.inspektor"},
            {
                "sel": "#status",
                "arrow": "below",
                "label": "co ustawia kliknięty element",
                "dx": -120,
                "dy": 60,
            },
        ],
    )
    adm.screenshot(path=out / "09-inspektor.png")
    adm.click("#inspektor")

    # 7a. homepage tiles: gradient, light under the cursor, glow
    konf_krok(adm, "ksztalt", "Kafle na stronie głównej")
    # a different style first, so the preview rebuilds even when the tiles
    # already had these options (rerun on the same demo database)
    konf_wybierz(adm, "kafle_styl", "wypelnione")
    konf_czekaj(adm)
    konf_wybierz(adm, "kafle_styl", "gradient")
    konf_wybierz(adm, "kafle_efekt", "swiatlo")
    konf_wybierz(adm, "kafle_cien", "blask")
    konf_czekaj(adm)
    konf_ramki(adm)
    # the tiles sit below the fold of the home page preview; the mouse over
    # a tile shows the light under the cursor
    kafel = adm.frame_locator("#siatka iframe").first.locator(".browse-tile").nth(1)
    kafel.evaluate("e => e.scrollIntoView({block: 'center'})")
    adm.wait_for_timeout(500)
    box = kafel.bounding_box()
    adm.mouse.move(box["x"] + box["width"] * 0.3, box["y"] + box["height"] * 0.3)
    adm.wait_for_timeout(800)
    konf_przewin(adm, "kafle_efekt")
    mark(
        adm,
        [
            {"sel": konf_pole("kafle_efekt") + " .wybor"},
            {
                "sel": konf_pole("kafle_cien") + " .wybor",
                "arrow": "right",
                "label": "blask wokół kafli",
                "dx": 60,
                "dy": -90,
            },
        ],
    )
    adm.screenshot(path=out / "15-kafle.png")
    konf_paleta(out / "15-kafle.png")

    # 8. phone previews
    adm.click("[data-zakladka='telefon']")
    konf_ramki(adm)
    konf_podglady_na_gore(adm)
    mark(
        adm,
        [
            {
                "sel": "[data-zakladka='telefon']",
                "arrow": "below",
                "label": "podgląd na telefonie",
                "dx": 0,
                "dy": 30,
            }
        ],
    )
    adm.screenshot(
        path=out / "10-telefon.png",
        clip={"x": 380, "y": 0, "width": w - 380, "height": VIEWPORT["height"]},
    )
    adm.click("[data-zakladka='komputer']")
    adm.wait_for_timeout(3000)  # frames below the fold load lazily

    konf_okolicznosci(adm, base, out)

    # 9. try on (only me): opens the site in a new tab with a banner
    with adm.context.expect_page() as nowa:
        adm.click("#przymierz")
    proba = nowa.value
    # the tab opens as about:blank and navigates once the server has built the CSS
    proba.wait_for_selector("text=Przymierzasz motyw", timeout=120000)
    proba.wait_for_load_state("networkidle")
    close_cookie_banner(proba)
    mark(
        proba,
        [
            {
                "sel": "div[role=status]:has(> a[href*='konfigurator']) > span",
                "arrow": "below",
                "label": "widzisz go tylko Ty",
                "dx": 200,
                "dy": 20,
            },
        ],
    )
    shot(proba, out / "11-przymiarka.png", 0, 420)
    proba.locator("button", has_text="Zakończ przymiarkę").click()
    proba.close()

    # 10. apply for everyone (twice: the history needs two entries)
    adm.on("dialog", lambda d: d.accept())
    adm.bring_to_front()
    adm.click("#zastosuj")
    adm.wait_for_function(
        "document.getElementById('status').textContent.startsWith('Zastosowano')",
        timeout=120000,
    )
    konf_krok(adm, "start")
    mark(
        adm,
        [
            {"sel": "#zastosuj"},
            {"sel": "#status", "arrow": "right", "label": "gotowe", "dx": 30, "dy": 40},
        ],
    )
    konf_panel(adm, out / "12-zastosowano.png", 0, 420)

    # the site after applying: light/dark pill in the menu bar
    strona = new_session(page, base, None)
    pigulka = ".top-bar .bpp-pigulka"
    strona.wait_for_selector(pigulka, state="visible")
    strona.wait_for_timeout(2000)  # the search box under the bar fades in
    mark(
        strona,
        [
            {
                # the pill sits at the right edge of the bar: label left of it,
                # in the empty middle of the bar (below: tips bar and heading)
                "sel": pigulka,
                "arrow": "left",
                "label": "wybór odwiedzającego",
                "dx": -30,
                "dy": -45,
            }
        ],
    )
    shot(strona, out / "13-strona-po-zmianie.png", 0, 520)
    strona.context.close()

    # second apply (a different main colour), then the history
    konf_krok(adm, "kolory")
    konf_ustaw_kolor(adm, "kolor_glowny", "#1d5f8a")
    konf_czekaj(adm)
    adm.click("#zastosuj")
    adm.wait_for_function(
        "document.getElementById('status').textContent.startsWith('Zastosowano')",
        timeout=120000,
    )
    # reopen: the list and "Wróć do motywu sprzed konfiguratora" as on arrival
    konf_otworz(adm, base)
    konf_krok(adm, "start", "historia")
    mark(
        adm,
        [
            {
                "sel": "#historia-lista li:nth-child(2) button",
                "arrow": "right",
                "label": "wczytaj poprzednią",
                "dx": 40,
                "dy": -110,
            },
            {"sel": "#przywroc-sprzed"},
        ],
    )
    konf_panel(adm, out / "14-historia.png")

    # back to the demo look: the theme from before the configurator
    adm.click("#przywroc-sprzed")
    adm.wait_for_function(
        "document.getElementById('status').textContent.startsWith('Przywrócono')",
        timeout=60000,
    )
    adm.context.close()
