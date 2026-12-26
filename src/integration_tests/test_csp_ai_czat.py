"""Czat z bazą w przeglądarce, pod wymuszaną ostrą polityką CSP.

Atrapa modelu i pomocnicze funkcje: ``test_csp_ai_postep``."""

import json
import re

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from ai_search.models import Rozmowa
from integration_tests import axe_helper
from integration_tests.test_csp_ai_postep import atrapa  # noqa: F401 - fikstura
from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)

KTO = json.dumps({"osoby": [{"nazwisko": "Kowalski"}]})


@pytest.fixture
def kowalscy(transactional_db):
    return [
        baker.make("bpp.Autor", nazwisko="Kowalski", imiona=imie)
        for imie in ("Jan", "Adam")
    ]


def _otworz_czat(page, url):
    _otworz(page, url + reverse("ai_search:czat"))
    page.get_by_role("button", name="Akceptuję i przechodzę do czatu").click()
    expect(page.locator("[data-ai-czat]")).to_be_visible()
    page.wait_for_function(
        "() => window.channelsBroadcast?.chatSocket?.readyState === 1", timeout=10000
    )


def test_rozmowa_z_wyborem_osoby(
    channels_live_server,
    admin_page: Page,
    atrapa,  # noqa: F811
    kowalscy,
):
    atrapa.najpierw = [KTO]
    atrapa.czesci = [f'{{"model": "autor", "query": "id = {kowalscy[1].pk}', '"}']
    bledy = _wymus_ostra_polityke(admin_page)
    admin_page.context.grant_permissions(["local-network-access"])
    _otworz_czat(admin_page, channels_live_server.url)

    pole = admin_page.get_by_label("Twoja wiadomość")
    admin_page.get_by_role("button", name="Znajdź prace osoby").click()
    expect(pole).to_have_value("znajdź prace Kowalskiego")
    assert atrapa.zadania == 0  # przykład tylko wypełnia pole
    pole.press("Enter")

    osoba = admin_page.get_by_role("button", name="Kowalski Adam")
    expect(osoba).to_be_visible()
    expect(admin_page.locator("[data-ai-start]")).to_be_hidden()
    osoba.click()

    postep = admin_page.locator("[data-ai-postep]")
    expect(postep).to_contain_text(re.compile(r"AI odpowiada\s+tokeny: ok\. \d+"))
    expect(postep).to_contain_text(f"id = {kowalscy[1].pk}")
    expect(admin_page.get_by_role("button", name="Wyślij")).to_be_disabled()
    atrapa.dalej.set()
    expect(admin_page.get_by_text("Znaleziono 1 osobę.")).to_be_visible()
    expect(postep).to_be_hidden()
    expect(osoba).to_be_disabled()
    expect(admin_page.locator("[data-ai-tura]")).to_have_count(2)
    assert atrapa.zadania == 2

    # Rozmowa ma własny adres i przeżywa odświeżenie.
    assert str(Rozmowa.objects.get().pk) in admin_page.url
    wpis = admin_page.get_by_role("navigation", name="Twoje rozmowy").get_by_role(
        "link", name="znajdź prace Kowalskiego"
    )
    expect(wpis).to_have_attribute("aria-current", "page")
    admin_page.reload()
    expect(admin_page.locator("[data-ai-tura]")).to_have_count(2)
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_nieudane_wyslanie_oddaje_tekst(
    channels_live_server,
    admin_page: Page,
    atrapa,  # noqa: F811
):
    _otworz_czat(admin_page, channels_live_server.url)
    admin_page.route(
        "**" + reverse("ai_search:czat"),
        lambda route: route.fulfill(status=500, body=""),
    )
    pole = admin_page.get_by_label("Twoja wiadomość")
    pole.fill("prace z 2024 roku")
    pole.press("Enter")
    expect(admin_page.locator("[data-ai-blad]")).to_be_visible()
    expect(pole).to_have_value("prace z 2024 roku")
    expect(admin_page.locator("[data-ai-start]")).to_be_visible()


def test_czat_dostepny(
    channels_live_server,
    admin_page: Page,
    atrapa,  # noqa: F811
    kowalscy,
):
    """Pusta strona, lista osób do wyboru i formularz zgłoszenia, bez naruszeń axe."""
    atrapa.czesci = [KTO]
    _otworz_czat(admin_page, channels_live_server.url)
    for krok in ("pusta", "wybór", "ocena"):
        if krok == "wybór":
            pole = admin_page.get_by_label("Twoja wiadomość")
            pole.fill("prace Kowalskiego")
            pole.press("Enter")
            expect(
                admin_page.get_by_role("button", name="Kowalski Jan")
            ).to_be_visible()
        if krok == "ocena":
            admin_page.get_by_role("button", name="Zła odpowiedź").click()
            expect(admin_page.get_by_label("Dziękujemy za ocenę.")).to_be_visible()
        wynik = axe_helper.skanuj(admin_page)
        assert not wynik["violations"], axe_helper.opisz_naruszenia(wynik)


