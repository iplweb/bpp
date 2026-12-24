"""Zrzuty ekranu: scenariusz „import-pracownikow”."""

from __future__ import annotations

from pathlib import Path

from narzedzia.dane_demo import DEMO_USER_REDAKTOR, demo
from narzedzia.formularze import open_top_menu
from narzedzia.kadry import shot, stitch
from narzedzia.oznaczenia import bottom_of, mark, page_box
from narzedzia.przegladarka import new_session
from playwright.sync_api import Page
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

# A made-up staff file in the layout of the template
# (src/import_pracownikow/static/import_pracownikow/import_pracownikow_przyklad.xlsx)
# for docs/administrator/import-pracownikow.md. Osoby i jednostkę wybiera
# bpp.demo_data.zrzuty.import_pracownikow (demo("import_pracownikow")):
# bin/zrzuty/dane/admin-import-pracownikow.py zostawia „Zarządzaj automatycznie”
# tylko na jednostce Heleny Kurcewicz, więc dwie osoby tej jednostki
# pominięte w pliku ("spoza_pliku") to cała propozycja odpięć. Osoba "po_id"
# ma imiennika, więc dopasowujemy ją po „BPP ID”; "wielu" też ma imiennika
# i nie ma ID („wielu kandydatów”); "nowy" nie istnieje w BPP, a jego
# jednostka ("nowa_jednostka") jeszcze nie istnieje.
IMPORT_PRAC_NAGLOWEK = [
    "Numer",
    "Nazwisko",
    "Imię",
    "ORCID",
    "Tytuł/Stopień",
    "Stanowisko",
    "Grupa pracownicza",
    "Nazwa jednostki",
    "Wydział",
    "Data zatrudnienia",
    "Data końca zatrudnienia",
    "Podstawowe miejsce pracy",
    "PBN UUID",
    "BPP ID",
    "Wymiar etatu",
]

# (tytuł, data zatrudnienia) kolejnych wierszy pliku
IMPORT_PRAC_TYTULY_DATY = [
    ("dr hab.", "2019-10-01"),
    ("dr", "2021-03-01"),
    ("mgr", "2023-10-01"),
    ("dr n. med.", "2018-02-01"),
    ("dr", "2020-10-01"),
    ("dr", "2017-10-01"),
    ("dr", "2026-10-01"),
]


def import_prac_wiersze() -> list[tuple]:
    """Wiersze pliku: (numer, nazwisko, imię, tytuł, jednostka, od, BPP ID)."""
    d = demo("import_pracownikow")
    osoby = [
        (d["helena"], d["jednostka"], None),
        (d["po_id"], d["jednostka"], d["po_id"]["pk"]),
        *[(a, d["jednostka"], None) for a in d["w_pliku"]],
        (d["wielu"], d["wielu"]["jednostka"], None),
        (d["nowy"], d["nowa_jednostka"], None),
    ]
    wynik = []
    for n, (a, jedn, bpp_id) in enumerate(osoby):
        tytul, od = IMPORT_PRAC_TYTULY_DATY[n % len(IMPORT_PRAC_TYTULY_DATY)]
        wynik.append((1001 + n, a["nazwisko"], a["imiona"], tytul, jedn, od, bpp_id))
    return wynik


def plik_pracownikow_demo(path: Path) -> Path:
    """Write the made-up staff XLSX used by the import-pracownikow scenario."""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Pracownicy"
    ws.append(IMPORT_PRAC_NAGLOWEK)
    wydzial = demo("import_pracownikow", "wydzial")
    for numer, nazwisko, imie, tytul, jedn, od, bpp_id in import_prac_wiersze():
        ws.append(
            [numer, nazwisko, imie, None, tytul, None, None, jedn]
            + [wydzial, od, None, "TAK", None, bpp_id, "Pełny etat"]
        )
    wb.save(path)
    return path


