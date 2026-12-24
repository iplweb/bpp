"""Podpowiedzi DjangoQL nie mogą interpretować nazw z bazy jako HTML.

Widżet podpowiedzi wstawia etykiety przez ``innerHTML``. Etykietami bywają
nazwy obiektów wpisane przez redaktorów (charakter formalny, źródło,
jednostka…), więc znaczniki w nazwie nie mogą trafić do strony jako znaczniki
— mają być pokazane jako zwykły tekst.
"""

import re
from contextlib import contextmanager

import pytest
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Charakter_Formalny
from django_bpp.playwright_util import wait_for_page_load

# Znacznik, który po zinterpretowaniu jako HTML ustawia flagę na stronie.
ZNACZNIK = '<img src=x onerror="window.dqlHtmlWykonany=1">'
NAZWA = "Zly " + ZNACZNIK + " charakter"

PODPOWIEDZI = ".djangoql-completion"


@pytest.fixture
def charakter_ze_znacznikiem(transactional_db):
    return baker.make(Charakter_Formalny, nazwa=NAZWA, skrot="ZLY")


# Drugi adres: edytor źródła danych raportu.
OPIS_POL = re.compile("introspect|query-editor/schema")


@contextmanager
def _po_wczytaniu_opisu_pol(page: Page):
    """Czeka, aż przyjdzie opis pól (introspekcja) pobierany w bloku ``with``.

    Pisanie przed nadejściem opisu sprawdza osobny test niżej."""
    with page.expect_response(OPIS_POL) as odpowiedz:
        yield
    odpowiedz.value.finished()


def _wlacz_djangoql(page: Page):
    """Wyszukiwarka w adminie: przełącznik zwykłe szukanie / DjangoQL."""
    toggle = page.locator("input.djangoql-toggle")
    if toggle.count() and not toggle.is_checked():
        toggle.check()


def _sprawdz_ze_znacznik_jest_tekstem(page: Page):
    lista = page.locator(PODPOWIEDZI)
    # Podpowiedź jest na liście i pokazuje nazwę DOSŁOWNIE, ze znakami < >.
    expect(lista.get_by_text("onerror", exact=False).first).to_be_visible(timeout=10000)
    assert ZNACZNIK in lista.inner_text()
    # W liście nie powstał żaden element z nazwy…
    assert lista.locator("img").count() == 0
    # …i nic się nie wykonało.
    page.wait_for_timeout(300)
    assert page.evaluate("() => window.dqlHtmlWykonany") is None


def test_podpowiedzi_w_wyszukiwarce_admina(
    channels_live_server, admin_page: Page, charakter_ze_znacznikiem
):
    with _po_wczytaniu_opisu_pol(admin_page):
        admin_page.goto(channels_live_server.url + "/admin/bpp/wydawnictwo_ciagle/")
    wait_for_page_load(admin_page)
    admin_page.wait_for_selector("textarea[name=q]", timeout=10000)
    _wlacz_djangoql(admin_page)

    admin_page.click("textarea[name=q]")
    admin_page.keyboard.type('charakter_formalny__rel = "Zly')

    _sprawdz_ze_znacznik_jest_tekstem(admin_page)


def test_podpowiedzi_w_szukaj_zapytaniem(
    channels_live_server, admin_page: Page, charakter_ze_znacznikiem
):
    with _po_wczytaniu_opisu_pol(admin_page):
        admin_page.goto(channels_live_server.url + "/bpp/zapytanie/")
    wait_for_page_load(admin_page)
    pole = admin_page.locator("textarea").first
    pole.wait_for(timeout=10000)

    pole.click()
    admin_page.keyboard.type('charakter_formalny__rel = "Zly')

    _sprawdz_ze_znacznik_jest_tekstem(admin_page)


def test_podpowiedzi_w_edytorze_zrodla_danych_raportu(
    channels_live_server, admin_page: Page, charakter_ze_znacznikiem
):
    # Edytor zapytania źródła danych (FD#521) — ten sam widżet podpowiedzi.
    with _po_wczytaniu_opisu_pol(admin_page):
        admin_page.goto(
            channels_live_server.url + "/admin/flexible_reports/datasource/add/"
        )
    wait_for_page_load(admin_page)
    admin_page.wait_for_selector(
        "#id_dsl_query[data-fr-query-editor=on]", timeout=10000
    )
    admin_page.wait_for_selector(".fr-query-hints:not([hidden])", timeout=10000)
    admin_page.select_option("#id_query_language", "djangoql")

    admin_page.click("#id_dsl_query")
    admin_page.keyboard.type('charakter_formalny__rel = "Zly')

    _sprawdz_ze_znacznik_jest_tekstem(admin_page)


@contextmanager
def _wstrzymany_opis_pol(page: Page):
    """Zatrzymuje opis pól do końca bloku ``with`` — jak na wolnym łączu.

    Bez odmierzania czasu: żądanie czeka, aż test skończy pisać."""
    wstrzymane = []
    page.route(OPIS_POL, wstrzymane.append)
    yield
    assert wstrzymane, "strona nie poprosiła o opis pól"
    for zadanie in wstrzymane:
        zadanie.continue_()


@pytest.mark.parametrize(
    "adres,pole",
    [
        ("/admin/bpp/wydawnictwo_ciagle/", "textarea[name=q]"),
        ("/bpp/zapytanie/", "#id_query"),
        ("/admin/flexible_reports/datasource/add/", "#id_dsl_query"),
    ],
    ids=["admin", "zapytanie", "zrodlo_danych"],
)
def test_podpowiedzi_gdy_opis_pol_przyszedl_po_wpisaniu_tekstu(
    channels_live_server, admin_page: Page, charakter_ze_znacznikiem, adres, pole
):
    """Kto pisze szybciej, niż wczytuje się opis pól, też dostaje podpowiedzi —
    bez dopisywania kolejnego znaku."""
    with _wstrzymany_opis_pol(admin_page):
        admin_page.goto(channels_live_server.url + adres)
        wait_for_page_load(admin_page)
        admin_page.wait_for_selector(pole, timeout=10000)
        _wlacz_djangoql(admin_page)
        if "datasource" in adres:
            admin_page.select_option("#id_query_language", "djangoql")
        admin_page.click(pole)
        admin_page.keyboard.type('charakter_formalny__rel = "Zly')
        # Widżet reaguje na klawisz z opóźnieniem 10 ms.
        admin_page.wait_for_timeout(200)

    _sprawdz_ze_znacznik_jest_tekstem(admin_page)


@pytest.mark.parametrize("adres", ["/admin/bpp/wydawnictwo_ciagle/", "/bpp/zapytanie/"])
def test_opis_pol_sam_nie_otwiera_listy_podpowiedzi(
    channels_live_server, admin_page: Page, adres
):
    """Wyszukiwarka w adminie dostaje fokus sama — lista nie może wyskakiwać
    po wejściu na stronę, zanim ktokolwiek coś wpisze."""
    with _po_wczytaniu_opisu_pol(admin_page):
        admin_page.goto(channels_live_server.url + adres)
    wait_for_page_load(admin_page)
    admin_page.wait_for_timeout(300)
    expect(admin_page.locator(PODPOWIEDZI)).to_be_hidden()
