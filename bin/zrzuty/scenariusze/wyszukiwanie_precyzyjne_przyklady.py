"""Zrzuty ekranu: scenariusz „wyszukiwanie-precyzyjne-przyklady”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.multiseek import (
    MS_AUTOR,
    ms_dodaj,
    ms_formularz_shot,
    ms_jednostka,
    ms_odstep,
    ms_podglad,
    ms_razem,
    ms_reset,
    ms_warunek,
    ms_wspolautor,
)
from narzedzia.oznaczenia import mark
from playwright.sync_api import Page


def wyszukiwanie_precyzyjne_przyklady(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/wyszukiwanie-precyzyjne-przyklady.md: worked queries."""
    # 1. two co-authors: "równe" + "równe+wspólne"
    ms_reset(page, base)
    ms_warunek(page, 0, "Nazwisko i imię", "równe", MS_AUTOR, szukaj="Billewicz Ale")
    ms_dodaj(page)
    ms_warunek(
        page,
        1,
        "Nazwisko i imię",
        "równe+wspólne",
        *ms_wspolautor(),
    )
    ms_podglad(page)
    print("  współautorzy:", ms_razem(page))
    ms_odstep(page, 110)
    mark(
        page,
        [
            {
                "sel": "#field-1 select.multiseek-op",
                "arrow": "below",
                "label": "równe+wspólne",
                "dx": 80,
                "dy": 10,
            }
        ],
    )
    ms_formularz_shot(page, out / "01-dwoch-wspolautorow.png", z_podgladem=True)

    # 2. a unit without conference abstracts: "i nie"
    ms_reset(page, base)
    ms_warunek(page, 0, "Jednostka", "równa", *ms_jednostka())
    ms_dodaj(page)
    ms_warunek(page, 1, "Typ rekordu", "równy", "streszczenia", spojnik="i nie")
    ms_podglad(page)
    print("  bez streszczeń:", ms_razem(page))
    ms_odstep(page, 110)
    mark(
        page,
        [
            {
                "sel": "#field-1 select.multiseek-prev-op",
                "arrow": "below",
                "label": "i nie",
                "dx": 250,
                "dy": 10,
            }
        ],
    )
    ms_formularz_shot(page, out / "02-bez-streszczen.png", z_podgladem=True)

    # 3. works without a DOI (logged-in field)
    ms_reset(page, base)
    ms_warunek(page, 0, "DOI", "nie zaczyna się od", "10.")
    ms_podglad(page)
    print("  bez DOI:", ms_razem(page))
    ms_odstep(page, 110)
    mark(
        page,
        [
            {
                "sel": "#field-0 select.multiseek-op",
                "arrow": "below",
                "label": "nie zaczyna się od „10.”",
                "dx": 80,
                "dy": 0,
            }
        ],
    )
    ms_formularz_shot(page, out / "03-bez-doi.png", z_podgladem=True)
