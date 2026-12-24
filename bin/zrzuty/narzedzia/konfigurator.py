"""Konfigurator wyglądu: kroki, podglądy i kadry panelu."""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import Page

from narzedzia.przegladarka import VIEWPORT

KONFIGURATOR = "/bpp/konfigurator-wygladu/"

# Example "krok po kroku" from the docs page: navy menu bar, the university's
# main colour, a font from the internet, automatic light/dark mode.
KONF_PASEK = "#1f3a5f"
KONF_GLOWNY = "#8a1538"
KONF_ZA_JASNY = "#7cc4f0"  # too light for white text: shows the WCAG check
KONF_CZCIONKA = "web:Montserrat"


def konf_czekaj(page: Page) -> None:
    """Wait until the in-browser compiler has rebuilt every preview."""
    page.wait_for_function(
        "document.getElementById('status').textContent.startsWith('Podgląd aktualny')",
        timeout=60000,
    )
    page.wait_for_timeout(1500)  # the frames repaint after the status changes


def konf_ramki(page: Page) -> None:
    """Wait until every preview frame has dropped its "Buduję podgląd…" veil."""
    page.wait_for_function(
        "[...document.querySelectorAll('#siatka .zaslona')]"
        ".every(z => z.classList.contains('ukryta'))",
        timeout=60000,
    )
    page.wait_for_timeout(1500)


def konf_otworz(page: Page, base: str) -> None:
    page.goto(f"{base}{KONFIGURATOR}")
    page.wait_for_load_state("networkidle")
    konf_czekaj(page)
    konf_podglady_na_gore(page)


def konf_podglady_na_gore(page: Page) -> None:
    """The preview column scrolls on its own; start shots from its header."""
    page.evaluate("document.querySelector('.podglady').scrollTop = 0")


def konf_pole(klucz: str) -> str:
    return f'.pole[data-klucz="{klucz}"]'


def konf_ustaw_kolor(page: Page, klucz: str, kolor: str) -> None:
    page.fill(f"{konf_pole(klucz)} input[type=text]", kolor)


def konf_krok(page: Page, krok: str, sekcja: str | None = None) -> str | None:
    """Switch the wizard to one step; optionally open one collapsible
    section of that step (by its title, or "historia"/"plik"/"favicon") and
    scroll it to the top of the panel. Returns the section's selector."""
    page.click(f"nav.kroki [data-krok='{krok}']")
    if not sekcja:
        page.evaluate("document.querySelector('.panel').scrollTop = 0")
        return None
    nazwa = sekcja if sekcja in ("historia", "plik", "favicon") else f"{krok}:{sekcja}"
    sel = f'details.sekcja[data-sekcja="{nazwa}"]'
    page.evaluate(
        """(sel) => { const s = document.querySelector(sel); s.open = true;
        const p = document.querySelector('.panel');
        p.scrollTop += s.getBoundingClientRect().top - p.getBoundingClientRect().top
            - p.querySelector('.akcje').offsetHeight - 8; }""",
        sel,
    )
    page.wait_for_timeout(300)
    return sel


def konf_przewin(page: Page, klucz: str) -> None:
    """Scroll the left panel so the field sits right under the sticky
    action bar."""
    page.evaluate(
        """(sel) => { const e = document.querySelector(sel);
        const p = document.querySelector('.panel');
        p.scrollTop += e.getBoundingClientRect().top - p.getBoundingClientRect().top
            - p.querySelector('.akcje').offsetHeight - 8; }""",
        konf_pole(klucz),
    )
    page.wait_for_timeout(300)


def konf_paleta(path: Path) -> None:
    """Gradients make a full-screen PNG too big for the repo (pre-commit
    limit 500 KB); a 256-colour palette with dithering looks the same."""
    from PIL import Image

    obraz = Image.open(path).convert("RGB")
    obraz.quantize(
        colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG
    ).save(path, optimize=True)


def konf_wybierz(page: Page, klucz: str, wartosc: str) -> None:
    """Pick a radio option; a plain click lands on the sticky step bar."""
    page.locator(f'{konf_pole(klucz)} input[value="{wartosc}"]').evaluate(
        "e => e.click()"
    )


def konf_panel(
    page: Page, path: Path, y: float = 0, height: float | None = None
) -> None:
    """Left panel of the configurator plus a strip of the previews, where
    the labels go (viewport coordinates)."""
    page.screenshot(
        path=path,
        clip={"x": 0, "y": y, "width": 760, "height": height or VIEWPORT["height"] - y},
    )
