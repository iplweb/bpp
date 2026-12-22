"""Menu górne zwija się do ikony „Menu”, gdy pasek nie mieści się w wierszu.

Przy dużej czcionce (powiększenie, szeroki krój z motywu, długie nazwy)
pozycje paska zawijały się do dwóch, a nawet trzech wierszy, zanim okno
zwęziło się do progu telefonu (639 px). top-bar-zwijanie.js mierzy układ
i zwija menu jak na telefonie: ikona „Menu”, po stuknięciu akordeon.
"""

import json

from playwright.sync_api import Page, expect

from django_bpp.playwright_util import wait_for_page_load

DUZA_CZCIONKA = "#example-menu .dropdown.menu > li > a { font-size: 30px !important; }"

IKONA = ".title-bar .bpp-ikona-menu"
MENU = "#example-menu"
POZYCJE = "#example-menu > .top-bar-left > .dropdown.menu > li"


def _otworz(page: Page, url: str, szerokosc: int = 1280):
    page.set_viewport_size({"width": szerokosc, "height": 900})
    page.goto(url + "/")
    wait_for_page_load(page)
    # Akceptacja cookies przeładowuje stronę.
    page.evaluate("if (typeof Cookielaw !== 'undefined') { Cookielaw.accept(); }")
    wait_for_page_load(page)
    page.wait_for_function(
        "!document.documentElement.classList.contains('bpp-js-init')"
    )


def _zwiniete(page: Page) -> bool:
    return page.evaluate(
        "document.documentElement.classList.contains('bpp-menu-zwiniete')"
    )


def _w_jednym_wierszu(page: Page) -> bool:
    return page.evaluate(
        """sel => {
            const t = [...document.querySelectorAll(sel)]
                .map(e => e.getBoundingClientRect())
                .filter(r => r.width > 0)
                .map(r => Math.round(r.top));
            return new Set(t).size === 1;
        }""",
        POZYCJE,
    )


def test_pasek_mieszczacy_sie_nie_jest_zwiniety(
    channels_live_server, admin_page: Page, uczelnia
):
    _otworz(admin_page, channels_live_server.url, 1600)
    expect(admin_page.locator(MENU)).to_be_visible()
    expect(admin_page.locator(IKONA)).to_be_hidden()
    assert not _zwiniete(admin_page)
    assert _w_jednym_wierszu(admin_page)


def test_duza_czcionka_zwija_menu_do_ikony(
    channels_live_server, admin_page: Page, uczelnia
):
    _otworz(admin_page, channels_live_server.url)
    admin_page.add_style_tag(content=DUZA_CZCIONKA)

    # Pasek zmienił wysokość (pozycje w drugim wierszu) → zwinięty.
    admin_page.wait_for_function(
        "document.documentElement.classList.contains('bpp-menu-zwiniete')"
    )
    expect(admin_page.locator(IKONA)).to_be_visible()
    expect(admin_page.locator(MENU)).to_be_hidden()

    # Ikona otwiera akordeon: pozycje jedna pod drugą, na całą szerokość.
    admin_page.locator(IKONA).click()
    expect(admin_page.locator(MENU)).to_be_visible()
    lewe = admin_page.evaluate(
        """sel => [...document.querySelectorAll(sel)]
            .map(e => e.getBoundingClientRect())
            .filter(r => r.width > 0)
            .map(r => Math.round(r.left))""",
        POZYCJE,
    )
    assert len(set(lewe)) == 1, lewe

    # Pozycja z podmenu rozwija je pod sobą (akordeon), nie obok.
    redagowanie = admin_page.locator(POZYCJE).filter(
        has=admin_page.locator("xpath=./a[contains(., 'redagowanie')]")
    )
    redagowanie.locator("> a").click()
    podmenu = redagowanie.locator("> .menu-columns-wrapper")
    expect(podmenu).to_be_visible()
    gora_podmenu = podmenu.evaluate("e => e.getBoundingClientRect().top")
    dol_pozycji = redagowanie.locator("> a").evaluate(
        "e => e.getBoundingClientRect().bottom"
    )
    assert gora_podmenu >= dol_pozycji - 1

    # Zapamiętane na kolejne strony.
    pomiary = json.loads(
        admin_page.evaluate("localStorage.getItem('bpp-menu-zwiniete')")
    )
    assert any(w.get("zawija", 0) >= 1280 for w in pomiary.values()), pomiary


