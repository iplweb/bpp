"""FD#626: menu górne strony publicznej na ekranie dotykowym.

Na telefonie nie ma najechania kursorem. Podmenu wielokolumnowe („operacje”,
„ewaluacja”, „PBN”; dziś „redagowanie”, „integracje”) otwierał wyłącznie ``:hover`` i skrypt na ``mouseenter``,
czyli to, co przeglądarka „dorobi” po stuknięciu. Skutki:

* stuknięcie tej samej pozycji drugi raz nie zamykało podmenu,
* po otwarciu podmenu wielokolumnowego zwykłe podmenu („redagowanie”,
  „konto”) otwierały się niewidoczne — skrypt myszy zostawiał im w atrybucie
  ``style`` ukrycie, które wygrywało z klasą ``is-active``,
* na telefonie blok wielokolumnowy był przypięty do swojej pozycji i wystawał
  poza ekran (druga kolumna „ewaluacji” ucięta),
* podmenu wyższe niż ekran wychodziło poza jego dolną krawędź.

Teraz dotyk ma własną ścieżkę (``src/bpp/static/bpp/js/top-bar-menu.js``):
stuknięcie przełącza klasę ``is-active``, stuknięcie obok ją zdejmuje.

Emulacja dotyku w Chromium (``has_touch``/``is_mobile``) to nie to samo, co
Safari na iPhonie — te testy pilnują logiki skryptu i układu, a nie
zachowania konkretnej przeglądarki.
"""

import json
import re

import pytest
from playwright.sync_api import Page, expect

from django_bpp.playwright_util import wait_for_page_load

TELEFON = dict(
    viewport={"width": 393, "height": 659},
    device_scale_factor=2,
    is_mobile=True,
    has_touch=True,
)
TABLET = dict(
    viewport={"width": 1080, "height": 810},
    device_scale_factor=2,
    is_mobile=True,
    has_touch=True,
)

# Pozycje samego menu — bez list przełącznika języka, pigułki trybu
# kolorów i ułatwień dostępu (.bpp-pigulka-miejsce), które też są
# ul.dropdown.menu, a przełącznik języka ma w li dwa odnośniki.
POZYCJE_MENU = "#example-menu .top-bar-left > ul.dropdown.menu > li"
PODMENU = "xpath=./ul | ./div"
# Dłużej niż opóźnione chowanie podmenu po zjechaniu kursorem (500 ms):
# podmenu otwarte dotykiem ma po tym czasie nadal być otwarte.
PO_CZASIE_CHOWANIA_MS = 900


def _otworz_strone(page: Page, url: str) -> None:
    page.goto(url + "/")
    wait_for_page_load(page)
    page.evaluate("if (typeof Cookielaw !== 'undefined') { Cookielaw.accept(); }")
    wait_for_page_load(page)
    # Menu ukryte do inicjalizacji Foundation (klasa bpp-js-init).
    page.wait_for_function(
        "() => !document.documentElement.classList.contains('bpp-js-init')"
    )
    ikona = page.locator(".title-bar .menu-icon")
    if ikona.is_visible():
        ikona.tap()
    page.locator("#example-menu").wait_for(state="visible")
    _czekaj_na_koniec_animacji(page)


def _stuknij_pasek_tytulowy_obok(page: Page) -> None:
    """Stuknięcie w puste miejsce paska tytułowego — między napisem „Menu”
    (który sam przełącza menu) a przyciskami po prawej."""
    x, y = page.evaluate(
        """() => {
        const napis = document.querySelector('.title-bar .title-bar-title')
            .getBoundingClientRect();
        const prawe = document.querySelector('.title-bar .bpp-pigulka-miejsce')
            .getBoundingClientRect();
        return [(napis.right + prawe.left) / 2, napis.top + napis.height / 2];
    }"""
    )
    page.touchscreen.tap(x, y)


# Animacje menu na telefonie (top-bar-menu-animacja.js i przejścia CSS
# w menu) — dopiero po nich wymiary i położenie pozycji są ostateczne.
ANIMACJE_MENU = """() => document.getAnimations().filter((a) => {
    const cel = a.effect && a.effect.target;
    return cel && cel.closest && cel.closest('#example-menu')
        && a.playState === 'running';
})"""


def _czekaj_na_koniec_animacji(page: Page) -> None:
    page.wait_for_function(f"() => ({ANIMACJE_MENU})().length === 0")


def _pozycja(page: Page, nazwa: str):
    return page.locator(POZYCJE_MENU).filter(
        has=page.locator(f"xpath=./a[contains(normalize-space(.), '{nazwa}')]")
    )


