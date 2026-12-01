"""Podwójne kliknięcie przy odpowiedzi-pliku: blokada schodzi po sygnale
z serwera (bpp/js/blokada-wysylania.js, django_bpp/odpowiedz_plik.py)."""

import re

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Konferencja, Wydawnictwo_Zwarte
from django_bpp.odpowiedz_plik import POLE, PREFIKS
from django_bpp.playwright_util import wait_for_page_load
from integration_tests.test_podwojne_klikniecie import (
    _kliknij,
    _licz_zadania,
    _odpowiadaj_204,
    _wstaw_formularz,
    _wstrzymuj,
)

KOMUNIKAT = "[data-blokada-komunikat]"
ADRES = "/__test-plik__/"


def _token(request):  # pole w treści urlencoded albo multipart
    return re.search(POLE + r".*?([0-9a-f]{32})", request.post_data, re.S)[1]


def _ciasteczka(page: Page):
    return [c["name"] for c in page.context.cookies() if c["name"].startswith(PREFIKS)]


def _odeslij(page: Page, request, wartosc):
    """Ciasteczko z odpowiedzi serwera."""
    page.context.add_cookies(
        [{"name": PREFIKS + _token(request), "value": wartosc, "url": page.url}]
    )


def _lista(page: Page, live_server, model, akcja):
    page.goto(live_server.url + reverse(f"admin:bpp_{model}_changelist"))
    wait_for_page_load(page)
    page.locator("input.action-select").first.check()
    page.select_option("select[name=action]", akcja)
    return page.locator("button[name=index]")


@pytest.fixture
def strona(admin_page: Page, channels_live_server, uczelnia):
    admin_page.goto(channels_live_server.url + reverse("password_change"))
    wait_for_page_load(admin_page)
    admin_page.zadania = _licz_zadania(admin_page, ADRES)
    # Strona zostaje, a ciasteczka nie ma (przy wstrzymanej odpowiedzi
    # Playwright czekałby z każdą asercją na koniec nawigacji).
    _odpowiadaj_204(admin_page, ADRES)
    return admin_page


def _skroc_limit(page: Page, ms=1500):
    page.add_init_script(
        f"""(() => {{
            const st = window.setTimeout;
            window.setTimeout = (f, t, ...a) =>
                st.call(window, f, t === 330000 ? {ms} : t, ...a);
        }})()"""
    )
    page.reload()
    wait_for_page_load(page)


# --- prawdziwe odpowiedzi serwera ----------------------------------------


def test_akcja_zwracajaca_plik(admin_page: Page, channels_live_server, uczelnia):
    baker.make(Wydawnictwo_Zwarte, tytul_oryginalny="Do eksportu")
    przycisk = _lista(
        admin_page, channels_live_server, "wydawnictwo_zwarte", "export_selected_xlsx"
    )
    napis = przycisk.inner_text()
    url = reverse("admin:bpp_wydawnictwo_zwarte_changelist")
    posty = _licz_zadania(admin_page, url)
    wstrzymane = _wstrzymuj(admin_page, url)

    # Eksport trwa dłużej niż dawne 3 s blokady. Kliknięcia z poziomu strony —
    # Playwright czekałby ze swoimi na koniec nawigacji.
    przycisk.evaluate(
        """b => {
            [0, 3500].forEach(ms => setTimeout(() => b.click(), ms));
            setTimeout(() => { window.bppStan = b.textContent; }, 3600);
        }"""
    )
    admin_page.wait_for_timeout(4200)
    assert len(posty) == 1

    with admin_page.expect_download():
        wstrzymane[0].continue_()
    expect(przycisk).not_to_have_attribute("aria-disabled", "true", timeout=2000)
    expect(przycisk).to_have_text(napis)
    assert admin_page.evaluate("window.bppStan") == "Przygotowuję…"
    expect(admin_page.locator(KOMUNIKAT)).to_have_count(0)
    assert _ciasteczka(admin_page) == []
    assert admin_page.locator(f"[name={POLE}]").count() == 0

    _kliknij(przycisk)
    admin_page.wait_for_timeout(250)
    assert len(posty) == 2
    assert _token(posty[0]) != _token(posty[1])
    with admin_page.expect_download():
        wstrzymane[1].continue_()


