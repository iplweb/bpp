"""Krok „Okoliczności” scenariusza „konfigurator-wygladu”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.kadry import shot
from narzedzia.konfigurator import (
    konf_krok,
    konf_panel,
    konf_podglady_na_gore,
    konf_ramki,
)
from narzedzia.oznaczenia import mark
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page

# After saving, the card is keyed by the record's id, not by "zaloba".
ZALOBA_ZAPISANA = "#okolicznosci-stale details[data-okolicznosc]:first-child"


def konf_okolicznosci(adm: Page, base: str, out: Path) -> None:
    """Step "Okoliczności": holiday preview, then mourning switched on, the
    site as a visitor sees it, and switched off again."""
    konf_krok(adm, "okolicznosci")
    swieta = "details[data-okolicznosc='boze_narodzenie']"
    adm.click(f"{swieta} summary")
    adm.click(f"{swieta} [data-podglad-okolicznosci]")
    ramka = adm.frame_locator("#siatka iframe").first
    ramka.locator("html[data-okolicznosc='boze_narodzenie']").wait_for(
        state="attached", timeout=60000
    )
    konf_ramki(adm)
    adm.wait_for_timeout(5000)  # the tree lights stop changing colours
    konf_podglady_na_gore(adm)
    mark(
        adm,
        [
            {
                "sel": f"{swieta} label:has([name=wlaczona])",
                "arrow": "right",
                "label": "zaznacz i zapisz — działa od razu",
                "dx": 60,
                "dy": -65,
            },
            {"sel": f"{swieta} button[type=submit]"},
            {
                "sel": f"{swieta} [data-podglad-okolicznosci]",
                "arrow": "right",
                "label": "najpierw obejrzyj",
                "dx": 130,
                "dy": 0,
            },
        ],
    )
    adm.screenshot(path=out / "16-okolicznosci.png")
    # lossless: just under the 500 KB limit for new files; a 256-colour
    # palette (konf_paleta) would spoil the tree
    from PIL import Image

    Image.open(out / "16-okolicznosci.png").convert("RGB").save(
        out / "16-okolicznosci.png", optimize=True
    )

    zaloba = "details[data-okolicznosc='zaloba']"
    adm.click(f"{swieta} summary")
    adm.click(f"{zaloba} summary")
    adm.fill(
        f"{zaloba} [name=komunikat]",
        "Z żalem żegnamy śp. Longina Podbipiętę, naszego Kolegę i Przyjaciela.",
    )
    adm.check(f"{zaloba} [name=wlaczona]")
    adm.click(f"{zaloba} button[type=submit]")
    adm.wait_for_selector("#okolicznosc-aktywna:not([hidden])")
    strona = new_session(adm, base, None)
    strona.wait_for_selector(".bpp-okolicznosc-komunikat", state="visible")
    strona.wait_for_timeout(2000)  # the search box under the bar fades in
    shot(strona, out / "17-zaloba.png", 0, 620)
    strona.context.close()
    adm.click(f"{ZALOBA_ZAPISANA} [data-podglad-okolicznosci]")
    ramka.locator("html[data-okolicznosc='zaloba']").wait_for(
        state="attached", timeout=60000
    )
    konf_ramki(adm)
    adm.evaluate("document.querySelector('.panel').scrollTop = 0")
    mark(
        adm,
        [
            {
                "sel": "#okolicznosc-aktywna button",
                "arrow": "right",
                "label": "zdejmij przed terminem",
                "dx": 170,
                "dy": 30,
            }
        ],
    )
    konf_panel(adm, out / "18-wylacz-teraz.png", 0, 560)
    adm.click("#okolicznosc-aktywna button")
    adm.wait_for_selector("#okolicznosc-aktywna", state="hidden")