def _stuknij(pozycja) -> None:
    pozycja.locator("> a").tap()


def _podmenu(pozycja):
    return pozycja.locator(PODMENU).first


def _oczekuj_otwarte(podmenu) -> None:
    expect(podmenu).to_be_visible()
    expect(podmenu).to_have_css("opacity", "1")
    _czekaj_na_koniec_animacji(podmenu.page)


def _oczekuj_zamkniete(podmenu) -> None:
    expect(podmenu).to_be_hidden()
    _czekaj_na_koniec_animacji(podmenu.page)


def _linki_poza_ekranem(podmenu) -> list[str]:
    return podmenu.evaluate(
        """(e) => {
            const szer = document.documentElement.clientWidth;
            return [...e.querySelectorAll('a')].filter((a) => {
                const r = a.getBoundingClientRect();
                return r.left < 0 || r.right > szer + 1;
            }).map((a) => a.textContent.trim());
        }"""
    )


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_menu_wielokolumnowe_miesci_sie_i_da_sie_wybrac_pozycje(
    channels_live_server, admin_page: Page, uczelnia
):
    _otworz_strone(admin_page, channels_live_server.url)

    ewaluacja = _pozycja(admin_page, "ewaluacja")
    _stuknij(ewaluacja)
    podmenu = _podmenu(ewaluacja)
    _oczekuj_otwarte(podmenu)

    # Stuknięcie nie może otworzyć podmenu tylko na chwilę.
    admin_page.wait_for_timeout(PO_CZASIE_CHOWANIA_MS)
    _oczekuj_otwarte(podmenu)

    # Wszystkie pozycje (obie kolumny) mieszczą się na szerokość ekranu...
    assert _linki_poza_ekranem(podmenu) == []
    # ...a menu nie wychodzi poniżej ekranu (reszta przewija się w nim).
    dol = admin_page.locator("#example-menu").evaluate(
        "e => e.getBoundingClientRect().bottom"
    )
    assert dol <= TELEFON["viewport"]["height"] + 1

    # Ostatnia pozycja drugiej kolumny: trzeba do niej przewinąć menu.
    link = podmenu.locator("ul.column-2 li a").last
    cel = link.get_attribute("href")
    link.tap()
    admin_page.wait_for_url(f"**{cel}")


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_stukniecie_obok_i_ponowne_stukniecie_zamyka_menu(
    channels_live_server, admin_page: Page, uczelnia
):
    _otworz_strone(admin_page, channels_live_server.url)

    wielokolumnowe = _pozycja(admin_page, "redagowanie")
    podmenu = _podmenu(wielokolumnowe)

    _stuknij(wielokolumnowe)
    _oczekuj_otwarte(podmenu)
    expect(wielokolumnowe.locator("> a")).to_have_attribute("aria-expanded", "true")

    # Stuknięcie poza menu (puste miejsce paska tytułowego) zamyka.
    _stuknij_pasek_tytulowy_obok(admin_page)
    _oczekuj_zamkniete(podmenu)
    expect(wielokolumnowe.locator("> a")).to_have_attribute("aria-expanded", "false")

    # Ponowne stuknięcie tej samej pozycji: otwiera, potem zamyka.
    _stuknij(wielokolumnowe)
    _oczekuj_otwarte(podmenu)
    _stuknij(wielokolumnowe)
    _oczekuj_zamkniete(podmenu)


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_po_menu_wielokolumnowym_dziala_zwykle_podmenu(
    channels_live_server, admin_page: Page, uczelnia
):
    _otworz_strone(admin_page, channels_live_server.url)

    wielokolumnowe = _pozycja(admin_page, "redagowanie")
    konto = _pozycja(admin_page, "konto")

    _stuknij(wielokolumnowe)
    _oczekuj_otwarte(_podmenu(wielokolumnowe))

    # Zwykłe podmenu (Foundation) otwiera się widoczne, a poprzednie znika.
    _stuknij(konto)
    _oczekuj_otwarte(_podmenu(konto))
    _oczekuj_zamkniete(_podmenu(wielokolumnowe))

    # ...i w drugą stronę.
    _stuknij(wielokolumnowe)
    _oczekuj_otwarte(_podmenu(wielokolumnowe))
    _oczekuj_zamkniete(_podmenu(konto))

    _stuknij(konto)
    link = _podmenu(konto).locator("a", has_text="mój profil")
    cel = link.get_attribute("href")
    link.tap()
    admin_page.wait_for_url(f"**{cel}")


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_zwykle_podmenu_zamyka_ponowne_stukniecie_i_stukniecie_obok(
    channels_live_server, admin_page: Page, uczelnia
):
    """Zwykłe podmenu obsługuje Foundation. Domyślnie drugie stuknięcie
    pozycji „szło za linkiem” (``href="#"``) i zostawiało podmenu otwarte."""
    _otworz_strone(admin_page, channels_live_server.url)

    przegladaj = _pozycja(admin_page, "przeglądaj")
    podmenu = _podmenu(przegladaj)

    _stuknij(przegladaj)
    _oczekuj_otwarte(podmenu)
    admin_page.wait_for_timeout(PO_CZASIE_CHOWANIA_MS)
    _oczekuj_otwarte(podmenu)

    _stuknij(przegladaj)
    _oczekuj_zamkniete(podmenu)
    assert not admin_page.url.endswith("#")

    _stuknij(przegladaj)
    _oczekuj_otwarte(podmenu)
    _stuknij_pasek_tytulowy_obok(admin_page)
    _oczekuj_zamkniete(podmenu)

    _stuknij(przegladaj)
    link = podmenu.locator("a", has_text="autorzy")
    cel = link.get_attribute("href")
    link.tap()
    admin_page.wait_for_url(f"**{cel}")


