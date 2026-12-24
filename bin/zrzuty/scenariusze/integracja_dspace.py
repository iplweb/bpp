"""Zrzuty ekranu: scenariusz „integracja-dspace”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_ADMIN
from narzedzia.formularze import fieldset_shot, otworz_uczelnie, select2
from narzedzia.kadry import shot
from narzedzia.oznaczenia import bottom_of, mark
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page


def integracja_dspace(page: Page, base: str, out: Path) -> None:
    """docs/administrator/integracja-dspace.md: the "DSpace" section of the university, adding a collection mapping."""
    adm = new_session(page, base, DEMO_USER_ADMIN)

    # 1. Uczelnia form, "DSpace" section
    otworz_uczelnie(adm, base)
    mark(
        adm,
        [
            {
                "sel": "label[for=id_dspace_aktywny]",
                "arrow": "right",
                "label": "1. włącz eksport",
                "dx": 350,
                "dy": -40,
            },
            {
                "sel": "#id_dspace_api_endpoint",
                "arrow": "right",
                "label": "2. adres i konto API",
                "dx": -100,
            },
            {"sel": "#id_dspace_api_username"},
            {"sel": "#id_dspace_api_password"},
        ],
    )
    fieldset_shot(
        adm, out / "01-sekcja-dspace.png", "Repozytorium DSpace (eksport i linki)"
    )

    # 2. "Dodaj mapowanie DSpace": no DSpace behind the demo, so the live
    # collection list fails and the field stays a plain UUID input.
    adm.goto(f"{base}/admin/dspace_api/mapowanie_dspace/add/")
    adm.wait_for_load_state("networkidle")
    status = ".dspace-collection-picker-status"
    adm.wait_for_function(
        "s => { const e = document.querySelector(s);"
        " return e && e.textContent && !e.textContent.startsWith('Pobieranie'); }",
        arg=status,
        timeout=30000,
    )
    select2(adm, "#id_charakter_formalny", "Artykuł w czasopismie")
    adm.fill("#id_collection_uuid", "8f0c1a2b-3c4d-4e5f-8a9b-0c1d2e3f4a5b")
    mark(
        adm,
        [
            {
                "sel": "#id_charakter_formalny + .select2",
                "arrow": "right",
                "label": "1. charakter formalny",
                "dx": -100,
            },
            {
                "sel": "#id_collection_uuid",
                "arrow": "below",
                "label": "2. UUID kolekcji — wpisany ręcznie",
                "dx": 120,
                "dy": -10,
            },
            {
                "sel": ".dspace-collection-picker-status",
            },
        ],
    )
    shot(adm, out / "02-mapowanie-dodaj.png", 0, bottom_of(adm, "form fieldset", 90))
    adm.context.close()
