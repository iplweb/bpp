"""Menu, listy wyboru i formularze modułu redagowania."""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import Page

from narzedzia.kadry import shot
from narzedzia.oznaczenia import pokaz_zakladke

UCZELNIA_ZMIANA = "/admin/bpp/uczelnia/"

# Zapis formularza uczelni z włączoną integracją PBN (bin/zrzuty/dane/pbn.py)
# próbuje połączyć się z PBN. Adres demo nie istnieje, więc klient PBN ponawia
# próbę 15 razy co 1-5 s, zanim formularz się zapisze.
ZAPIS_UCZELNI_MS = 150_000
TOP_MENU = "li:has(> a > .{icon})"  # top-bar dropdown by its icon class


def open_top_menu(page: Page, icon: str) -> str:
    """Hover a top-bar dropdown ("szukaj" = fi-magnifying-glass, ...) and
    wait for its fade-in. Returns the selector of the menu's <li>."""
    li = TOP_MENU.format(icon=icon)
    # The top bar is sticky: marked while the page is scrolled, the boxes
    # land off by the scroll offset once shot() scrolls back home.
    page.evaluate("window.scrollTo(0, 0)")
    page.hover(f"{li} > a")
    # plain dropdowns are a <ul>; "ewaluacja" is a two-column wrapper
    page.wait_for_selector(f"{li} > ul, {li} > .menu-columns-wrapper", state="visible")
    page.wait_for_timeout(800)
    return li


def wiersz_punktacji(page: Page, rok: int) -> str:
    """Id prefix ("#id_punktacja_zrodla_set-N-") of the source's points row
    for *rok*: the rows are sorted by year, so its position depends on how
    many years the demo data has."""
    n = page.evaluate(
        """(rok) => [...document.querySelectorAll(
            "input[name^='punktacja_zrodla_set-'][name$='-rok']")]
            .find(e => e.value === rok).name.split('-')[1]""",
        str(rok),
    )
    return f"#id_punktacja_zrodla_set-{n}-"


def select2(page: Page, select: str, szukaj: str, wybierz: str | None = None) -> None:
    """Pick an option in a select2 autocomplete next to the given <select>."""
    page.locator(f"{select} + .select2 .select2-selection").click()
    # Fill the search box only once it exists - typing right after the click
    # loses the first letters.
    page.locator(".select2-container--open .select2-search__field").fill(szukaj)
    page.locator(".select2-results__option", has_text=wybierz or szukaj).first.click()
    page.wait_for_timeout(500)


def otworz_uczelnie(page: Page, base: str) -> None:
    """The university change form (the demo DB has exactly one)."""
    page.goto(f"{base}{UCZELNIA_ZMIANA}")
    page.wait_for_load_state("networkidle")
    page.locator("#result_list a[href*='/change/']").first.click()
    page.wait_for_load_state("networkidle")


def fieldset_shot(page: Page, path: Path, legend: str, below: float = 20) -> None:
    """One collapsible fieldset of a Grappelli form, by its heading."""
    box = page.evaluate(
        """legend => {
        const fs = [...document.querySelectorAll('fieldset.grp-module')].find(
            f => f.querySelector(':scope > h2')?.textContent.trim() === legend);
        if (window.grappelli && grappelli.showTabFor) grappelli.showTabFor(fs);
        if (document.querySelector('.grp-tabs'))
            for (const f of document.querySelectorAll('.grp-fixed-footer')) f.style.display = 'none';
        const r = fs.getBoundingClientRect();
        return {y: r.top + scrollY, height: r.height}; }""",
        legend,
    )
    shot(page, path, box["y"] - 16, box["height"] + 16 + below)


def open_admin_menu(page: Page, icon: str) -> str:
    """Hover a top-bar dropdown of the editing module ("menu-icon-structure",
    ...) and wait for it. Returns the selector of the menu's <li>."""
    li = f"#grp-navigation li.{icon}"
    if not page.locator(li).count():
        li = f"li.menu-item.{icon}"
    page.hover(f"{li} > a")
    page.wait_for_selector(f"{li} > ul", state="visible")
    page.wait_for_timeout(600)
    return li


def open_fieldset(page: Page, nazwa: str) -> str:
    """Expand a collapsible admin fieldset by its heading and tag it with an
    id; returns a plain CSS selector (usable by mark/page_box too)."""
    fid = page.evaluate(
        """(nazwa) => {
        const h = [...document.querySelectorAll('fieldset.grp-module > h2')]
            .find(e => e.textContent.trim() === nazwa);
        const fs = h.parentElement;
        fs.id = fs.id || 'kb-fs-' + [...document.querySelectorAll('fieldset')].indexOf(fs);
        return fs.id; }""",
        nazwa,
    )
    sel = f"#{fid}"
    pokaz_zakladke(page, sel)
    if "grp-closed" in (page.get_attribute(sel, "class") or ""):
        page.click(f"{sel} > h2")
        page.wait_for_timeout(500)
    return sel