@pytest.mark.browser_context_args(**TABLET)
def test_tablet_stukniecie_pozycji_nie_przewija_strony_na_gore(
    channels_live_server, admin_page: Page, uczelnia
):
    """Pozycje z podmenu mają ``href="#"`` — kliknięcie przewijało stronę
    na samą górę, gubiąc miejsce, w którym był czytelnik. Na szerokim
    ekranie pasek menu jest przyklejony, więc da się go stuknąć także po
    przewinięciu strony."""
    _otworz_strone(admin_page, channels_live_server.url)
    # Strona główna pustej bazy bywa niższa niż ekran — wymuś przewijanie.
    admin_page.evaluate(
        "document.body.style.minHeight = '3000px'; window.scrollTo(0, 300);"
    )
    przed = admin_page.evaluate("window.scrollY")
    assert przed > 0

    # Blok wielokolumnowy i zwykłe podmenu; każde otwarte i zamknięte.
    for nazwa in ("redagowanie", "konto"):
        pozycja = _pozycja(admin_page, nazwa)
        _stuknij(pozycja)
        _oczekuj_otwarte(_podmenu(pozycja))
        _stuknij(pozycja)
        _oczekuj_zamkniete(_podmenu(pozycja))
        admin_page.wait_for_timeout(300)

        assert admin_page.evaluate("window.scrollY") == przed, nazwa
        assert not admin_page.url.endswith("#"), nazwa


# Szeroki tablet poziomo (iPad Pro 12,9"): pasek admina mieści się w jednym
# wierszu. Przy 1080 px już nie — menu zwija się do ikony (top-bar-zwijanie.js,
# test_top_bar_menu_zwijanie.py).
TABLET_SZEROKI = dict(
    viewport={"width": 1366, "height": 1024},
    device_scale_factor=2,
    is_mobile=True,
    has_touch=True,
)


@pytest.mark.browser_context_args(**TABLET_SZEROKI)
def test_tablet_menu_wielokolumnowe_na_dotyku(
    channels_live_server, admin_page: Page, uczelnia
):
    """Szeroki ekran dotykowy: pasek jak na komputerze (bez ikony menu),
    podmenu wielokolumnowe obok siebie — ale otwierane stuknięciem."""
    _otworz_strone(admin_page, channels_live_server.url)
    expect(admin_page.locator(".title-bar .menu-icon")).to_be_hidden()

    wielokolumnowe = _pozycja(admin_page, "redagowanie")
    podmenu = _podmenu(wielokolumnowe)

    _stuknij(wielokolumnowe)
    _oczekuj_otwarte(podmenu)
    admin_page.wait_for_timeout(PO_CZASIE_CHOWANIA_MS)
    _oczekuj_otwarte(podmenu)
    assert _linki_poza_ekranem(podmenu) == []

    # Dwie kolumny obok siebie, nie jedna pod drugą.
    k1 = podmenu.locator("ul.column-1").bounding_box()
    k2 = podmenu.locator("ul.column-2").bounding_box()
    assert k2["x"] >= k1["x"] + k1["width"] - 1

    _stuknij(wielokolumnowe)
    _oczekuj_zamkniete(podmenu)

    _stuknij(wielokolumnowe)
    link = podmenu.locator("a", has_text="import dyscyplin")
    cel = link.get_attribute("href")
    link.tap()
    admin_page.wait_for_url(f"**{cel}")