def test_po_poszerzeniu_okna_menu_wraca_na_pasek(
    channels_live_server, admin_page: Page, uczelnia
):
    _otworz(admin_page, channels_live_server.url)
    styl = admin_page.add_style_tag(content=DUZA_CZCIONKA)
    admin_page.wait_for_function(
        "document.documentElement.classList.contains('bpp-menu-zwiniete')"
    )

    styl.evaluate("e => e.remove()")
    admin_page.set_viewport_size({"width": 1600, "height": 900})
    admin_page.wait_for_function(
        "!document.documentElement.classList.contains('bpp-menu-zwiniete')"
    )
    expect(admin_page.locator(MENU)).to_be_visible()
    expect(admin_page.locator(IKONA)).to_be_hidden()
    assert _w_jednym_wierszu(admin_page)


def test_przewidywanie_na_kolejnej_stronie(
    channels_live_server, admin_page: Page, uczelnia
):
    """Zapamiętany pomiar ustawia klasę już w <head> (bez mignięcia
    szerokiego paska); błędne przewidywanie poprawia pomiar tuż za paskiem,
    jeszcze przed DOMContentLoaded."""
    _otworz(admin_page, channels_live_server.url, 1600)
    # Przed skryptami strony — inaczej pomiar zdążyłby nadpisać wpis.
    admin_page.add_init_script(
        """localStorage.setItem('bpp-menu-zwiniete',
            JSON.stringify({pl: {zawija: 5000}}));
        window.__klasy = [];
        // Zmiany klasy w jednym zadaniu łączą się w jedno wywołanie
        // obserwatora — stąd poprzednie wartości (oldValue) z każdego zapisu.
        new MutationObserver((zapisy) => zapisy.forEach((z) => z.target
            === document.documentElement && window.__klasy.push(
            (z.oldValue || "").includes("bpp-menu-zwiniete")
        // Skrypt startuje, zanim powstanie <html> — obserwuj cały dokument.
        ))).observe(document, {attributeFilter: ["class"],
            attributeOldValue: true, subtree: true});
        document.addEventListener("DOMContentLoaded", () => {
            window.__zwinieteNaStarcie =
                document.documentElement.classList.contains("bpp-menu-zwiniete");
        });"""
    )
    admin_page.reload()
    wait_for_page_load(admin_page)
    assert True in admin_page.evaluate("window.__klasy")
    assert admin_page.evaluate("window.__zwinieteNaStarcie") is False
    expect(admin_page.locator(MENU)).to_be_visible()
    expect(admin_page.locator(IKONA)).to_be_hidden()


def test_telefon_bez_klasy_zwiniecia(channels_live_server, admin_page: Page, uczelnia):
    _otworz(admin_page, channels_live_server.url, 400)
    expect(admin_page.locator(IKONA)).to_be_visible()
    expect(admin_page.locator(MENU)).to_be_hidden()
    assert not _zwiniete(admin_page)


def test_tablet_1080_menu_admina_zwiniete(
    channels_live_server, admin_page: Page, uczelnia
):
    """Przy 1080 px pasek redaktora (dużo pozycji) zwija się albo mieści
    w jednym wierszu — zależnie od czcionek w systemie; nigdy dwa wiersze."""
    _otworz(admin_page, channels_live_server.url, 1080)
    if _zwiniete(admin_page):
        expect(admin_page.locator(IKONA)).to_be_visible()
    else:
        assert _w_jednym_wierszu(admin_page)