def test_raport_z_przekierowaniem_do_pliku(
    admin_page: Page, channels_live_server, uczelnia
):
    """Formularz raportu: POST → przekierowanie → wolny GET z plikiem."""
    admin_page.goto(channels_live_server.url + reverse("bpp:ranking_autorow_formularz"))
    wait_for_page_load(admin_page)
    admin_page.select_option("select[name=_export]", "xlsx")
    przycisk = admin_page.locator("[data-odpowiedz-plik] [type=submit]").first
    napis = przycisk.input_value()
    posty = _licz_zadania(admin_page, "ranking-autorow/wybierz")

    with admin_page.expect_download():
        _kliknij(przycisk)
        _kliknij(przycisk)
    expect(przycisk).not_to_have_attribute("aria-disabled", "true", timeout=2000)
    expect(przycisk).to_have_value(napis)
    expect(admin_page.locator(KOMUNIKAT)).to_have_count(0)
    assert len(posty) == 1
    assert _ciasteczka(admin_page) == []


def test_akcja_z_potwierdzeniem_posrednim(admin_page: Page, channels_live_server):
    konferencja = baker.make(Konferencja, nazwa="Do usunięcia")
    _kliknij(_lista(admin_page, channels_live_server, "konferencja", "delete_selected"))
    formularz = admin_page.locator("form:has(input[name=post][value=yes])").last
    expect(formularz.locator("[type=submit]").last).to_be_visible()
    assert admin_page.locator(f"[name={POLE}]").count() == 0
    _kliknij(formularz.locator("[type=submit]").last)
    expect(admin_page.locator(".grp-messagelist")).to_be_visible()
    assert not Konferencja.objects.filter(pk=konferencja.pk).exists()


def test_akcja_z_przekierowaniem(admin_page: Page, channels_live_server, admin_user):
    _kliknij(_lista(admin_page, channels_live_server, "bppuser", "odblokuj_logowanie"))
    expect(admin_page.locator(".grp-messagelist")).to_be_visible()
    assert admin_page.locator(f"[name={POLE}]").count() == 0
    expect(admin_page.locator(KOMUNIKAT)).to_have_count(0)


# --- sygnały i ich brak ---------------------------------------------------


def test_blad_500_jako_strona_bez_komunikatu(strona: Page):
    przycisk = _wstaw_formularz(strona, "data-odpowiedz-plik", adres=ADRES)
    strona.unroute_all()
    strona.route(
        f"**{ADRES}*",
        lambda route: route.fulfill(
            status=500, content_type="text/html", body="<h1>Awaria</h1>"
        ),
    )
    _kliknij(przycisk)
    expect(strona.locator("h1")).to_have_text("Awaria")
    strona.wait_for_timeout(500)
    expect(strona.locator(KOMUNIKAT)).to_have_count(0)


def test_blad_bez_przeladowania_strony(strona: Page):
    przycisk = _wstaw_formularz(strona, "data-odpowiedz-plik", adres=ADRES)
    _kliknij(przycisk)
    expect(przycisk).to_have_text("Przygotowuję…")
    _odeslij(strona, strona.zadania[0], "blad")
    expect(strona.locator(KOMUNIKAT)).to_contain_text("Błąd, pliku nie pobrano")
    expect(przycisk).not_to_have_attribute("aria-disabled", "true")


def test_dwie_karty(strona: Page, channels_live_server):
    druga = strona.context.new_page()
    druga.goto(strona.url)
    wait_for_page_load(druga)
    druga.zadania = _licz_zadania(druga, ADRES)
    _odpowiadaj_204(druga, ADRES)
    pierwszy = _wstaw_formularz(strona, "data-odpowiedz-plik", adres=ADRES)
    drugi = _wstaw_formularz(druga, "data-odpowiedz-plik", adres=ADRES)
    for p in (pierwszy, drugi):
        _kliknij(p)
        expect(p).to_have_text("Przygotowuję…")
    _odeslij(druga, druga.zadania[0], "plik")
    expect(drugi).to_have_text("Wyślij")
    strona.wait_for_timeout(600)
    expect(pierwszy).to_have_text("Przygotowuję…")
    _odeslij(strona, strona.zadania[0], "plik")
    expect(pierwszy).to_have_text("Wyślij")