def test_komputer_mysz_otwiera_i_chowa_menu_jak_dotad(
    channels_live_server, admin_page: Page, uczelnia
):
    """Strażnik: ścieżka myszy bez zmian — najechanie otwiera podmenu (zwykłe
    i wielokolumnowe), przejście na sąsiednią pozycję przełącza je od razu,
    zjechanie kursorem chowa, a kliknięcie pozycji w środku działa."""
    admin_page.set_viewport_size({"width": 1400, "height": 900})
    _otworz_strone(admin_page, channels_live_server.url)

    wielokolumnowe = _pozycja(admin_page, "redagowanie")
    konto = _pozycja(admin_page, "konto")

    wielokolumnowe.locator("> a").hover()
    _oczekuj_otwarte(_podmenu(wielokolumnowe))

    konto.locator("> a").hover()
    _oczekuj_otwarte(_podmenu(konto))
    _oczekuj_zamkniete(_podmenu(wielokolumnowe))

    wielokolumnowe.locator("> a").hover()
    _oczekuj_otwarte(_podmenu(wielokolumnowe))
    _oczekuj_zamkniete(_podmenu(konto))

    # Kursor nad podmenu: zostaje otwarte dłużej niż czas chowania.
    _podmenu(wielokolumnowe).locator("a", has_text="import dyscyplin").hover()
    admin_page.wait_for_timeout(PO_CZASIE_CHOWANIA_MS)
    _oczekuj_otwarte(_podmenu(wielokolumnowe))

    # Zjechanie kursorem z menu chowa podmenu — ale dopiero po chwili
    # (500 ms), żeby nie znikało przy przypadkowym zjechaniu z krawędzi.
    admin_page.mouse.move(700, 850)
    admin_page.wait_for_timeout(250)
    _oczekuj_otwarte(_podmenu(wielokolumnowe))
    _oczekuj_zamkniete(_podmenu(wielokolumnowe))

    # Kliknięcie samej pozycji nie przewija strony i nie zmienia adresu.
    wielokolumnowe.locator("> a").click()
    konto.locator("> a").click()
    assert not admin_page.url.endswith("#")

    wielokolumnowe.locator("> a").hover()
    link = _podmenu(wielokolumnowe).locator("a", has_text="import dyscyplin")
    cel = link.get_attribute("href")
    link.click()
    admin_page.wait_for_url(f"**{cel}")


def _kolumny_wg_polozenia(podmenu, os: str) -> list[str]:
    """Nagłówki kolumn w kolejności widocznej na ekranie (os: "x" albo "y")."""
    kolumny = [
        (k.bounding_box()[os], k.locator(".menu-naglowek").text_content().strip())
        for k in podmenu.locator("> ul").all()
    ]
    return [naglowek for _, naglowek in sorted(kolumny)]


def test_komputer_rekordy_pod_kursorem_w_srodkowej_kolumnie(
    channels_live_server, admin_page: Page, uczelnia
):
    """Blok „redagowanie” otwiera się wyśrodkowany pod swoją pozycją, więc
    „Rekordy” (najczęściej używane) są w środku: kursor jedzie prosto w dół."""
    admin_page.set_viewport_size({"width": 1440, "height": 900})
    _otworz_strone(admin_page, channels_live_server.url)

    pozycja = _pozycja(admin_page, "redagowanie")
    podmenu = _podmenu(pozycja)
    pozycja.locator("> a").hover()
    _oczekuj_otwarte(podmenu)

    assert _kolumny_wg_polozenia(podmenu, "x") == [
        "Importy",
        "Rekordy",
        "Porządki w danych",
    ]
    rekordy = podmenu.locator("> ul.menu-kolumna-glowna")
    link = pozycja.locator("> a").bounding_box()
    srodek = link["x"] + link["width"] / 2
    kolumna = rekordy.bounding_box()
    assert kolumna["x"] < srodek < kolumna["x"] + kolumna["width"]
    # Prosta linia między kolumnami, bez zaokrągleń w środku bloku.
    expect(rekordy).to_have_css("border-radius", "0px")


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_rekordy_pierwsze_w_redagowaniu(
    channels_live_server, admin_page: Page, uczelnia
):
    """Kolumny jedna pod drugą: „Rekordy” na górze, nie pod importami."""
    _otworz_strone(admin_page, channels_live_server.url)

    pozycja = _pozycja(admin_page, "redagowanie")
    _stuknij(pozycja)
    _oczekuj_otwarte(_podmenu(pozycja))

    assert _kolumny_wg_polozenia(_podmenu(pozycja), "y") == [
        "Rekordy",
        "Importy",
        "Porządki w danych",
    ]


