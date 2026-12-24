"""Zrzuty ekranu: scenariusz „moj-profil-autora”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.oznaczenia import mark
from narzedzia.przegladarka import VIEWPORT
from playwright.sync_api import Page


def moj_profil_autora(page: Page, base: str, out: Path) -> None:
    """docs/uzytkownik/moj-profil-autora.md + KB 'Jak samodzielnie edytować swoją stronę autora'."""
    # 1. top bar: open the "konto" menu
    page.goto(f"{base}/")
    page.wait_for_load_state("networkidle")
    page.hover("#konto-menu-item > a")
    page.wait_for_selector("#konto-submenu a[href*='profil']", state="visible")
    page.wait_for_timeout(800)  # let the dropdown finish its fade-in
    mark(
        page,
        [
            {
                "sel": "#konto-menu-item > a",
                "arrow": "right",
                "label": "1. konto",
                "dy": -40,
            },
            {
                "sel": "#konto-submenu a[href*='profil']",
                "arrow": "right",
                "label": "2. mój profil",
            },
        ],
    )
    page.screenshot(
        path=out / "01-menu-konto.png",
        clip={"x": 0, "y": 0, "width": VIEWPORT["width"], "height": 300},
    )

    # 2. profile page: "Edytuj swoją stronę"
    page.mouse.move(5, 700)
    page.click("#konto-submenu a[href*='profil']", force=True)
    page.wait_for_load_state("networkidle")
    edit = "a.button[href*='edycja']"
    page.locator(edit).first.scroll_into_view_if_needed()
    mark(page, [{"sel": edit, "arrow": "left", "label": "kliknij"}])
    box = page.locator("div.callout.success").first.bounding_box()
    page.screenshot(
        path=out / "02-profil-edytuj.png",
        full_page=True,
        clip={
            "x": 0,
            "y": max(0, box["y"] - 30),
            "width": VIEWPORT["width"],
            "height": box["height"] + 150,
        },
    )

    # 3. the edit form
    page.click(edit)
    page.wait_for_load_state("networkidle")
    mark(
        page,
        [
            {
                "sel": "#zdjecie legend",
                "arrow": "right",
                "label": "zdjęcie",
                "dy": -45,
            },
            {
                "sel": "#biogram legend",
                "arrow": "right",
                "label": "biogram",
                "dy": -60,
            },
            {
                "sel": "#profile legend",
                "arrow": "right",
                "label": "profile w innych serwisach",
                "dy": -60,
            },
            {"sel": "#zdjecie button.primary"},
            {"sel": "#biogram button.primary"},
            {"sel": "#profile button.primary"},
        ],
    )
    page.screenshot(path=out / "03-formularz-edycji.png", full_page=True)

    # 4. crop editor for a freshly chosen photo (nothing is saved)
    page.reload()  # drop the overlay from the previous shot
    page.wait_for_load_state("networkidle")
    page.set_input_files("input[name=zdjecie]", _portret_demo())
    page.wait_for_selector("[data-kadrowanie-scena]", state="visible")
    # Edytor na dół okna: przypięty pasek u góry zasłaniałby początek edytora.
    page.locator("#zdjecie .kadrowanie").evaluate(
        "e => e.scrollIntoView({block: 'end'})"
    )
    mark(
        page,
        [
            {
                "sel": "[data-kadrowanie-scena]",
                "arrow": "right",
                "label": "1. przesuń zdjęcie w ramce",
                "dy": 60,
            },
            {
                "sel": "[data-kadrowanie-zoom]",
                "arrow": "right",
                "label": "2. ustaw powiększenie",
                "dy": -75,
            },
        ],
    )
    box = page.locator("#zdjecie .kadrowanie").bounding_box()
    preview = page.locator(".profil-edycja__podglad").bounding_box()
    page.screenshot(
        path=out / "04-kadr-zdjecia.png",
        clip={
            "x": box["x"] - 16,
            "y": preview["y"],
            "width": preview["x"] + preview["width"] - box["x"] + 16,
            "height": box["y"] + box["height"] - preview["y"],
        },
    )


def _portret_demo() -> dict:
    """A drawn portrait (no real person), head near the top edge."""
    import io

    from PIL import Image, ImageDraw

    img = Image.new("RGB", (1200, 1600), (150, 185, 205))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 1100, 1200, 1600), fill=(90, 120, 90))
    d.ellipse((330, 120, 790, 700), fill=(35, 30, 40))
    d.ellipse((410, 180, 710, 580), fill=(238, 205, 180))
    d.ellipse((480, 330, 520, 365), fill=(90, 60, 130))
    d.ellipse((600, 330, 640, 365), fill=(90, 60, 130))
    d.arc((490, 400, 630, 500), 20, 160, fill=(160, 50, 60), width=10)
    d.polygon(
        [(250, 1600), (330, 760), (560, 620), (790, 760), (870, 1600)],
        fill=(40, 35, 60),
    )
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return {"name": "portret.jpg", "mimeType": "image/jpeg", "buffer": buf.getvalue()}