def test_brak_ciasteczka_w_limicie_komunikat(strona: Page):
    _skroc_limit(strona)
    przycisk = _wstaw_formularz(strona, "data-odpowiedz-plik", adres=ADRES)
    _kliknij(przycisk)
    komunikat = strona.locator(KOMUNIKAT)
    expect(komunikat).to_contain_text("Nie dostaliśmy odpowiedzi serwera")
    expect(komunikat).to_have_attribute("aria-live", "polite")
    expect(przycisk).not_to_have_attribute("aria-disabled", "true")
    expect(przycisk).to_have_text("Wyślij")
    # Znika przy następnym wysłaniu…
    _kliknij(przycisk)
    expect(komunikat).to_have_count(0)
    # …i daje się zamknąć (zamknięcie niczego nie wysyła).
    expect(komunikat).to_contain_text("Nie dostaliśmy")
    _kliknij(komunikat.locator("button"))
    expect(komunikat).to_have_count(0)
    assert len(strona.zadania) == 2


def test_opuszczenie_strony_nie_zostawia_komunikatu(strona: Page):
    _skroc_limit(strona)
    przycisk = _wstaw_formularz(strona, "data-odpowiedz-plik", adres=ADRES)
    _kliknij(przycisk)
    strona.evaluate(
        """() => {
            dispatchEvent(new PageTransitionEvent("pagehide", {persisted: true}));
            dispatchEvent(new PageTransitionEvent("pageshow", {persisted: true}));
        }"""
    )
    strona.wait_for_timeout(2000)
    expect(strona.locator(KOMUNIKAT)).to_have_count(0)
    expect(przycisk).to_have_text("Wyślij")
    expect(przycisk).not_to_have_attribute("aria-disabled", "true")


def test_wylaczone_ciasteczka_krotka_blokada(strona: Page):
    strona.add_init_script(
        "Object.defineProperty(Navigator.prototype, 'cookieEnabled',"
        " {get: () => false})"
    )
    strona.reload()
    wait_for_page_load(strona)
    przycisk = _wstaw_formularz(strona, "data-odpowiedz-plik", adres=ADRES)
    _kliknij(przycisk)
    _kliknij(przycisk)
    strona.wait_for_timeout(250)
    assert len(strona.zadania) == 1
    assert POLE not in strona.zadania[0].post_data
    expect(przycisk).to_have_text("Wyślij", timeout=5000)
    expect(strona.locator(KOMUNIKAT)).to_have_count(0)


def test_strona_w_odpowiedzi_nie_odblokowuje_od_razu(strona: Page):
    """Odpowiedź-strona zaraz zastąpi tę — drugi klik nie może się wcisnąć."""
    przycisk = _wstaw_formularz(strona, "data-odpowiedz-plik", adres=ADRES)
    _kliknij(przycisk)
    expect(przycisk).to_have_text("Przygotowuję…")
    _odeslij(strona, strona.zadania[0], "strona")
    strona.wait_for_timeout(1000)
    _kliknij(przycisk)
    strona.wait_for_timeout(250)
    assert len(strona.zadania) == 1
    expect(przycisk).to_have_text("Wyślij", timeout=5000)


def test_przekierowanie_wydluza_czekanie(strona: Page):
    _skroc_limit(strona, 2500)
    przycisk = _wstaw_formularz(strona, "data-odpowiedz-plik", adres=ADRES)
    _kliknij(przycisk)
    expect(przycisk).to_have_text("Przygotowuję…")
    strona.wait_for_timeout(1500)
    _odeslij(strona, strona.zadania[0], "dalej-" + "0" * 32)
    strona.wait_for_timeout(1500)  # 3 s od wysłania
    expect(przycisk).to_have_text("Przygotowuję…")
    _odeslij(strona, strona.zadania[0], "plik")
    expect(przycisk).to_have_text("Wyślij")
    expect(strona.locator(KOMUNIKAT)).to_have_count(0)