def test_komputer_enter_otwiera_menu_wielokolumnowe(
    channels_live_server, admin_page: Page, uczelnia
):
    """Klawiatura: Enter na pozycji z blokiem wielokolumnowym otwiera go
    (i nie zamyka w tym samym kliknięciu), drugi Enter zamyka."""
    admin_page.set_viewport_size({"width": 1400, "height": 900})
    _otworz_strone(admin_page, channels_live_server.url)
    # Kursor z dala od menu, żeby nie mieszał się :hover.
    admin_page.mouse.move(700, 850)

    wielokolumnowe = _pozycja(admin_page, "redagowanie")
    podmenu = _podmenu(wielokolumnowe)
    link = wielokolumnowe.locator("> a")

    link.focus()
    admin_page.keyboard.press("Enter")
    _oczekuj_otwarte(podmenu)
    expect(link).to_have_attribute("aria-expanded", "true")
    admin_page.wait_for_timeout(PO_CZASIE_CHOWANIA_MS)
    _oczekuj_otwarte(podmenu)

    admin_page.keyboard.press("Enter")
    _oczekuj_zamkniete(podmenu)
    expect(link).to_have_attribute("aria-expanded", "false")


# --- uwagi po obejrzeniu na telefonie i tablecie

# Telefon poziomo i tablet pionowo: pasek menu rozwinięty jak na komputerze,
# ale okno wąskie — blok wielokolumnowy pozycji ze środka paska nie mieści
# się ani w prawo, ani w lewo od niej.
TELEFON_POZIOMO = dict(
    viewport={"width": 852, "height": 393},
    device_scale_factor=2,
    is_mobile=True,
    has_touch=True,
)
TABLET_PIONOWO = dict(
    viewport={"width": 820, "height": 1180},
    device_scale_factor=2,
    is_mobile=True,
    has_touch=True,
)


def _poza_oknem(podmenu) -> bool:
    return podmenu.evaluate(
        """(e) => {
            const r = e.getBoundingClientRect();
            return r.left < 0 || r.right > document.documentElement.clientWidth + 1;
        }"""
    )


def _wszystkie_podmenu_w_oknie(page: Page) -> list[str]:
    """Stuknij po kolei każdą pozycję z podmenu; zwróć nazwy tych, których
    podmenu wystaje poza okno."""
    wystajace = []
    pozycje = page.locator(POZYCJE_MENU)
    for nr in range(pozycje.count()):
        pozycja = pozycje.nth(nr)
        podmenu = pozycja.locator(PODMENU)
        if podmenu.count() == 0 or not pozycja.locator("> a").is_visible():
            continue
        _stuknij(pozycja)
        _oczekuj_otwarte(podmenu.first)
        if _poza_oknem(podmenu.first):
            wystajace.append(" ".join(pozycja.locator("> a").inner_text().split()))
        _stuknij(pozycja)
        _oczekuj_zamkniete(podmenu.first)
    return wystajace


@pytest.mark.browser_context_args(**TELEFON_POZIOMO)
def test_telefon_poziomo_zadne_podmenu_nie_wystaje_poza_ekran(
    channels_live_server, admin_page: Page, uczelnia
):
    """„ewaluacja” otwierała się w prawo i była ucięta: skrypt porównywał
    blok z ``window.innerWidth``, a ten na telefonie rośnie razem z blokiem
    wystającym poza ekran — więc blok „mieścił się” zawsze."""
    _otworz_strone(admin_page, channels_live_server.url)
    expect(_pozycja(admin_page, "ewaluacja")).to_be_visible()

    assert _wszystkie_podmenu_w_oknie(admin_page) == []


