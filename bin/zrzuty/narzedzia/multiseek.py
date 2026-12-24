"""Formularz wyszukiwania precyzyjnego (scenariusze wyszukiwanie-precyzyjne*)."""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import Page

from narzedzia.dane_demo import demo
from narzedzia.kadry import shot
from narzedzia.oznaczenia import bottom_of, page_box

MS_AUTOR = "Billewicz Aleksandra"  # the demo author linked to the "olenka" account


def ms_wspolautor() -> tuple[str, str]:
    """Her most frequent co-author: (name in the list, text to type)."""
    w = demo("olenka_wspolautor")
    return w["nazwa"], f"{w['nazwisko'].split()[-1]} {w['imiona']}"


def ms_jednostka() -> tuple[str, str]:
    """Her current unit (the saved forms of bin/zrzuty/dane/wyszukiwanie-precyzyjne.py
    use it too): (name, text to type)."""
    nazwa = demo("olenka_jednostka", "nazwa")
    return nazwa, nazwa.split()[-1]


def ms_reset(page: Page, base: str) -> None:
    """Fresh multiseek form: no conditions, no hand-removed records, default
    title - what the "Resetuj formularz" button does."""
    page.goto(f"{base}/multiseek/")
    page.wait_for_load_state("networkidle")
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        page.click("#resetFormButton")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(800)  # the first field slides in


def ms_dodaj(page: Page, frame: int = 0, ramka: bool = False) -> None:
    """Click "Dodaj pole" (or "Dodaj ramkę") of the given frame."""
    klasa = "multiseek-add-frame-button" if ramka else "multiseek-add-field-button"
    # frame-0's own buttons come last in document order (nested frames first)
    przyciski = page.locator(f"#frame-{frame} .{klasa}")
    (przyciski.last if frame == 0 else przyciski.first).click()
    page.wait_for_timeout(800)


def ms_warunek(
    page: Page,
    nr: int,
    pole: str,
    operator: str | None = None,
    wartosc: str | list | None = None,
    szukaj: str | None = None,
    spojnik: str | None = None,
) -> None:
    """Fill condition #field-<nr>: field, operator, value (text, list option,
    [from, to] range or an autocomplete picked by typing `szukaj`)."""
    f = f"#field-{nr}"
    page.select_option(f"{f} select.multiseek-type", label=pole)
    page.wait_for_timeout(300)
    if operator:
        page.select_option(f"{f} select.multiseek-op", label=operator)
    if spojnik:
        page.select_option(f"{f} select.multiseek-prev-op", label=spojnik)
    if szukaj:
        page.locator(f"{f} .select2-selection").click()
        page.locator(".select2-container--open .select2-search__field").fill(szukaj)
        page.locator(
            ".select2-results__option", has_text=wartosc or szukaj
        ).first.click()
    elif isinstance(wartosc, list):
        page.fill(f"{f} #value_min", wartosc[0])
        page.fill(f"{f} #value_max", wartosc[1])
    elif wartosc is not None:
        if page.locator(f"{f} #value-placeholder select").count():
            page.select_option(f"{f} #value-placeholder select", label=wartosc)
        else:
            page.fill(f"{f} #value-placeholder input", wartosc)
    page.wait_for_timeout(300)


def ms_podglad(page: Page) -> None:
    """Click "Odśwież podgląd" and wait for the results frame."""
    page.click("#sendQueryButton")
    page.wait_for_timeout(1500)
    page.frame_locator("#if").locator("text=/Razem: \\d+/").first.wait_for()
    page.wait_for_timeout(1000)  # the frame resizes itself to its content


def ms_odstep(page: Page, px: int = 140) -> None:
    """Empty space below the conditions, for the labels of the marks."""
    page.evaluate(
        "px => { document.getElementById('frame-0').style.marginBottom = px + 'px' }",
        px,
    )


def ms_formularz_shot(
    page: Page, path: Path, z_podgladem: bool = False, pod: float = 30
) -> None:
    """Crop: the conditions (and optionally the preview header with "Razem")."""
    top = page_box(page, "#frame-0")["y"] - 20
    if z_podgladem:
        frame = page_box(page, "#if")
        bottom = frame["y"] + 190
    else:
        bottom = bottom_of(page, "#frame-0", pod)
    shot(page, path, top, bottom - top)


def ms_razem(page: Page) -> str:
    """The "Razem: N" counter of the live preview."""
    return page.frame_locator("#if").locator("text=/Razem: \\d+/").first.inner_text()
