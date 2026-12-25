"""Zrzuty ekranu: scenariusz „grupy-uprawnien”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_ADMIN, DEMO_USER_REDAKTOR
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import VIEWPORT, new_session
from playwright.sync_api import Page


def grupy_uprawnien(page: Page, base: str, out: Path) -> None:
    """docs/administrator/grupy-uprawnien.md: Administracja -> Użytkownicy, the group column and the "grupy" filter."""
    adm = new_session(page, base, DEMO_USER_ADMIN)
    # Tylko aktywne: konta techniczne są nieaktywne, a „system-user-<login>”
    # zawiera login osoby, która generowała dane.
    adm.goto(f"{base}/admin/bpp/bppuser/?is_active__exact=1")
    adm.wait_for_load_state("networkidle")
    w = VIEWPORT["width"]
    adm.evaluate(
        """(loginy) => { for (const tr of document.querySelectorAll('#result_list tbody tr'))
            for (const l of loginy)
              if (tr.querySelector('th, td.field-username').textContent.trim() === l)
                tr.id = 'kb-' + l; }""",
        [DEMO_USER_REDAKTOR, DEMO_USER_ADMIN],
    )

    # 1. the list: "Lista grup" column (the table is wider than the window)
    mark(
        adm,
        [
            {"sel": "th.column-lista_grup"},
            {"sel": "th.column-is_superuser"},
            {
                "sel": f"#kb-{DEMO_USER_REDAKTOR} td.field-lista_grup",
                "arrow": "below",
                "label": "grupy konta",
                "dx": -180,
                "dy": -20,
            },
            {
                "sel": f"#kb-{DEMO_USER_ADMIN} td.field-is_superuser",
                "arrow": "below",
                "label": "superużytkownik",
                "dx": -170,
                "dy": -20,
            },
        ],
    )
    tabela = page_box(adm, "#result_list")
    adm.evaluate("window.scrollTo(0, 0)")
    szer = max(w, tabela["x"] + tabela["width"] + 40)
    adm.screenshot(
        path=out / "01-lista-uzytkownikow.png",
        full_page=True,
        clip={
            "x": szer - w,
            "y": 0,
            "width": w,
            "height": bottom_of(adm, "#result_list", 140),
        },
    )

    # 2. filter panel, "grupy" expanded
    adm.reload()
    adm.wait_for_load_state("networkidle")
    adm.click("#filter-panel-toggle")
    adm.wait_for_timeout(800)
    adm.locator(".filter-title", has_text="grupy").click()
    adm.wait_for_timeout(800)
    mark(
        adm,
        [
            {
                "sel": ".filter-group",
                "text": "grupy",
                "arrow": "left",
                "label": "członkowie wybranej grupy",
                "dy": -60,
            },
        ],
    )
    adm.screenshot(
        path=out / "02-filtr-grupy.png",
        clip={"x": 0, "y": 0, "width": w, "height": VIEWPORT["height"]},
    )
    adm.context.close()