@pytest.mark.browser_context_args(**TABLET_PIONOWO)
def test_tablet_pionowo_zadne_podmenu_nie_wystaje_poza_ekran(
    channels_live_server, admin_page: Page, uczelnia
):
    _otworz_strone(admin_page, channels_live_server.url)
    expect(_pozycja(admin_page, "ewaluacja")).to_be_visible()

    assert _wszystkie_podmenu_w_oknie(admin_page) == []


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_kazde_podmenu_ma_cala_szerokosc(
    channels_live_server, admin_page: Page, uczelnia
):
    """Wcześniej blok wielokolumnowy zajmował całą szerokość, a zwykłe
    podmenu otwierało się wąsko pod swoją pozycją — wyglądało to jak błąd."""
    _otworz_strone(admin_page, channels_live_server.url)

    szerokosci = {}
    for nazwa in ("szukaj", "ewaluacja", "konto"):
        pozycja = _pozycja(admin_page, nazwa)
        _stuknij(pozycja)
        podmenu = _podmenu(pozycja)
        _oczekuj_otwarte(podmenu)
        szerokosci[nazwa] = round(
            podmenu.evaluate("e => e.getBoundingClientRect().width")
        )
        assert not _poza_oknem(podmenu)
        _stuknij(pozycja)
        _oczekuj_zamkniete(podmenu)

    assert len(set(szerokosci.values())) == 1, szerokosci
    assert szerokosci["szukaj"] > 0.9 * TELEFON["viewport"]["width"]


def _podpowiedz_klawisza_widoczna(page: Page) -> bool:
    return page.evaluate(
        "() => getComputedStyle(document.querySelector('.search-hint')).display"
        " !== 'none'"
    )


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_bez_podpowiedzi_klawisza_w_szybkim_wyszukiwaniu(
    channels_live_server, admin_page: Page, uczelnia
):
    """„Naciśnij / aby szukać” — na telefonie nie ma klawisza „/”."""
    _otworz_strone(admin_page, channels_live_server.url)

    assert not _podpowiedz_klawisza_widoczna(admin_page)


@pytest.mark.browser_context_args(**TABLET)
def test_tablet_ma_podpowiedz_klawisza_w_szybkim_wyszukiwaniu(
    channels_live_server, admin_page: Page, uczelnia
):
    """Tablet bywa z klawiaturą — podpowiedź zostaje."""
    _otworz_strone(admin_page, channels_live_server.url)

    assert _podpowiedz_klawisza_widoczna(admin_page)


# --- akordeon na telefonie


def _prostokat(lokator) -> dict:
    return lokator.evaluate(
        """(e) => {
            const r = e.getBoundingClientRect();
            return {left: r.left, right: r.right, top: r.top, bottom: r.bottom};
        }"""
    )


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_menu_jest_akordeonem(channels_live_server, admin_page: Page, uczelnia):
    """Po stuknięciu „Menu” pozycje stoją jedna pod drugą na całą szerokość
    (wcześniej układały się obok siebie w kratkę), a stuknięcie pozycji
    rozwija jej podmenu POD nią — kolejne pozycje zjeżdżają w dół, zamiast
    być przykryte panelem."""
    _otworz_strone(admin_page, channels_live_server.url)

    pozycje = [
        _prostokat(li.locator("> a"))
        for li in admin_page.locator(POZYCJE_MENU).all()
        if li.locator("> a").is_visible()
    ]
    assert len(pozycje) > 3
    szerokosc = TELEFON["viewport"]["width"]
    for poprzednia, nastepna in zip(pozycje, pozycje[1:], strict=False):
        assert nastepna["top"] >= poprzednia["bottom"] - 1
        assert abs(nastepna["left"] - poprzednia["left"]) <= 1
    for r in pozycje:
        assert r["right"] - r["left"] > 0.9 * szerokosc
        assert r["bottom"] - r["top"] >= 44

    przegladaj = _pozycja(admin_page, "przeglądaj")
    raporty = _pozycja(admin_page, "raporty")
    podmenu = _podmenu(przegladaj)
    raporty_przed = _prostokat(raporty)

    _stuknij(przegladaj)
    _oczekuj_otwarte(podmenu)
    rozwiniete = _prostokat(podmenu)
    assert rozwiniete["top"] >= _prostokat(przegladaj.locator("> a"))["bottom"] - 1
    # Następna pozycja zjechała pod rozwinięte podmenu.
    assert _prostokat(raporty)["top"] >= rozwiniete["bottom"] - 1
    # Pozycje podmenu wygodne do stuknięcia palcem.
    wysokosci = podmenu.locator("a").evaluate_all(
        "(a) => a.map((e) => e.getBoundingClientRect().height)"
    )
    assert wysokosci and min(wysokosci) >= 44, wysokosci

    # Ponowne stuknięcie zwija; reszta wraca na miejsce.
    _stuknij(przegladaj)
    _oczekuj_zamkniete(podmenu)
    assert abs(_prostokat(raporty)["top"] - raporty_przed["top"]) <= 1

    # Blok wielokolumnowy też rozwija się pod swoją pozycją.
    ewaluacja = _pozycja(admin_page, "ewaluacja")
    _stuknij(ewaluacja)
    blok = _podmenu(ewaluacja)
    _oczekuj_otwarte(blok)
    assert _prostokat(blok)["top"] >= _prostokat(ewaluacja.locator("> a"))["bottom"] - 1
    _stuknij(ewaluacja)
    _oczekuj_zamkniete(blok)


