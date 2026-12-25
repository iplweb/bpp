"""Zrzuty ekranu: scenariusz „zgloszenie-publikacji”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.kadry import shot
from narzedzia.oznaczenia import bottom_of, mark
from playwright.sync_api import Page


def zgloszenie_publikacji(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/zgloszenie-publikacji.md: the "Zgłoś publikację" wizard, end to end."""
    nastepny = ".wizard-nav button:not([name=wizard_goto_step])"

    # 1. the only entry point: the big button on the home page
    page.goto(f"{base}/")
    page.wait_for_load_state("networkidle")
    mark(
        page,
        [
            {
                "sel": "a.main-page-button-primary",
                "arrow": "below",
                "label": "zgłoś nową publikację",
                "dx": -200,
                "dy": -55,
            }
        ],
    )
    shot(page, out / "01-strona-glowna.png", 0, 560)

    # 2. step "Rodzaj": a click on a tile moves on by itself
    page.goto(f"{base}/zglos_publikacje/nowe_zgloszenie/")
    page.wait_for_load_state("networkidle")
    mark(
        page,
        [
            {
                "sel": "label.tile-card[data-value=ARTYKUL]",
                "arrow": "above",
                "label": "kliknij rodzaj",
                "dx": 300,
                "dy": 40,
            }
        ],
    )
    shot(page, out / "02-rodzaj.png", 0, bottom_of(page, "#form-container"))
    page.click("label.tile-card[data-value=ARTYKUL]")
    page.wait_for_load_state("networkidle")

    # 3. step "Dostęp"
    mark(
        page,
        [
            {
                "sel": "label.tile-card[data-value=OTWARTY]",
                "arrow": "right",
                "label": "jest w internecie — podasz link lub DOI",
                "dx": -560,
                "dy": -40,
            },
            {
                "sel": "label.tile-card[data-value=OGRANICZONY]",
                "arrow": "right",
                "label": "nie ma — dołączysz PDF",
                "dx": -400,
                "dy": -40,
            },
        ],
    )
    shot(page, out / "03-dostep.png", 0, bottom_of(page, "#form-container"))
    page.click("label.tile-card[data-value=OTWARTY]")
    page.wait_for_load_state("networkidle")

    # 4. step "Dane"
    page.fill(
        "[name='2-tytul_oryginalny']",
        "Wpływ pory roku na skuteczność podjazdu tatarskiego",
    )
    page.fill("[name='2-rok']", "2024")
    page.fill("[name='2-strona_www']", "10.1234/laudana.2024.017")
    mark(
        page,
        [
            {
                "sel": "[name='2-strona_www']",
                "arrow": "above",
                "label": "adres strony albo sam DOI",
                "dx": 250,
                "dy": 102,
            },
            {
                "sel": nastepny,
                "arrow": "left",
                "label": "dalej",
                "dx": 0,
                "dy": -30,
            },
        ],
    )
    shot(page, out / "04-dane.png", 0, bottom_of(page, ".wizard-nav"))
    page.click(nastepny)
    page.wait_for_load_state("networkidle")

    # 5. step "Autorzy": the unit fills itself in once the author is picked
    def wybierz(pole: str, szukaj: str) -> None:
        page.locator(f"select[name='3-0-{pole}'] + .select2 .select2-selection").click()
        # Type into the search box only once it exists - typing right after
        # the click loses the first letters ("Aleksandra" -> "leksandra").
        page.locator(".select2-container--open .select2-search__field").fill(szukaj)
        page.locator(".select2-results__option", has_text=szukaj).first.click()
        page.wait_for_timeout(500)

    wybierz("autor", "Billewicz Aleksandra")
    # The list holds only the author's disciplines for that year; take the first.
    page.locator(
        "select[name='3-0-dyscyplina_naukowa'] + .select2 .select2-selection"
    ).click()
    page.locator(".select2-results__option:not(.loading-results)").first.click()
    page.wait_for_timeout(500)
    page.mouse.move(5, 5)
    mark(
        page,
        [
            {
                "sel": "select[name='3-0-autor'] + .select2",
                "arrow": "above",
                "label": "wpisz nazwisko i wybierz z listy",
                "dx": 120,
                "dy": 60,
            },
            {
                "sel": "#dodaj-autora-z-bazy",
                "arrow": "right",
                "label": "kolejni współautorzy z uczelni",
                "dx": 40,
            },
        ],
    )
    shot(page, out / "05-autorzy.png", 0, bottom_of(page, ".wizard-nav"))
    page.click(nastepny)
    page.wait_for_load_state("networkidle")

    # 6. step "Płatności" (only for some kinds): "Publikacja bezkosztowa" must be answered
    page.select_option("[name='4-opl_pub_cost_free']", label="Tak")
    mark(
        page,
        [
            {
                "sel": "[name='4-opl_pub_cost_free']",
                "arrow": "right",
                "label": "wymagane: Tak albo Nie",
                "dx": -330,
                "dy": -95,
            },
            {
                "sel": nastepny,
                "arrow": "above",
                "label": "Zakończ i wyślij",
                "dx": -200,
                "dy": 40,
            },
        ],
    )
    shot(page, out / "06-platnosci.png", 0, bottom_of(page, ".wizard-nav"))
    page.click(nastepny)
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("text=Dziękujemy!")

    # 7. confirmation
    shot(page, out / "07-sukces.png", 0, bottom_of(page, "a.submit.button", 40))
