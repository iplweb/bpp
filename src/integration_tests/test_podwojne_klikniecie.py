"""Podwójne kliknięcie na stronach publicznych i w redagowaniu: blokada
drugiego wysłania (bpp/js/blokada-wysylania.js)."""

import re

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Konferencja, Wydawnictwo_Zwarte
from django_bpp.playwright_util import wait_for_page_load

ADRES = "/__test-podwojne__/"


def _licz_zadania(page: Page, fragment, metoda="POST"):
    zadania = []
    page.on(
        "request",
        lambda r: (
            zadania.append(r) if r.method == metoda and fragment in r.url else None
        ),
    )
    return zadania


def _wstrzymuj(page: Page, fragment, metoda="POST"):
    """Odpowiedź serwera wstrzymana — jak przy wolnym zapisie."""
    wstrzymane = []
    page.route(
        f"**{fragment}*",
        lambda route: (
            wstrzymane.append(route)
            if route.request.method == metoda
            else route.fallback()
        ),
    )
    return wstrzymane


def _odpowiadaj_204(page: Page, fragment):
    """„Odpowiedź-plik”: strona zostaje."""
    page.route(
        f"**{fragment}*",
        lambda route: (
            route.fulfill(status=204)
            if route.request.method == "POST"
            else route.fallback()
        ),
    )


def _kliknij(lokator):
    """Klik bez czekania Playwrighta na aktywność i koniec nawigacji."""
    lokator.evaluate("b => b.click()")


def _kliknij_dwa_razy(page: Page, lokator):
    """Dwa osobne kliknięcia myszą w to samo miejsce, 250 ms po sobie."""
    lokator.scroll_into_view_if_needed()
    ramka = lokator.bounding_box()
    for _ in range(2):
        page.mouse.click(ramka["x"] + ramka["width"] / 2, ramka["y"] + 8)
        page.wait_for_timeout(250)


def _wstaw_formularz(page: Page, atrybuty="", przycisk="", adres=ADRES):
    page.evaluate(
        """([adres, atrybuty, przycisk]) => document.body.insertAdjacentHTML(
            "afterbegin",
            `<form id="proba" method="post" action="${adres}" ${atrybuty}>
             <input name="pole" value="1">
             <button name="ktory" value="a" ${przycisk}>Wyślij</button></form>`)""",
        [adres, atrybuty, przycisk],
    )
    return page.locator("#proba [name=ktory]")


@pytest.fixture
def strona(admin_page: Page, channels_live_server, uczelnia):
    """Strona publiczna; POST na ADRES nie opuszcza strony (204)."""
    admin_page.goto(channels_live_server.url + reverse("password_change"))
    wait_for_page_load(admin_page)
    _odpowiadaj_204(admin_page, ADRES)
    return admin_page


# --- prawdziwe formularze ------------------------------------------------


def test_publiczne_logowanie(
    page: Page, transactional_db, uczelnia, admin_user, request
):
    serwer = request.getfixturevalue("channels_live_server")
    page.goto(serwer.url + reverse("login_form"))
    wait_for_page_load(page)
    posty = _licz_zadania(page, "login")
    page.locator("#id_username").first.fill("admin")
    page.locator("#id_password").first.fill("zle-haslo")
    wstrzymane = _wstrzymuj(page, "login/")
    _kliknij_dwa_razy(page, page.locator("form:has(#id_password) [type=submit]").first)
    assert len(posty) == 1
    # Odrzucone logowanie = nowa strona, można próbować dalej.
    wstrzymane[0].continue_()
    expect(
        page.locator("form .error, form .is-invalid, .callout.alert").first
    ).to_be_visible()
    page.locator("#id_password").first.fill("znowu-zle")
    with page.expect_request(lambda r: r.method == "POST"):
        _kliknij(page.locator("form:has(#id_password) [type=submit]").first)


def test_publiczna_zmiana_hasla(admin_page: Page, channels_live_server, uczelnia):
    url = reverse("password_change")
    admin_page.goto(channels_live_server.url + url)
    wait_for_page_load(admin_page)
    for pole in ("old_password", "new_password1", "new_password2"):
        admin_page.fill(f"#id_{pole}", "Cokolwiek-12345-!")
    posty = _licz_zadania(admin_page, url)
    _wstrzymuj(admin_page, url)
    przycisk = admin_page.locator("form:has(#id_old_password) [type=submit]").first
    _kliknij_dwa_razy(admin_page, przycisk)
    assert len(posty) == 1


