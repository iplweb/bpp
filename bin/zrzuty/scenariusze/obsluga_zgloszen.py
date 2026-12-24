"""Zrzuty ekranu: scenariusz „obsluga-zgloszen”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_REDAKTOR, demo
from narzedzia.formularze import open_top_menu
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import VIEWPORT, close_cookie_banner, new_session
from playwright.sync_api import Page

# Demo submissions for docs/redaktor/obsluga-zgloszen.md: an article with
# a DOI, a book with a PDF and no link (bin/zrzuty/dane/obsluga-zgloszen.py adds
# the PDF), one closed by the importer — titles from demo("zgloszenia", ...).
AUTORZY_ZGL = "#zgloszenie_publikacji_autor_set-group"  # authors inline


def obsluga_zgloszen(page: Page, base: str, out: Path) -> None:
    """docs/redaktor/obsluga-zgloszen.md: handling submissions (editor in "zgłoszenia publikacji")."""
    red = new_session(page, base, DEMO_USER_REDAKTOR)
    lista = f"{base}/admin/zglos_publikacje/zgloszenie_publikacji/"
    w = VIEWPORT["width"]

    def otworz(tytul: str) -> None:
        red.goto(lista + "?stan_obslugi=wszystkie")
        red.wait_for_load_state("networkidle")
        red.locator("#result_list a", has_text=tytul).first.click()
        red.wait_for_load_state("networkidle")

    # 1. top bar: "redagowanie" -> "Zgłoszenia publikacji"
    li = open_top_menu(red, "fi-pencil")
    mark(
        red,
        [
            {
                # box only: a label would cover the "Importy" column
                "sel": f"{li} .menu-columns-wrapper a",
                "text": "Zgłoszenia publikacji",
            },
        ],
    )
    red.screenshot(
        path=out / "01-menu-redagowanie.png",
        clip={"x": 0, "y": 0, "width": w, "height": 560},
    )

    # 2. the list ("Do obsługi" by default)
    red.mouse.move(5, 700)
    red.goto(lista)
    red.wait_for_load_state("networkidle")
    mark(
        red,
        [
            {
                "sel": "#result_list a",
                "text": demo("zgloszenia", "artykul"),
                "arrow": "below",
                "label": "kliknij tytuł",
                "dx": 40,
                "dy": 50,
            },
            {
                "sel": "th.column-status",
                "arrow": "below",
                "label": "status",
                "dx": 40,
                "dy": 85,
            },
            {
                "sel": "#filter-panel-toggle",
                "arrow": "left",
                "label": "filtry",
                "dy": -85,
            },
        ],
    )
    # down to the marked submission, wherever the list's sorting puts it (the
    # fixed actions bar at the bottom of the viewport would cover it)
    red.add_style_tag(content=".grp-fixed-footer{display:none!important}")
    tytul = page_box(red, "#result_list a", demo("zgloszenia", "artykul"))
    shot(red, out / "02-lista.png", 0, max(500, tytul["y"] + tytul["height"] + 220))

    # 3. filter panel, "stan obsługi" expanded
    red.click("#filter-panel-toggle")
    red.wait_for_timeout(800)
    red.locator(".filter-title", has_text="stan obsługi").click()
    red.wait_for_timeout(800)
    mark(
        red,
        [
            {
                "sel": ".filter-group",
                "text": "stan obsługi",
                "arrow": "left",
                "label": "Do obsługi / Załatwione / Wszystkie",
                "dy": 60,
            },
        ],
    )
    red.screenshot(
        path=out / "03-filtry.png", clip={"x": 0, "y": 0, "width": w, "height": 480}
    )

    # Tall viewport for the submission page: the fixed "Usuń" footer bar
    # would otherwise cut through the middle of the form.
    red.set_viewport_size({"width": w, "height": 1600})

    # 4. an article with a DOI: the buttons above the form
    otworz(demo("zgloszenia", "artykul"))
    tools = "ul.grp-object-tools a"
    mark(
        red,
        [
            {
                "sel": tools,
                "text": "Użyj importera",
                "arrow": "below",
                "label": "importer",
                "dx": -100,
            },
            {
                "sel": tools,
                "text": "Zwróć do autora",
                "arrow": "below",
                "label": "zwrot",
                "dx": -20,
            },
            {
                "sel": tools,
                "text": "Dodaj wyd. ciągłe",
                "arrow": "below",
                "label": "ręcznie",
                "dx": 20,
            },
        ],
    )
    shot(red, out / "04-zgloszenie-przyciski.png", 0, 400)

    # 5. a book without a link: the PDF attachment, no importer button.
    # The attachment is far below the buttons - top + torn edge + that part.
    otworz(demo("zgloszenia", "ksiazka"))
    # with several authors the form outgrows even the tall viewport
    red.add_style_tag(content=".grp-fixed-footer{display:none!important}")
    mark(
        red,
        [
            {
                "sel": "div.forma_dostepu .grp-readonly",
                "arrow": "right",
                "label": "dostęp ograniczony",
                "dx": 60,
                "dy": -30,
            },
            {
                "sel": tools,
                "text": "Dodaj wyd. zwarte",
                "arrow": "below",
                "label": "książka: wyd. zwarte",
                "dx": -160,
                "dy": -20,
            },
            {"sel": "div.strona_www_link .grp-readonly"},
            {
                "sel": "div.pliki_do_pobrania a",
                "arrow": "right",
                "label": "pobierz plik",
                "dx": 60,
                "dy": -40,
            },
            {
                "sel": AUTORZY_ZGL + " > h2",
                "arrow": "below",
                "label": "autorzy, jednostki, dyscypliny",
                "dx": 150,
                "dy": -40,
            },
        ],
    )
    top = shot(red, None, 0, bottom_of(red, "div.forma_dostepu", 10))
    box = page_box(red, "div.strona_www_link")
    dol = shot(
        red,
        None,
        box["y"] - 10,
        bottom_of(red, "div.pliki_do_pobrania", 10) - box["y"] + 10,
    )
    box = page_box(red, AUTORZY_ZGL)
    autorzy = shot(red, None, box["y"] - 10, box["height"] + 20)
    stitch(
        red,
        [top, dol, autorzy],
        out / "05-zgloszenie-plik.png",
        "niżej w formularzu",
    )

    # 6. return to the author: the reason form (not submitted - keeps the demo DB reusable)
    red.set_viewport_size(VIEWPORT)
    otworz(demo("zgloszenia", "artykul"))
    red.locator(tools, has_text="Zwróć do autora").click()
    red.wait_for_load_state("networkidle")
    red.fill(
        "textarea[name=przyczyna_zwrotu]",
        "Proszę uzupełnić drugiego autora z Kiejdan i dyscyplinę.",
    )
    mark(
        red,
        [
            {
                "sel": "textarea[name=przyczyna_zwrotu]",
                "arrow": "below",
                "label": "1. powód zwrotu",
                "dx": 100,
                "dy": 30,
            },
            {
                "sel": "footer.grp-fixed-footer input[type=submit]",
                "arrow": "above",
                "label": "2. zapisz",
                "dx": -260,
                "dy": 20,
            },
        ],
    )
    red.screenshot(path=out / "06-zwrot.png")

    # 7. importer, first step, opened from the submission
    otworz(demo("zgloszenia", "artykul"))
    red.locator(tools, has_text="Użyj importera").click()
    red.wait_for_load_state("networkidle")
    close_cookie_banner(red)
    mark(
        red,
        [
            {
                "sel": "input[name=identifier]",
                "arrow": "below",
                "label": "DOI ze zgłoszenia",
                "dx": 40,
                "dy": -10,
            },
            {
                "sel": "button[type=submit], input[type=submit]",
                "arrow": "below",
                "label": "dalej",
                "dx": 20,
                "dy": -10,
            },
        ],
    )
    red.screenshot(
        path=out / "07-importer.png", clip={"x": 0, "y": 0, "width": w, "height": 440}
    )

    # 8. a submission closed by the importer
    otworz(demo("zgloszenia", "zaimportowane"))
    mark(
        red,
        [
            {
                "sel": "#panel-zgloszenie-zaimportowane",
                "arrow": "below",
                "label": "kto, kiedy, który rekord",
                "dx": 100,
                "dy": 10,
            },
        ],
    )
    shot(red, out / "08-zaimportowane.png", 0, 330)
    red.context.close()