def import_pracownikow(page: Page, base: str, out: Path) -> None:
    """docs/administrator/import-pracownikow.md: staff import end to end; run bin/zrzuty/dane/admin-import-pracownikow.py first."""
    import tempfile

    red = new_session(page, base, DEMO_USER_REDAKTOR)
    plik = plik_pracownikow_demo(Path(tempfile.mkdtemp()) / "pracownicy.xlsx")

    def przeglad(url: str) -> None:
        """Wait out the background run; liveops.js usually redirects by itself."""
        try:
            red.wait_for_url("**/przeglad/**", timeout=120_000)
        except PlaywrightTimeoutError:
            red.goto(url)  # the "finished" push did not arrive; go by hand
        red.wait_for_load_state("networkidle")
        red.goto(url)  # drop the one-off flash message, same view each run
        red.wait_for_load_state("networkidle")

    # 1. "redagowanie" menu, column "Importy"
    li = open_top_menu(red, "fi-pencil")
    mark(red, [{"sel": f"{li} .column-1 a", "text": "import pracowników"}])
    menu = page_box(red, f"{li} .menu-columns-wrapper")
    shot(red, out / "01-menu-operacje.png", 0, menu["y"] + menu["height"] + 30)

    # 2. new import: template, file, date, advanced options
    red.goto(f"{base}/import_pracownikow/new/")
    red.wait_for_load_state("networkidle")
    red.set_input_files("input[name=plik_xls]", str(plik))
    mark(
        red,
        [
            {
                "sel": "#download-example-file",
                "arrow": "right",
                "label": "plik wzorcowy",
                "dx": 20,
                "dy": -40,
            },
            {
                "sel": "input[name=plik_xls]",
                "arrow": "above",
                "label": "1. plik XLSX",
                "dx": -300,
                "dy": 30,
            },
            {
                "sel": "details.callout summary",
                "arrow": "below",
                "label": "opcje zaawansowane (rzadko potrzebne)",
                "dx": -250,
                "dy": -70,
            },
            {
                "sel": "#id_submit",
                "arrow": "right",
                "label": "2. Utwórz import",
                "dx": 20,
            },
        ],
    )
    shot(red, out / "02-nowy-import.png", 100, bottom_of(red, "#id_submit", 40) - 100)

    # 3. column mapping: sample of the file + the field for every column
    red.click("#id_submit")
    red.wait_for_url("**/mapowanie/**")
    red.wait_for_load_state("networkidle")
    url = red.url.replace("/mapowanie/", "/")
    mark(red, [{"sel": "h2", "text": "Próbka danych"}])
    top = shot(red, None, 100, bottom_of(red, "table", 30) - 100)
    submit = "input[type=submit][value*='Zapisz mapowanie']"
    mark(
        red,
        [
            {
                "sel": submit,
                "arrow": "right",
                "label": "Zapisz mapowanie i analizuj",
                "dx": 20,
                "dy": -40,
            },
        ],
    )
    pola = page_box(red, "label[for=id_kol__wymiar_etatu]")
    dol = shot(red, None, pola["y"] - 20, bottom_of(red, submit, 30) - pola["y"] + 20)
    mark(
        red,
        [
            {"sel": "#id_kol__nazwisko"},
            {"sel": "label[for=id_tworz_brakujace_jednostki]"},
        ],
    )
    poczatek = page_box(red, "label[for=id_zapisz_profil]")["y"] - 30
    srodek = shot(
        red, None, poczatek, bottom_of(red, "#id_kol__nazwisko", 30) - poczatek
    )
    stitch(red, [top, srodek, dol], out / "03-mapowanie-kolumn.png", "przewiń w dół")

    # 4. analysis done: step 1, the structure (a unit to create)
    red.click(submit)
    przeglad(url + "przeglad/")
    mark(
        red,
        [
            {
                "sel": ".callout.primary a.button",
                "text": "Zweryfikuj jednostki",
                "arrow": "right",
                "label": "1. sprawdź nowe jednostki",
                "dx": 20,
            },
            {
                "sel": "button[name=zakres][value=jednostki]",
                "arrow": "right",
                "label": "2. zapisz strukturę",
                "dx": 20,
            },
            {"sel": ".callout.secondary h2", "text": "Krok 2"},
        ],
    )
    shot(
        red,
        out / "04-krok-1-struktura.png",
        100,
        bottom_of(red, ".callout.secondary", 30) - 100,
    )

    # 5. unit verification: create it under the right faculty
    red.goto(url + "jednostki/")
    red.wait_for_load_state("networkidle")
    red.locator("select.js-wydzial").first.select_option(
        label=demo("import_pracownikow", "wydzial")
    )
    red.wait_for_timeout(300)
    mark(
        red,
        [
            {"sel": "select.js-decyzja"},
            {
                "sel": "select.js-wydzial",
                "arrow": "below",
                "label": "wydział nadrzędny",
                "dx": -150,
                "dy": -20,
            },
            {
                "sel": "button[type=submit]",
                "text": "Zapisz decyzje",
                "arrow": "below",
                "label": "Zapisz decyzje",
                "dx": 40,
                "dy": -50,
            },
        ],
    )
    shot(
        red,
        out / "05-weryfikacja-jednostek.png",
        100,
        bottom_of(red, "form button[type=submit]", 110) - 100,
    )
    red.locator("button[type=submit]", has_text="Zapisz decyzje").click()
    red.wait_for_load_state("networkidle")

    # 6. save the structure -> step 2, people
    red.goto(url + "przeglad/")
    red.wait_for_load_state("networkidle")
    red.click("button[name=zakres][value=jednostki]")
    przeglad(url + "przeglad/")
    mark(
        red,
        [
            {
                "sel": ".callout a.button",
                "text": "Zobacz wiersze",
                "arrow": "right",
                "label": "1. osoby z pliku",
                "dx": 20,
                "dy": -40,
            },
            {
                "sel": ".callout a.button",
                "text": "Zobacz powiązania",
                "arrow": "right",
                "label": "2. osoby spoza pliku",
                "dx": 20,
                "dy": -40,
            },
        ],
    )
    kafle = page_box(red, ".callout.primary .row")
    shot(red, out / "06-krok-2-osoby.png", 100, kafle["y"] + kafle["height"] + 20 - 100)

    # 7. rows of the file: confirm a namesake, create a new author
    red.goto(url + "rezultaty/")
    red.wait_for_load_state("networkidle")
    osoby = demo("import_pracownikow")
    wiersz = "tbody[data-rekord]"
    wielu = red.locator(wiersz, has_text=osoby["wielu"]["imiona"]).filter(
        has_text=osoby["wielu"]["nazwisko"]
    )
    nowa_osoba = red.locator(wiersz, has_text=osoby["nowy"]["imiona"]).filter(
        has_text=osoby["nowy"]["nazwisko"]
    )
    wielu_id = wielu.get_attribute("id")
    nowa_osoba_id = nowa_osoba.get_attribute("id")
    mark(
        red,
        [
            {"sel": f"#{wielu_id} .label", "text": "wielu"},
            {
                "sel": f"#{wielu_id} button",
                "text": "potwierdź",
                "arrow": "right",
                "label": "potwierdź wybór",
                "dx": 20,
                "dy": 40,
            },
            {"sel": f"#{nowa_osoba_id} .label", "text": "brak"},
            {
                "sel": f"#{nowa_osoba_id} label",
                "text": "Utwórz nowego",
                "arrow": "right",
                "label": "lub nowy autor",
                "dx": 20,
                "dy": 30,
            },
        ],
    )
    tabela = page_box(red, "#tabela-autorow")
    koniec = page_box(red, f"#{nowa_osoba_id}")
    shot(
        red,
        out / "07-wiersze-importu.png",
        tabela["y"] - 20,
        koniec["y"] + koniec["height"] - tabela["y"] + 40,
    )
    wielu.locator("button", has_text="potwierdź").click()
    red.wait_for_timeout(1000)
    red.locator(f"#{nowa_osoba_id} input[name=wybor][value=utworz]").check()
    red.wait_for_timeout(1000)

    # 8. people missing from the file: proposed unlinking
    red.goto(url + "odpiecia/")
    red.wait_for_load_state("networkidle")
    odpiety = osoby["spoza_pliku"][0]
    odpiety_wiersz = red.locator(
        "#tabela-odpiec tbody tr", has_text=odpiety["imiona"]
    ).filter(has_text=odpiety["nazwisko"])
    odpiety_wiersz.locator("input[type=checkbox]").check()
    odpiety_wiersz.evaluate("e => e.id = 'kb-odpiety'")
    red.wait_for_timeout(1000)
    mark(
        red,
        [
            {
                # below the table: above and beside it stand other labels
                # and texts (as many rows as the demo data has)
                "sel": "#kb-odpiety td:last-child",
                "arrow": "below",
                "label": "zaznacz, kogo odpiąć",
                "dx": -250,
                "dy": page_box(red, "#tabela-odpiec")["y"]
                + page_box(red, "#tabela-odpiec")["height"]
                - page_box(red, "#kb-odpiety")["y"]
                - 140,
            },
            {
                "sel": "#btn-zaznacz-filtr",
                "arrow": "below",
                "label": "albo wszystkich naraz",
                "dx": 300,
                "dy": -70,
            },
        ],
    )
    shot(red, out / "08-odpiecia.png", 100, bottom_of(red, "#tabela-odpiec", 110) - 100)

    # 9. save the people: confirmation at the bottom of the overview
    red.goto(url + "przeglad/")
    red.wait_for_load_state("networkidle")
    red.check("input[name=potwierdzenie_zapisu]")
    mark(
        red,
        [
            {
                # the checkbox sits at the left edge: label past its caption
                "sel": "input[name=potwierdzenie_zapisu]",
                "arrow": "right",
                "label": "1. potwierdź",
                "dx": 420,
                "dy": -25,
            },
            {
                "sel": "button.alert[type=submit]",
                "arrow": "right",
                "label": "2. Zapisz osoby do bazy",
                "dx": 60,
            },
        ],
    )
    top = shot(red, None, 100, bottom_of(red, ".callout.primary h2", 60) - 100)
    ostrz = page_box(red, ".callout.warning")
    dol = shot(red, None, ostrz["y"] - 20, ostrz["height"] + 40)
    stitch(red, [top, dol], out / "09-zapis-osob.png", "przewiń na sam dół")

    # 10. result of the run
    red.click("button.alert[type=submit]")
    red.wait_for_selector("#op-result .callout", state="visible", timeout=180_000)
    red.reload()
    red.wait_for_load_state("networkidle")
    mark(
        red,
        [
            {
                "sel": "#op-result a.button",
                "text": "Log zmian",
                "arrow": "right",
                "label": "co dokładnie zmieniono",
                "dx": 30,
            }
        ],
    )
    shot(red, out / "10-import-zakonczony.png", 0, bottom_of(red, "#op-result", 30))

    # 11. change log
    red.goto(url + "audyt/")
    red.wait_for_load_state("networkidle")
    shot(
        red,
        out / "11-log-zmian.png",
        100,
        red.evaluate(
            "(() => { const t = [...document.querySelectorAll('table')].pop();"
            " const r = t.getBoundingClientRect(); return r.bottom + scrollY + 30; })()"
        )
        - 100,
    )
    red.context.close()