def test_zglos_publikacje_kafelek_wysylany_ze_skryptu(
    admin_page: Page, channels_live_server, uczelnia
):
    """Kafelek wyboru rodzaju woła form.submit() — bez zdarzenia submit."""
    url = reverse("zglos_publikacje:nowe_zgloszenie")
    admin_page.goto(channels_live_server.url + url)
    wait_for_page_load(admin_page)
    posty = _licz_zadania(admin_page, url)
    _wstrzymuj(admin_page, url)
    kafelek = admin_page.locator(".tile-card").first
    _kliknij_dwa_razy(admin_page, kafelek)
    assert len(posty) == 1


def test_admin_potwierdzenie_usuniecia(admin_page: Page, channels_live_server):
    konferencja = baker.make(Konferencja, nazwa="Do kosza")
    url = reverse("admin:bpp_konferencja_delete", args=[konferencja.pk])
    admin_page.goto(channels_live_server.url + url)
    wait_for_page_load(admin_page)
    posty = _licz_zadania(admin_page, url)
    wstrzymane = _wstrzymuj(admin_page, url)
    _kliknij_dwa_razy(
        admin_page, admin_page.locator("#grp-content-container [type=submit]").last
    )
    assert len(posty) == 1
    wstrzymane[0].continue_()
    expect(admin_page.locator(".grp-messagelist")).to_contain_text("Do kosza")


def test_admin_zmiana_hasla(admin_page: Page, channels_live_server):
    url = reverse("admin:password_change")
    admin_page.goto(channels_live_server.url + url)
    wait_for_page_load(admin_page)
    for pole in ("old_password", "new_password1", "new_password2"):
        admin_page.fill(f"#id_{pole}", "Cokolwiek-12345-!")
    posty = _licz_zadania(admin_page, url)
    _wstrzymuj(admin_page, url)
    _kliknij_dwa_razy(
        admin_page, admin_page.locator("form:has(#id_old_password) [type=submit]")
    )
    assert len(posty) == 1


def test_admin_toz_jedna_kopia(admin_page: Page, channels_live_server, wydawca):
    """„Toż” buduje przy każdym kliknięciu nowy formularz i woła form.submit()."""
    rekord = baker.make(
        Wydawnictwo_Zwarte, rok=2024, tytul_oryginalny="Toż", wydawca=wydawca
    )
    url = reverse("admin:bpp_wydawnictwo_zwarte_change", args=[rekord.pk])
    admin_page.goto(channels_live_server.url + url)
    wait_for_page_load(admin_page)
    posty = _licz_zadania(admin_page, "/toz/")
    admin_page.on("dialog", lambda d: d.accept())
    wstrzymane = _wstrzymuj(admin_page, "/toz/**")
    przycisk = admin_page.locator("#toz")
    # Z poziomu strony: w trakcie nawigacji Playwright wstrzymuje swoje kliknięcia.
    przycisk.evaluate("b => [0, 300].forEach(ms => setTimeout(() => b.click(), ms))")
    admin_page.wait_for_timeout(1000)
    assert len(posty) == 1
    wstrzymane[0].continue_()
    admin_page.wait_for_url(lambda u: url not in u)
    wait_for_page_load(admin_page)
    assert Wydawnictwo_Zwarte.objects.count() == 2


# --- czego blokada nie może zepsuć ---------------------------------------


def test_przerwany_submit_nie_blokuje(strona: Page):
    przycisk = _wstaw_formularz(strona)
    posty = _licz_zadania(strona, ADRES)
    strona.evaluate(
        """() => {
            const f = document.getElementById("proba");
            f.addEventListener("submit", e => e.preventDefault(), {once: true});
            f.elements.pole.required = true;
            f.elements.pole.value = "";
        }"""
    )
    _kliknij(przycisk)  # walidacja HTML5
    strona.fill("#proba [name=pole]", "x")
    _kliknij(przycisk)  # preventDefault
    assert posty == []
    _kliknij(przycisk)
    expect(przycisk).to_have_attribute("aria-disabled", "true")
    assert len(posty) == 1
    # Nazwa klikniętego przycisku dochodzi do serwera.
    assert "ktory=a" in posty[0].post_data


@pytest.mark.parametrize(
    "atrybuty,przycisk",
    [
        ("data-bez-blokady", ""),
        ("", "data-bez-blokady"),
        ('target="inna-ramka"', ""),
        ("", 'formtarget="inna-ramka"'),
    ],
)
def test_wylaczenia(strona: Page, atrybuty, przycisk):
    strona.evaluate(
        "document.body.insertAdjacentHTML('beforeend',"
        "'<iframe name=inna-ramka></iframe>')"
    )
    przycisk = _wstaw_formularz(strona, atrybuty, przycisk)
    posty = _licz_zadania(strona, ADRES)
    for ile in (1, 2):
        _kliknij(przycisk)
        strona.wait_for_timeout(250)
        assert len(posty) == ile


