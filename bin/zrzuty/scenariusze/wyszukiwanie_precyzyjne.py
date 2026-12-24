"""Zrzuty ekranu: scenariusz „wyszukiwanie-precyzyjne”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import demo
from narzedzia.kadry import shot
from narzedzia.multiseek import (
    MS_AUTOR,
    ms_dodaj,
    ms_formularz_shot,
    ms_odstep,
    ms_podglad,
    ms_reset,
    ms_warunek,
)
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page


def wyszukiwanie_precyzyjne(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/wyszukiwanie-precyzyjne.md: the multiseek form, basics."""
    anon = new_session(page, base)

    # 1. one condition: field, operator, value
    ms_reset(anon, base)
    ms_warunek(anon, 0, "Nazwisko i imię", "równe", MS_AUTOR, szukaj="Billewicz Ale")
    ms_odstep(anon)
    mark(
        anon,
        [
            {
                "sel": "#field-0 select.multiseek-type",
                "arrow": "below",
                "label": "1. pole",
                "dx": -40,
                "dy": 30,
            },
            {
                "sel": "#field-0 select.multiseek-op",
                "arrow": "below",
                "label": "2. operator",
                "dx": -20,
                "dy": 30,
            },
            {
                "sel": "#field-0 .select2-container",
                "arrow": "below",
                "label": "3. wartość",
                "dx": -150,
                "dy": 30,
            },
            {
                "sel": "#field-0 #close-button",
                "arrow": "below",
                "label": "usuń warunek",
                "dx": -260,
                "dy": 30,
            },
        ],
    )
    ms_formularz_shot(anon, out / "01-warunek.png", pod=130)

    # 2. "i" between conditions, a frame with "lub" inside
    anon.evaluate("document.getElementById('kb-overlay')?.remove()")
    ms_odstep(anon, 0)
    ms_dodaj(anon, ramka=True)
    ms_warunek(anon, 1, "Charakter formalny ogólny", "równy", "książka")
    ms_dodaj(anon, frame=1)
    ms_warunek(anon, 2, "Charakter formalny ogólny", "równy", "rozdział", spojnik="lub")
    # empty bands above the frame and below the form, for the labels
    ms_odstep(anon, 90)
    anon.evaluate("document.getElementById('frame-1').style.marginTop = '80px'")
    przyciski = "#frame-0 > fieldset > .button-group > "
    # the outer button group spans the whole row; shrink it to the two buttons
    anon.evaluate(
        "sel => { document.querySelector(sel).style.display = 'inline-flex' }",
        przyciski[:-3],
    )
    mark(
        anon,
        [
            {
                "sel": "#frame-1 select.multiseek-prev-op",
                "arrow": "above",
                "label": "1. spójnik i/lub/i nie",
                "dx": 40,
                "dy": 45,
            },
            {"sel": "#field-2 select.multiseek-prev-op"},
            {
                "sel": "#frame-1 > fieldset",
                "arrow": "above",
                "label": "2. ramka = warunki w nawiasie",
                "dx": 60,
                "dy": 45,
            },
            {
                "sel": przyciski[:-3],
                "arrow": "right",
                "label": "3. Dodaj pole / Dodaj ramkę",
                "dx": -40,
                "dy": 30,
            },
        ],
    )
    ms_formularz_shot(anon, out / "02-spojniki-ramka.png", pod=75)
    anon.evaluate("document.getElementById('kb-overlay')?.remove()")
    anon.evaluate("document.getElementById('frame-1').style.marginTop = ''")
    ms_odstep(anon, 0)

    # 3. report type, sorting, the buttons and the live preview
    ms_podglad(anon)
    ms_odstep(anon, 150)
    mark(
        anon,
        [
            {"sel": "#if"},  # first: the labels go over its frame
            {
                "sel": "#id_report_type",
                "arrow": "above",
                "label": "raport",
                "dx": -30,
                "dy": -30,
            },
            {
                "sel": "#id_ordering_0",
                "arrow": "above",
                "label": "sortowanie",
                "dx": 40,
                "dy": -30,
            },
            {
                # right of it: the empty middle of the buttons row
                "sel": "#resetFormButton",
                "arrow": "right",
                "label": "wyczyść formularz",
                "dx": 40,
                "dy": -40,
            },
            {
                # right of the "Rezultat wyszukiwania" heading, not over it
                "sel": "#multiseek-szukaj",
                "arrow": "below",
                "label": "pełna strona wyników",
                "dx": 330,
                "dy": -18,
            },
            {
                "sel": "#sendQueryButton",
                "arrow": "below",
                "label": "podgląd poniżej",
                "dx": 330,
                "dy": -82,
            },
        ],
    )
    top = bottom_of(anon, "#frame-0", 0) - 150
    frame = page_box(anon, "#if")
    shot(anon, out / "03-raport-przyciski.png", top, frame["y"] + 330 - top)
    anon.context.close()

    # 4. the form opened from the author page "Szukaj publikacji" button
    page.goto(base + demo("olenka", "url"))
    page.wait_for_load_state("networkidle")
    for rok in ("2023", "2024"):
        page.locator(f"label.autor-page__chip:has(input[value='{rok}'])").click()
    page.click("button.autor-page__search-btn")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)
    ms_odstep(page)
    mark(
        page,
        [
            {
                "sel": "#frame-0 fieldset",
                "arrow": "below",
                "label": "warunki wpisane ze strony autora",
                "dx": 100,
                "dy": 0,
            }
        ],
    )
    ms_formularz_shot(page, out / "04-formularz-ze-strony-autora.png", pod=130)