def _animacje_podmenu(podmenu) -> int:
    return podmenu.evaluate("(e) => e.getAnimations().length")


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_akordeon_rozwija_i_zwija_sie_z_animacja(
    channels_live_server, admin_page: Page, uczelnia
):
    """Rozwijanie i zwijanie podmenu oraz całego menu jest animowane —
    wysokość zmienia się płynnie, a zwijane podmenu znika dopiero po
    animacji (nie dostaje od razu ``display: none``)."""
    _otworz_strone(admin_page, channels_live_server.url)
    # Animacje 10× wolniej — sprawdzenia „w trakcie” nie zależą od tego,
    # jak szybko odpowiada obciążona maszyna.
    cdp = admin_page.context.new_cdp_session(admin_page)
    cdp.send("Animation.enable")
    cdp.send("Animation.setPlaybackRate", {"playbackRate": 0.1})
    przegladaj = _pozycja(admin_page, "przeglądaj")
    podmenu = _podmenu(przegladaj)

    _stuknij(przegladaj)
    assert _animacje_podmenu(podmenu) > 0
    _oczekuj_otwarte(podmenu)
    pelna = _prostokat(podmenu)["bottom"] - _prostokat(podmenu)["top"]

    # Zwijanie: zaraz po stuknięciu podmenu jest jeszcze widoczne
    # i niższe niż rozwinięte, a po animacji znika.
    _stuknij(przegladaj)
    assert _animacje_podmenu(podmenu) > 0
    expect(przegladaj).to_have_class(re.compile(r"\bbpp-zwijanie\b"))
    admin_page.wait_for_timeout(500)  # ok. 1/5 animacji przy 10× wolniej
    assert podmenu.evaluate("(e) => getComputedStyle(e).display") == "block"
    assert 0 < _prostokat(podmenu)["bottom"] - _prostokat(podmenu)["top"] < pelna
    _oczekuj_zamkniete(podmenu)
    expect(przegladaj).not_to_have_class(re.compile(r"\bbpp-zwijanie\b"))

    # Całe menu: zamknięcie ikoną też jest animowane.
    menu = admin_page.locator("#example-menu")
    admin_page.locator(".title-bar .menu-icon").tap()
    assert menu.evaluate("(e) => e.getAnimations().length") > 0
    expect(menu).to_be_hidden()
    expect(admin_page.locator(".title-bar .menu-icon")).to_have_attribute(
        "aria-expanded", "false"
    )


@pytest.mark.browser_context_args(**TELEFON, reduced_motion="reduce")
def test_telefon_akordeon_bez_animacji_przy_ograniczonym_ruchu(
    channels_live_server, admin_page: Page, uczelnia
):
    """``prefers-reduced-motion: reduce``: podmenu rozwija się i zwija od
    razu, bez animacji."""
    _otworz_strone(admin_page, channels_live_server.url)
    przegladaj = _pozycja(admin_page, "przeglądaj")
    podmenu = _podmenu(przegladaj)

    _stuknij(przegladaj)
    assert _animacje_podmenu(podmenu) == 0
    _oczekuj_otwarte(podmenu)

    _stuknij(przegladaj)
    assert podmenu.evaluate("(e) => getComputedStyle(e).display") == "none"


# --- wybór pozycji prowadzącej do strony (telefon)

# Zapisuje w sessionStorage stan menu z chwili opuszczania strony (pagehide):
# czy menu i podmenu były jeszcze otwarte, a wybrana pozycja podświetlona.
ZAPISZ_STAN_PRZY_WYJSCIU = """(href) => {
    const a = document.querySelector(`#example-menu a[href="${href}"]`);
    window.addEventListener('pagehide', () => {
        const li = a.closest('li');
        sessionStorage.setItem('stan-menu', JSON.stringify({
            menu: getComputedStyle(document.getElementById('example-menu')).display,
            podmenu: getComputedStyle(a.closest('ul')).display,
            wybrane: li.classList.contains('bpp-wybrane'),
            busy: a.getAttribute('aria-busy'),
            pasek: getComputedStyle(li, '::after').content,
        }));
    });
}"""


