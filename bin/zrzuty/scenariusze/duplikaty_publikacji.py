"""Zrzuty ekranu: scenariusz „duplikaty-publikacji”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_REDAKTOR, demo
from narzedzia.formularze import open_top_menu
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import close_cookie_banner, new_session
from playwright.sync_api import Page


def duplikaty_publikacji(page: Page, base: str, out: Path) -> None:
    """docs/redaktor/duplikaty-publikacji.md: the publication deduplicator (editor).

    Needs bin/zrzuty/dane/duplikaty-publikacji.py (re-run it before each run:
    it removes earlier scans) and a Celery worker (the scan runs in the
    background)."""
    red = new_session(page, base, DEMO_USER_REDAKTOR)
    red.on("dialog", lambda dialog: dialog.accept())  # data-confirm prompts
    dedup = f"{base}/deduplikator-publikacji/duplicate-publications/"

    # 1. "redagowanie" menu: deduplikator publikacji (box only, see duplikaty)
    li = open_top_menu(red, "fi-pencil")
    mark(
        red,
        [{"sel": f"{li} .menu-columns-wrapper a", "text": "deduplikator publikacji"}],
    )
    shot(
        red,
        out / "01-menu-operacje.png",
        0,
        bottom_of(red, f"{li} .menu-columns-wrapper"),
    )

    # 2. start screen: no scan yet, the scan form
    red.goto(dedup)
    red.wait_for_load_state("networkidle")
    red.mouse.move(5, 5)
    red.fill("#year_from", "2020")
    red.fill("#year_to", "2026")
    mark(
        red,
        [
            {
                "sel": "label[for=year_from]",
                "arrow": "below",
                "label": "1. zakres lat",
                "dx": 60,
                "dy": -75,
            },
            {"sel": "label[for=year_to]"},
            {
                "sel": ".deduplikator-publikacji__checkboxes-inline",
                "arrow": "above",
                "label": "2. czego nie porównywać (opcjonalnie)",
                "dx": 0,
                "dy": 50,
            },
            {
                "sel": "button[type=submit].primary",
                "arrow": "below",
                "label": "3. uruchom",
                "dx": -60,
                "dy": -20,
            },
        ],
    )
    shot(
        red,
        out / "02-ekran-startowy.png",
        0,
        bottom_of(red, ".callout.warning", 30),
    )

    # 3. start the scan and catch it in progress
    red.goto(dedup)
    red.wait_for_load_state("networkidle")
    red.fill("#year_from", "2020")
    red.fill("#year_to", "2026")
    red.click("button[type=submit].primary")
    red.wait_for_load_state("networkidle")
    for _ in range(20):
        if red.locator("#scan-progress-container").count():
            break
        red.wait_for_timeout(300)
        red.reload()
    if red.locator("#scan-progress-container").count():
        red.wait_for_function(
            "parseFloat(document.getElementById('scan-progress-bar').style.width) > 0",
            timeout=30000,
        )
        red.mouse.move(5, 5)
        mark(
            red,
            [
                {"sel": "#scan-progress-container form button"},
                {
                    "sel": "#scan-eta-content",
                    "arrow": "right",
                    "label": "postęp i czas do końca, odświeżają się same",
                    "dx": 40,
                    "dy": -10,
                },
            ],
        )
        shot(
            red,
            out / "03-skanowanie-w-toku.png",
            0,
            bottom_of(red, "#scan-progress-container form button", 12),
        )
    # the page reloads itself when the scan is done; don't rely on its timer
    # (throttled in a background browser context) - reload until the list shows
    for _ in range(60):
        if red.locator("table.deduplikator-publikacji__table").count():
            break
        red.wait_for_timeout(2000)
        red.goto(dedup)
        red.wait_for_load_state("networkidle")

    # 4. the results list
    red.goto(dedup)
    red.wait_for_load_state("networkidle")
    red.mouse.move(5, 5)
    mark(
        red,
        [
            {"sel": "thead th", "text": "Podobieństwo"},
            {"sel": "thead th", "text": "Powody"},
            {"sel": "tbody tr:first-child .deduplikator-publikacji__actions"},
        ],
    )
    pary = demo("duplikaty_publikacji")

    def poczatek(klucz: str) -> str:
        # long titles are cut ("…") in the list: match their first words
        return " ".join(pary[klucz]["tytul"].split()[:5])

    ostatni = page_box(red, "tbody tr", poczatek("artykul_rozdzial"))
    shot(red, out / "04-lista-wynikow.png", 0, ostatni["y"] + ostatni["height"] + 4)

    # 5. one pair compared: both records of the DOI pair, one above the other
    wiersz = red.locator("tbody tr", has_text=poczatek("artykul_doi")).first
    linki = wiersz.locator(".deduplikator-publikacji__pub-info a")
    adresy = [linki.nth(i).get_attribute("href") for i in range(2)]
    czesci = []
    for adres, opis in zip(adresy, ("oryginał", "potencjalny duplikat"), strict=True):
        rec = red.context.new_page()
        rec.goto(f"{base}{adres}")
        rec.wait_for_load_state("networkidle")
        close_cookie_banner(rec)
        rec.mouse.move(5, 5)
        autorzy = rec.locator(".praca-mono__authors-section .author-name").count()
        mark(
            rec,
            [
                {
                    "sel": ".praca-mono__authors-section",
                    "arrow": "below",
                    "label": f"{opis}: autorzy ({autorzy})",
                    "dx": -420,
                    "dy": -30,
                },
                {"sel": ".praca-mono__column--right > *:first-child"},
            ],
        )
        czesci.append(shot(rec, None, 0, 560))
        rec.close()
    stitch(red, czesci, out / "05-porownanie-pary.png", "drugi rekord z tej pary")

    # 6. decision: confirm the DOI pair -> message, the row is gone
    wiersz.locator("button[title='Potwierdź jako duplikat']").click()
    red.wait_for_load_state("networkidle")
    red.wait_for_selector("#messagesPlaceholder >> text=Duplikat potwierdzony")
    red.mouse.move(5, 5)
    mark(
        red,
        [
            {
                "sel": "#messagesPlaceholder .callout",
                "text": "Duplikat potwierdzony",
                "arrow": "below",
                "label": "para znika z listy",
                "dx": 60,
                "dy": 40,
            }
        ],
    )
    shot(red, out / "06-potwierdzony-duplikat.png", 0, 420)
