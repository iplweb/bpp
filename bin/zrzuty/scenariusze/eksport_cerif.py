"""Zrzuty ekranu: scenariusz „eksport-cerif”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_ADMIN
from narzedzia.formularze import fieldset_shot, otworz_uczelnie
from narzedzia.oznaczenia import mark
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page


def eksport_cerif(page: Page, base: str, out: Path) -> None:
    """docs/administrator/eksport-cerif.md: the CERIF/OpenAIRE section of the university."""
    adm = new_session(page, base, DEMO_USER_ADMIN)
    otworz_uczelnie(adm, base)
    mark(
        adm,
        [
            {
                "sel": "label[for=id_eksport_cerif_wlaczony]",
                "arrow": "right",
                "label": "1. główny przełącznik",
                "dx": 410,
                "dy": -40,
            },
            {
                "sel": "label[for=id_eksport_cerif_osoby]",
                "arrow": "right",
                "label": "2. dane osób (RODO)",
                "dx": 420,
                "dy": -40,
            },
            {
                "sel": "#id_ror_id",
                "arrow": "right",
                "label": "3. ROR uczelni",
                "dx": -100,
                "dy": -40,
            },
        ],
    )
    fieldset_shot(
        adm, out / "01-sekcja-cerif.png", "Eksport CERIF / OpenAIRE (/cerif-oai/)"
    )
    adm.context.close()