def test_awaryjne_odblokowanie_i_bfcache(strona: Page):
    # 60 s skrócone do 2 s (zegar Playwrighta działa tu tylko w Chromium).
    strona.add_init_script(
        """(() => {
            const st = window.setTimeout;
            window.setTimeout = (f, t, ...a) =>
                st.call(window, f, t === 60000 ? 2000 : t, ...a);
        })()"""
    )
    strona.reload()
    wait_for_page_load(strona)
    przycisk = _wstaw_formularz(strona)
    posty = _licz_zadania(strona, ADRES)
    _kliknij(przycisk)
    strona.wait_for_timeout(500)
    _kliknij(przycisk)
    strona.wait_for_timeout(100)
    assert len(posty) == 1
    expect(przycisk).not_to_have_attribute("aria-disabled", "true")
    with strona.expect_request(lambda r: r.method == "POST"):
        _kliknij(przycisk)
    strona.evaluate(
        "dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))"
    )
    with strona.expect_request(lambda r: r.method == "POST"):
        _kliknij(przycisk)


# --- linki i htmx ---------------------------------------------------------


def test_link_wykonujacy_operacje(strona: Page):
    gety = _licz_zadania(strona, ADRES, "GET")
    strona.route(f"**{ADRES}", lambda r: r.fulfill(status=204))
    strona.evaluate(
        f"""() => document.body.insertAdjacentHTML("afterbegin",
            '<a id="op" data-jedno-klikniecie data-confirm="Na pewno?"' +
            ' href="{ADRES}">Operacja</a>')"""
    )
    odpowiedzi = [False, True]
    pytania = []

    def na_dialog(d):
        pytania.append(d.message)
        (d.accept if odpowiedzi.pop(0) else d.dismiss)()

    strona.on("dialog", na_dialog)
    for _ in range(3):  # „Anuluj”, „OK”, powtórka bez pytania
        _kliknij(strona.locator("#op"))
        strona.wait_for_timeout(250)
    assert len(gety) == 1
    assert len(pytania) == 2


@pytest.mark.parametrize("gdzie", ["publiczna", "admin"])
def test_htmx_powtorka_w_trakcie_zadania(strona: Page, channels_live_server, gdzie):
    if gdzie == "admin":
        strona.goto(channels_live_server.url + reverse("admin:index"))
        wait_for_page_load(strona)
    posty = _licz_zadania(strona, "/__htmx__/")
    wstrzymane = _wstrzymuj(strona, "/__htmx__/")
    if not strona.evaluate("!!window.htmx"):
        # Obraz test-runner w CI nie ma node_modules, skąd redagowanie ładuje
        # htmx (strona publiczna ma go w bundle.js).
        pytest.skip("htmx niedostępny na tej stronie")
    strona.evaluate(
        """() => {
            document.body.insertAdjacentHTML("afterbegin",
                '<form id="hx" hx-post="/__htmx__/" hx-swap="none">' +
                '<input name="pole" value="1"><button>Wyślij</button></form>');
            htmx.process(document.getElementById("hx"));
        }"""
    )
    przycisk = strona.locator("#hx button")
    _kliknij(przycisk)
    _kliknij(przycisk)
    strona.wait_for_timeout(250)
    wstrzymane[0].fulfill(status=200, body="")
    # Domyślnie htmx wysłałby teraz drugie kliknięcie z kolejki.
    strona.wait_for_timeout(500)
    assert len(posty) == 1
    # Po odpowiedzi formularz działa.
    _kliknij(przycisk)
    strona.wait_for_timeout(250)
    assert len(posty) == 2
    # Zmienione dane w trakcie żądania to nie powtórka — htmx je kolejkuje.
    strona.fill("#hx [name=pole]", "2")
    _kliknij(przycisk)
    wstrzymane[1].fulfill(status=200, body="")
    strona.wait_for_timeout(500)
    assert len(posty) == 3


def test_blokada_dziala_bez_htmx(admin_page: Page, channels_live_server):
    """htmx się nie wczytał (tak jest w obrazie CI bez node_modules)."""
    admin_page.route(re.compile("htmx"), lambda route: route.abort())
    bledy = []
    admin_page.on("pageerror", lambda e: bledy.append(str(e)))
    admin_page.goto(channels_live_server.url + reverse("admin:index"))
    wait_for_page_load(admin_page)
    assert not admin_page.evaluate("!!window.htmx")
    _odpowiadaj_204(admin_page, ADRES)
    przycisk = _wstaw_formularz(admin_page)
    posty = _licz_zadania(admin_page, ADRES)
    for _ in range(2):
        _kliknij(przycisk)
        admin_page.wait_for_timeout(250)
    assert len(posty) == 1
    assert [b for b in bledy if "blokada" in b or "htmx" in b] == []
