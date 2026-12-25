"""Zrzuty ekranu: scenariusz „rest-api”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.adres_publiczny import PUBLIC_BPP, api_session, close_api_session
from narzedzia.dane_demo import DEMO_USER_ADMIN
from narzedzia.formularze import ZAPIS_UCZELNI_MS
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page


def rest_api(page: Page, base: str, out: Path) -> None:
    """docs/administrator/rest-api.md: the six REST API switches and a switched-off group."""
    adm = new_session(page, base, DEMO_USER_ADMIN)
    adm.set_default_timeout(ZAPIS_UCZELNI_MS)
    adm.goto(f"{base}/admin/bpp/uczelnia/")
    adm.wait_for_load_state("networkidle")
    adm.locator("#result_list tbody th a, #result_list tbody td a").first.click()
    adm.wait_for_load_state("networkidle")
    form_url = adm.url
    sekcja = "fieldset.grp-module"
    tytul = "REST API (/api/v1/)"

    def otworz_sekcje() -> None:
        # grappelli collapses the fieldset; open it the way its handler does
        adm.evaluate(
            """(t) => { const h = [...document.querySelectorAll('h2.grp-collapse-handler')]
                .find(e => e.textContent.trim() === t);
              if (window.grappelli && grappelli.showTabFor) grappelli.showTabFor(h);
              h.parentElement.classList.remove('grp-closed');
              h.parentElement.classList.add('grp-open'); }""",
            tytul,
        )
        adm.wait_for_timeout(300)

    # 1. the fieldset with the six switches, numbered as on the page
    otworz_sekcje()
    pola = [
        "api_v1_wlaczone",
        "api_v1_tylko_zalogowani",
        "api_v1_dane_bibliograficzne",
        "api_v1_wyszukiwanie",
        "api_v1_kafelki",
        "api_v1_narzedzia_redaktorskie",
    ]
    mark(
        adm,
        [
            {
                "sel": f"label[for=id_{pole}]",
                "arrow": "right",
                "label": str(n),
                "dy": -48,
            }
            for n, pole in enumerate(pola, 1)
        ],
    )
    box = page_box(adm, sekcja, tytul)
    shot(adm, out / "01-przelaczniki.png", box["y"] - 10, box["height"] + 20)

    # 2. switch "dane bibliograficzne" off, look at /api/v1/ anonymously,
    #    then switch it back on
    def ustaw(pole: str, wartosc: bool) -> None:
        adm.goto(form_url)
        adm.wait_for_load_state("networkidle")
        otworz_sekcje()
        adm.locator(f"#id_{pole}").set_checked(wartosc)
        adm.locator("input[name=_continue]").click()
        adm.wait_for_load_state("networkidle")
        if adm.locator(".errornote, .grp-errornote").count():
            raise SystemExit("Uczelnia form did not save - see the admin page.")

    ustaw("api_v1_dane_bibliograficzne", False)
    try:
        anon = api_session(page, base)
        anon.goto(f"{PUBLIC_BPP}/api/v1/")
        anon.wait_for_load_state("networkidle")
        mark(
            anon,
            [
                {"sel": ".response-info pre"},
            ],
        )
        req = page_box(anon, ".request-info")
        top = shot(
            anon, None, req["y"] - 8, bottom_of(anon, ".response-info") - req["y"] + 30
        )
        anon.goto(f"{PUBLIC_BPP}/api/v1/autor/")
        anon.wait_for_load_state("networkidle")
        mark(
            anon,
            [
                {"sel": ".response-info pre"},
                {
                    "sel": ".response-info pre span",
                    "text": "grupa_wylaczona",
                    "arrow": "right",
                    "label": "404 i powód: wyłączona grupa",
                    "dx": 320,
                    "dy": -40,
                },
            ],
        )
        req = page_box(anon, ".request-info")
        bottom = shot(
            anon, None, req["y"] - 8, bottom_of(anon, ".response-info") - req["y"] + 30
        )
        stitch(
            anon,
            [top, bottom],
            out / "02-wylaczona-grupa.png",
            "adres z wyłączonej grupy: /api/v1/autor/",
        )
        close_api_session(anon)
    finally:
        ustaw("api_v1_dane_bibliograficzne", True)
    adm.context.close()