def _przejdz_pozycja_i_odczytaj_stan(page: Page, link, przytrzymaj_ms=800) -> dict:
    """Stuknij link w menu; odpowiedź serwera wstrzymaj na chwilę (wolna
    strona) i zwróć stan menu z chwili opuszczania strony."""
    cel = link.get_attribute("href")
    # Strona główna pobiera kafle z wyprzedzeniem (speculationrules) — takie
    # żądanie omija przechwytywanie, a przejście nie czekałoby na serwer.
    page.evaluate(
        "document.querySelectorAll('script[type=speculationrules]')"
        ".forEach((s) => s.remove())"
    )
    page.evaluate(ZAPISZ_STAN_PRZY_WYJSCIU, cel)
    wstrzymane = []
    page.route(lambda url: url.endswith(cel), lambda route: wstrzymane.append(route))
    if page.viewport_size["width"] < 640:
        link.tap(no_wait_after=True)
    else:
        link.click(no_wait_after=True)
    page.wait_for_timeout(przytrzymaj_ms)
    assert wstrzymane, "przejście nie dotarło do serwera"
    wstrzymane[0].continue_()
    page.unroute_all()
    page.wait_for_url(f"**{cel}")
    return json.loads(page.evaluate("sessionStorage.getItem('stan-menu')"))


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_wybrana_pozycja_podswietlona_az_do_przejscia(
    channels_live_server, admin_page: Page, uczelnia
):
    """Po stuknięciu pozycji prowadzącej do strony menu się nie zamyka:
    wybrana pozycja jest podświetlona z paskiem postępu aż do opuszczenia
    strony (wcześniej Foundation od razu zwijało podmenu)."""
    _otworz_strone(admin_page, channels_live_server.url)
    przegladaj = _pozycja(admin_page, "przeglądaj")
    _stuknij(przegladaj)
    _oczekuj_otwarte(_podmenu(przegladaj))

    link = _podmenu(przegladaj).locator("a", has_text="autorzy")
    stan = _przejdz_pozycja_i_odczytaj_stan(admin_page, link)
    assert stan == {
        "menu": "flex",
        "podmenu": "block",
        "wybrane": True,
        "busy": "true",
        "pasek": '""',
    }


@pytest.mark.browser_context_args(**TELEFON)
def test_telefon_powrot_wstecz_zdejmuje_wybor_i_zamyka_menu(
    channels_live_server, admin_page: Page, uczelnia
):
    """Strona przywrócona z pamięci przeglądarki (bfcache, przycisk
    „Wstecz”) wraca bez podświetlonej pozycji i z zamkniętym menu."""
    _otworz_strone(admin_page, channels_live_server.url)
    przegladaj = _pozycja(admin_page, "przeglądaj")
    _stuknij(przegladaj)
    _oczekuj_otwarte(_podmenu(przegladaj))
    link = _podmenu(przegladaj).locator("a", has_text="autorzy")
    link.evaluate(
        "(a) => { a.closest('li').classList.add('bpp-wybrane');"
        " a.setAttribute('aria-busy', 'true'); }"
    )

    admin_page.evaluate(
        "window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))"
    )

    expect(admin_page.locator("#example-menu .bpp-wybrane")).to_have_count(0)
    expect(link).not_to_have_attribute("aria-busy", "true")
    expect(admin_page.locator("#example-menu")).to_be_hidden()
    expect(_podmenu(przegladaj)).to_be_hidden()
    expect(admin_page.locator(".title-bar .menu-icon")).to_have_attribute(
        "aria-expanded", "false"
    )


def test_komputer_wybrana_pozycja_bez_podswietlenia(
    channels_live_server, admin_page: Page, uczelnia
):
    """Na komputerze kliknięcie pozycji nie podświetla jej — ładowanie
    pokazuje sama przeglądarka."""
    admin_page.set_viewport_size({"width": 1280, "height": 800})
    _otworz_strone(admin_page, channels_live_server.url)
    przegladaj = _pozycja(admin_page, "przeglądaj")
    przegladaj.locator("> a").hover()
    _oczekuj_otwarte(_podmenu(przegladaj))

    link = _podmenu(przegladaj).locator("a", has_text="autorzy")
    stan = _przejdz_pozycja_i_odczytaj_stan(admin_page, link)
    assert stan["wybrane"] is False
    assert stan["busy"] is None
