"""Zrzuty ekranu: scenariusz „api-index”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.adres_publiczny import PUBLIC_BPP, api_session, close_api_session
from narzedzia.dane_demo import DEMO_USER_RAPORTY
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import bottom_of, mark, page_box
from playwright.sync_api import Page


def api_index(page: Page, base: str, out: Path) -> None:
    """docs/api/index.md: the browsable /api/v1/ root and the slot report over the API."""
    # 1. anonymous visitor: the API root, with the format menu open
    anon = api_session(page, base)
    anon.goto(f"{PUBLIC_BPP}/api/v1/")
    anon.wait_for_load_state("networkidle")
    # Bootstrap opens the format menu to the right, past the page edge
    anon.evaluate(
        "document.querySelector('.format-selection .dropdown-menu')"
        ".classList.add('dropdown-menu-right')"
    )
    anon.locator(".format-selection .dropdown-toggle").first.click()
    anon.wait_for_selector(".format-selection .dropdown-menu", state="visible")
    anon.mouse.move(5, 790)  # no tooltip over the open menu
    anon.wait_for_timeout(600)
    mark(
        anon,
        [
            {
                "sel": '.response-info a[href$="/api/v1/autor/"]',
                "arrow": "right",
                "label": "1. kliknij adres, aby obejrzeć dane",
                "dx": 100,
            },
            {
                "sel": ".format-selection .dropdown-menu a[href*='format=json']",
                "arrow": "left",
                "label": "2. te same dane jako JSON",
                "dy": 40,
            },
        ],
    )
    shot(
        anon,
        out / "01-strona-glowna-api.png",
        0,
        bottom_of(anon, '.response-info a[href$="/api/v1/uczelnia/"]', 40),
    )
    close_api_session(anon)

    # 2. slot report: the form at the bottom of the list (group "generowanie raportów")
    rap = api_session(page, base, DEMO_USER_RAPORTY)
    rap.goto(f"{PUBLIC_BPP}/api/v1/raport_slotow_uczelnia/")
    rap.wait_for_load_state("networkidle")
    form = "#post-object-form"
    rap.fill(f"{form} input[name=od_roku]", "2022")
    rap.fill(f"{form} input[name=do_roku]", "2025")
    rap.fill(f"{form} input[name=slot]", "1")
    mark(
        rap,
        [
            {
                "sel": f"{form} input[name=od_roku]",
                "arrow": "below",
                "label": "1. parametry raportu",
                "dx": 150,
                "dy": 20,
            },
            {
                "sel": f"{form} button",
                "arrow": "left",
                "label": "2. utwórz raport",
                "dy": -60,
            },
        ],
    )
    title = bottom_of(rap, ".page-header")
    top = shot(rap, None, 0, title + 10)
    box = page_box(rap, ".nav-tabs")
    bottom = shot(rap, None, box["y"] - 20, bottom_of(rap, form) - box["y"] + 40)
    stitch(
        rap,
        [top, bottom],
        out / "02-formularz-raportu-slotow.png",
        "przewiń na sam dół strony",
    )

    # 3. rows of the finished report (bin/zrzuty/dane/api-index.py made one)
    resp = rap.context.request.get(
        f"{base}/api/v1/raport_slotow_uczelnia/",
        headers={"Accept": "application/json"},
    )
    url = resp.json()["results"][0]["id"]
    raport_id = url.split("/raport_slotow_uczelnia/")[1].split("/")[0]
    rap.goto(f"{PUBLIC_BPP}/api/v1/raport_slotow_uczelnia_wiersz/?parent={raport_id}")
    rap.wait_for_load_state("networkidle")
    mark(
        rap,
        [
            {
                "sel": ".pagination",
                "arrow": "left",
                "label": "kolejne strony wyników",
                "dx": -40,
                "dy": 40,
            },
        ],
    )
    shot(rap, out / "03-wiersze-raportu.png", 0, 900)
    close_api_session(rap)