@pytest.mark.parametrize("rozmiar", [(1280, 800), (390, 700)])
def test_przewija_sie_rozmowa_a_nie_strona(
    channels_live_server,
    admin_page: Page,
    atrapa,  # noqa: F811
    rozmiar,
):
    admin_page.set_viewport_size({"width": rozmiar[0], "height": rozmiar[1]})
    atrapa.czesci = [json.dumps({"dopytaj": "Długie pytanie. " * 200})]
    _otworz_czat(admin_page, channels_live_server.url)
    pole = admin_page.get_by_label("Twoja wiadomość")
    for nr in range(1, 3):
        pole.fill("prace")
        pole.press("Enter")
        expect(admin_page.locator("[data-ai-tura]")).to_have_count(nr)
        expect(admin_page.locator("[data-ai-postep]")).to_be_hidden()
    wymiary = admin_page.evaluate(
        """() => {
            const e = document.scrollingElement;
            const p = document.querySelector("[data-ai-przewijane]");
            return [e.scrollHeight - e.clientHeight, p.scrollHeight - p.clientHeight,
                    p.scrollTop];
        }"""
    )
    assert wymiary[0] <= 0, wymiary
    # Coś nad czatem zmienia wysokość: czat dalej sięga do dołu okna.
    dol = """() => document.querySelector("[data-ai-czat]").getBoundingClientRect()
        .bottom + parseFloat(getComputedStyle(document.body).paddingBottom)"""
    wstaw = """h => { const m = document.getElementById("messagesPlaceholder");
        m.style.height = h; }"""
    for wysokosc in ("0px", "90px", "0px"):
        admin_page.evaluate(wstaw, wysokosc)
        assert abs(admin_page.evaluate(dol) - rozmiar[1]) <= 1, wysokosc
    assert wymiary[1] > 0 and wymiary[2] > 0, wymiary
    expect(pole).to_be_in_viewport()


def test_zla_odpowiedz_zgloszenie_i_chowanie_kosztu(
    channels_live_server,
    admin_page: Page,
    atrapa,  # noqa: F811
):
    atrapa.czesci = [json.dumps({"dopytaj": "O co chodzi?"})]
    bledy = _wymus_ostra_polityke(admin_page)
    admin_page.context.grant_permissions(["local-network-access"])
    _otworz_czat(admin_page, channels_live_server.url)
    pole = admin_page.get_by_label("Twoja wiadomość")
    pole.fill("prace")
    pole.press("Enter")

    koszt = admin_page.locator(".ai-czat__zuzycie")
    expect(koszt).to_be_visible()
    admin_page.get_by_role("button", name="Ukryj tokeny i koszt").click()
    expect(koszt).to_be_hidden()
    admin_page.reload()
    expect(
        admin_page.get_by_role("button", name="Pokaż tokeny i koszt")
    ).to_be_visible()
    expect(koszt).to_be_hidden()

    # Licznik na żywo jest widoczny także po schowaniu.
    licznik = admin_page.locator("[data-ai-licznik]")
    admin_page.evaluate(
        "() => { document.querySelector('[data-ai-postep]').hidden = false;"
        " document.querySelector('[data-ai-licznik]').textContent = 'x'; }"
    )
    expect(licznik).to_be_visible()

    zla = admin_page.get_by_role("button", name="Zła odpowiedź")
    zla.click()
    expect(zla).to_have_attribute("aria-pressed", "true")
    tresc = admin_page.get_by_label("Dziękujemy za ocenę.")
    expect(tresc).to_be_focused()
    tresc.fill("Pyta bez sensu")
    admin_page.get_by_role("button", name="Wyślij zgłoszenie").click()
    expect(admin_page.get_by_text("Zgłoszenie wysłane do pomocy BPP.")).to_be_visible()
    expect(admin_page.locator("[data-ai-tura]")).to_have_count(1)
    # Treść maila: ``ai_search/tests/test_czat.py`` (serwer to osobny proces).
    assert Rozmowa.objects.get().zgloszona
    _sprawdz_brak_naruszen(admin_page, bledy)
