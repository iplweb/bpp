"""Zrzuty ekranu: scenariusz „impact-factor-i-punktacja”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_REDAKTOR, demo
from narzedzia.formularze import open_top_menu, wiersz_punktacji
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page

# A made-up journal list in the layout of a JCR export (header row with
# "Journal name", "<year> JIF", "JIF Quartile"), for the demo journals. One
# journal is listed under two categories (the import keeps the better
# quartile), one has "N/A" and one does not exist in BPP.
JCR_DEMO_ROK = 2024
JCR_DEMO_WIERSZE = [
    ("Acta Sarmackie", "6746-8071", "MULTIDISCIPLINARY SCIENCES", "2.417", "Q2"),
    ("Annales Laudańskie", "9770-3482", "CHEMISTRY, APPLIED", "4.105", "Q1"),
    ("Folia Kresowe", "7109-3248", "HISTORY", "1.032", "Q3"),
    ("Folia Kresowe", "7109-3248", "AREA STUDIES", "1.032", "Q2"),
    ("Studia Laudańskie", "4990-913X", "ZOOLOGY", "3.250", "Q1"),
    ("Roczniki Zamojskie", "7444-3135", "HUMANITIES", "N/A", "N/A"),
    ("Journal of Applied Swordsmanship", "2049-3630", "ZOOLOGY", "0.874", "Q4"),
]


def plik_jcr_demo(path: Path) -> Path:
    """Write the made-up JCR-style XLSX used by the import-punktacji scenario."""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append([f"Journal Data Filtered By: Selected JCR Year: {JCR_DEMO_ROK}"])
    ws.append([])
    ws.append(
        [
            "Journal name",
            "ISSN",
            "eISSN",
            "Category",
            f"{JCR_DEMO_ROK} JIF",
            "JIF Quartile",
        ]
    )
    for nazwa, issn, kategoria, jif, kwartyl in JCR_DEMO_WIERSZE:
        ws.append([nazwa, issn, "N/A", kategoria, jif, kwartyl])
    wb.save(path)
    return path


def impact_factor_i_punktacja(page: Page, base: str, out: Path) -> None:
    """docs/redaktor/impact-factor-i-punktacja.md: ISSN export, JCR import, IF/quartile to records (fresh demo DB: imports and sets values)."""
    import tempfile

    red = new_session(page, base, DEMO_USER_REDAKTOR)
    rok = JCR_DEMO_ROK

    # 1. "redagowanie" menu: the three entries used on this page. Icons
    # only: "import punktacji źródeł" and "eksport ISSNów" are neighbours
    # (row boxes would overlap) and the full menu leaves no room for labels.
    li = open_top_menu(red, "fi-pencil")
    mark(
        red,
        [
            {"sel": f"{li} a[href*='xlsx-issn'] i"},
            {"sel": f"{li} a[href*='import_punktacji_zrodel'] i"},
            {"sel": f"{li} a[href*='/rozbieznosci/'] i"},
        ],
    )
    menu = page_box(red, f"{li} .menu-columns-wrapper")
    shot(red, out / "01-menu-operacje.png", 0, menu["y"] + menu["height"] + 30)

    # 2. list of imports -> "Nowy import"
    red.goto(f"{base}/import_punktacji_zrodel/")
    red.wait_for_load_state("networkidle")
    mark(
        red,
        [
            {
                "sel": "a.button",
                "text": "Nowy import",
                "arrow": "right",
                "label": "Nowy import",
                "dx": 20,
            }
        ],
    )
    shot(red, out / "02-nowy-import.png", 0, bottom_of(red, "table", 60))

    # 3. the form: file, preview first (save unchecked)
    red.goto(f"{base}/import_punktacji_zrodel/new/")
    red.wait_for_load_state("networkidle")
    plik = plik_jcr_demo(Path(tempfile.mkdtemp()) / f"jcr-{rok}-demo.xlsx")
    red.set_input_files("input[name=plik]", str(plik))
    mark(
        red,
        [
            {
                "sel": "label[for=id_zapisz_zmiany_do_bazy]",
                "arrow": "right",
                "label": "1. bez zaznaczenia = tylko podgląd",
                "dx": 300,
                "dy": -40,
            },
            {
                "sel": "input[name=plik]",
                "arrow": "below",
                "label": "2. plik z JCR",
                "dx": 200,
            },
            {
                "sel": "#id_submit",
                "arrow": "right",
                "label": "3. Wczytaj i pokaż podgląd",
                "dx": 20,
                "dy": -40,
            },
        ],
    )
    form = page_box(red, "form:has(#id_submit)")
    shot(
        red,
        out / "03-formularz-importu.png",
        form["y"] - 80,
        form["height"] + 220,
    )

    # 4. live page: preview finished
    red.click("#id_submit")
    red.wait_for_selector("text=Podgląd gotowy", timeout=60000)
    red.wait_for_timeout(500)
    mark(
        red,
        [
            {
                "sel": "a.button",
                "text": "Zobacz pełne wyniki importu",
                "arrow": "right",
                "label": "pełne wyniki",
                "dx": 20,
            }
        ],
    )
    wynik = page_box(red, ".panel.callout")
    shot(red, out / "04-podglad-gotowy.png", 0, wynik["y"] + wynik["height"] + 30)

    # 5. full preview results + "Zatwierdź i zapisz do bazy"
    red.click("text=Zobacz pełne wyniki importu")
    red.wait_for_load_state("networkidle")
    mark(
        red,
        [
            {
                "sel": "button",
                "text": "Zatwierdź i zapisz do bazy",
                "arrow": "right",
                "label": "zapisz, gdy podgląd się zgadza",
                "dx": 20,
            },
            {"sel": "tbody tr", "text": "Folia Kresowe"},
        ],
    )
    shot(red, out / "05-wyniki-podgladu.png", 0, bottom_of(red, "table", 30))

    # 6. after saving: links to the discrepancy pages
    red.click("button:has-text('Zatwierdź i zapisz do bazy')")
    red.wait_for_selector("text=Import zakończony", timeout=60000)
    red.click("text=Zobacz pełne wyniki importu")
    red.wait_for_load_state("networkidle")
    mark(
        red,
        [
            {
                "sel": ".callout.success a.button",
                "text": "IF",
                "arrow": "below",
                "label": "przenieś IF na prace",
                "dx": 40,
                "dy": -20,
            },
            {
                "sel": ".callout.success a.button",
                "text": "kwartyla",
                "arrow": "right",
                "label": "przenieś kwartyle",
                "dx": 30,
                "dy": -40,
            },
        ],
    )
    box = page_box(red, ".callout.success")
    shot(red, out / "06-import-zapisany.png", 0, box["y"] + box["height"] + 140)

    # 7. where the values live: the source's "punktacja źródła" rows
    red.goto(f"{base}/admin/bpp/zrodlo/{demo('wykaz', 'acta', 'pk')}/change/")
    red.wait_for_load_state("networkidle")
    top = shot(red, None, 0, 300)
    sekcja = "#punktacja_zrodla_set-group"
    mark(
        red,
        [
            {"sel": f"{wiersz_punktacji(red, rok)}rok"},
            {"sel": f"{wiersz_punktacji(red, rok)}impact_factor"},
            {"sel": f"{wiersz_punktacji(red, rok)}kwartyl_w_wos"},
        ],
    )
    box = page_box(red, sekcja)
    dol = shot(red, None, box["y"] - 20, box["height"] + 300)
    stitch(
        red,
        [top, dol],
        out / "07-zrodlo-punktacja.png",
        "przewiń do „punktacja źródła”",
    )

    # 8. one record: "Uzupełnij punktację" on the publication form
    red.goto(
        f"{base}/admin/bpp/wydawnictwo_ciagle/"
        f"{demo('wykaz', 'acta_rekord_2024', 'pk')}/change/"
    )
    red.wait_for_load_state("networkidle")
    # the buttons live in the tab "Punktacja i ewaluacja" (mark() shows it)
    mark(
        red,
        [
            {
                "sel": "#grp-tab-punktacja-i-ewaluacja",
                "arrow": "right",
                "label": "zakładka „Punktacja i ewaluacja”",
                "dx": -43,
                "dy": -83,
            },
            {
                "sel": "#id_wypelnij_pola_punktacji_button",
                "arrow": "below",
                "label": "kopiuje punktację źródła za rok pracy",
                "dx": 250,
            },
            {
                "sel": "#id_dodaj_punktacje_do_zrodla_button",
                "arrow": "above",
                "label": "odwrotnie: zapisuje do źródła",
                "dx": 40,
            },
        ],
    )
    box = page_box(red, "#id_wypelnij_pola_punktacji_button")
    shot(red, out / "08-rekord-uzupelnij.png", 0, box["y"] + box["height"] + 170)

    # 9. all records at once: rozbieżności IF for the year
    red.goto(f"{base}/rozbieznosci/if/?rok_od={rok}&rok_do={rok}")
    red.wait_for_load_state("networkidle")
    mark(
        red,
        [
            {"sel": ".tabs"},
            {"sel": "td button", "text": "ustaw wg źródła"},
            {
                "sel": "button",
                "text": "Ustaw wszystkie wg źródła",
                "arrow": "left",
                "label": "wszystkie z listy",
                "dx": -10,
                "dy": -40,
            },
        ],
    )
    shot(red, out / "09-rozbieznosci-if.png", 0, bottom_of(red, "tbody tr", 20))

    # 10. confirmation page
    red.click("button:has-text('Ustaw wszystkie wg źródła')")
    red.wait_for_load_state("networkidle")
    mark(
        red,
        [
            {
                "sel": "form button",
                "text": "Tak, przejdź",
                "arrow": "below",
                "label": "potwierdź",
                "dx": 60,
                "dy": -30,
            }
        ],
    )
    shot(red, out / "10-ustaw-wszystkie.png", 0, bottom_of(red, "form button", 120))

    # 11. result message
    red.click("form button:has-text('Tak, przejdź')")
    red.wait_for_load_state("networkidle")
    red.wait_for_selector("#messagesPlaceholder >> text=Zaktualizowano")
    red.wait_for_timeout(800)
    mark(red, [{"sel": "#messagesPlaceholder"}])
    msg = page_box(red, "#messagesPlaceholder")
    shot(red, out / "11-ustawiono.png", 0, msg["y"] + msg["height"] + 260)

    # 12. ministerial lists: the form
    red.goto(f"{base}/import_list_ministerialnych/nowy/")
    red.wait_for_load_state("networkidle")
    mark(
        red,
        [
            {
                "sel": "label[for=id_zapisz_zmiany_do_bazy]",
                "arrow": "right",
                "label": "bez zaznaczenia = tylko podgląd",
                "dx": 20,
            },
        ],
    )
    shot(red, out / "12-listy-ministerialne.png", 0, bottom_of(red, "#id_submit", 30))
    red.context.close()