def test_waski_tablet_menu_admina_zwiniete(
    channels_live_server, admin_page: Page, uczelnia
):
    """Przy 800 px pasek redaktora nie mieści się przy żadnych czcionkach."""
    _otworz(admin_page, channels_live_server.url, 800)
    admin_page.wait_for_function(
        "document.documentElement.classList.contains('bpp-menu-zwiniete')"
    )
    expect(admin_page.locator(IKONA)).to_be_visible()


def test_zwezenie_do_telefonu_nie_otwiera_menu(
    channels_live_server, admin_page: Page, uczelnia
):
    """Zwinięte menu przy zwężeniu okna do telefonu zostaje zamknięte.

    Przejście przez próg 640 px zdejmuje klasę zwinięcia; skrypt czyścił
    wtedy `display` paska, który Foundation właśnie schował — menu
    otwierało się samo, bez stuknięcia w ikonę.
    """
    _otworz(admin_page, channels_live_server.url, 800)
    admin_page.wait_for_function(
        "document.documentElement.classList.contains('bpp-menu-zwiniete')"
    )
    expect(admin_page.locator(MENU)).to_be_hidden()

    admin_page.set_viewport_size({"width": 400, "height": 900})
    admin_page.wait_for_function(
        "!document.documentElement.classList.contains('bpp-menu-zwiniete')"
    )
    expect(admin_page.locator(IKONA)).to_be_visible()
    expect(admin_page.locator(MENU)).to_be_hidden()


def test_zwiniete_menu_nie_rozwija_sekcji_najechaniem(
    channels_live_server, admin_page: Page, uczelnia
):
    """Akordeon rozwija sekcję kliknięciem, nie najechaniem myszą."""
    _otworz(admin_page, channels_live_server.url, 800)
    admin_page.wait_for_function(
        "document.documentElement.classList.contains('bpp-menu-zwiniete')"
    )
    admin_page.locator(IKONA).click()
    expect(admin_page.locator(MENU)).to_be_visible()
    for nazwa in ("raporty", "ewaluacja", "integracje", "konto"):
        li = admin_page.locator(POZYCJE).filter(
            has=admin_page.locator(f"xpath=./a[contains(., '{nazwa}')]")
        )
        li.locator("> a").hover()
        admin_page.wait_for_timeout(300)
        otwarte = admin_page.evaluate(
            """sel => [...document.querySelectorAll(sel)].filter(li => {
                const s = li.querySelector(':scope > ul, :scope > .menu-columns-wrapper');
                return s && s.getBoundingClientRect().height > 0;
            }).length""",
            POZYCJE,
        )
        assert otwarte == 0, nazwa


def test_szerokie_podmenu_pod_swoja_pozycja(
    channels_live_server, admin_page: Page, uczelnia
):
    """Blok wielokolumnowy wyśrodkowany pod pozycją, dosunięty do okna."""
    _otworz(admin_page, channels_live_server.url, 1600)
    szerokosc_okna = 1600
    for nazwa in ("ewaluacja", "integracje", "redagowanie"):
        li = admin_page.locator(POZYCJE).filter(
            has=admin_page.locator(f"xpath=./a[contains(., '{nazwa}')]")
        )
        li.locator("> a").hover()
        blok = li.locator("> .menu-columns-wrapper")
        expect(blok).to_be_visible()
        admin_page.wait_for_timeout(300)
        b = blok.bounding_box()
        p = li.bounding_box()
        assert b["x"] >= 0 and b["x"] + b["width"] <= szerokosc_okna, nazwa
        srodek_bloku = b["x"] + b["width"] / 2
        srodek_pozycji = p["x"] + p["width"] / 2
        dosuniety = b["x"] + b["width"] >= szerokosc_okna - 10 or b["x"] <= 10
        assert abs(srodek_bloku - srodek_pozycji) <= 2 or dosuniety, nazwa
