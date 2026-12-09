"""Okno „Moje wartości domyślne” (django-formdefaults) informuje o wyniku
zapisu: po kliknięciu „Zapisz” widać potwierdzenie albo czytelny błąd,
a nie ciszę (wcześniej okno po prostu znikało).

Skrypt okna: ``bpp/js/formdefaults-modal.js``.
"""

import pytest
from django.urls import reverse
from playwright.sync_api import Page, expect

from bpp.models import OpcjaWyswietlaniaField
from django_bpp.playwright_util import wait_for_page_load


@pytest.fixture
def strona_z_oknem(uczelnia, admin_page: Page, channels_live_server):
    uczelnia.pokazuj_raport_slotow_autor = OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE
    uczelnia.save()
    admin_page.goto(channels_live_server.url + reverse("raport_slotow:index"))
    wait_for_page_load(admin_page)
    admin_page.locator(".fd-edit-btn:not(.fd-edit-btn-system)").first.click()
    expect(admin_page.locator(".fd-modal")).to_be_visible()
    return admin_page


def _zapisz(page: Page):
    page.locator(".fd-modal [data-fd-form] [type=submit]").click()


@pytest.mark.django_db(transaction=True)
def test_zapis_pokazuje_potwierdzenie(strona_z_oknem: Page):
    page = strona_z_oknem
    _zapisz(page)

    status = page.locator(".fd-modal [data-fd-status]")
    expect(status).to_contain_text("Zapisano wartości domyślne")
    expect(status).to_have_class("fd-status fd-status-ok")
    # Okno zostaje otwarte, a przycisk znów działa.
    expect(page.locator(".fd-modal")).to_be_visible()
    expect(page.locator(".fd-modal [type=submit]")).to_be_enabled()
    expect(page.locator(".fd-modal [type=submit]")).to_have_text("Zapisz")


@pytest.mark.django_db(transaction=True)
def test_zapis_pokazuje_stan_zapisywania(strona_z_oknem: Page):
    page = strona_z_oknem
    przytrzymane = []
    page.route(
        "**/formdefaults/**",
        lambda route: (
            przytrzymane.append(route)
            if route.request.method == "POST"
            else route.continue_()
        ),
    )
    _zapisz(page)

    przycisk = page.locator(".fd-modal [type=submit]")
    expect(przycisk).to_have_text("Zapisywanie…")
    expect(przycisk).to_be_disabled()

    # Handler route'a Playwright wywołuje w trakcie oczekiwania na stronie.
    for _ in range(100):
        if przytrzymane:
            break
        page.wait_for_timeout(50)
    assert len(przytrzymane) == 1
    przytrzymane[0].continue_()
    expect(page.locator(".fd-modal [data-fd-status]")).to_contain_text(
        "Zapisano wartości domyślne"
    )


@pytest.mark.django_db(transaction=True)
def test_blad_serwera_przy_zapisie(strona_z_oknem: Page):
    page = strona_z_oknem
    page.route(
        "**/formdefaults/**",
        lambda route: (
            route.fulfill(status=500, body="<h1>Server Error (500)</h1>")
            if route.request.method == "POST"
            else route.continue_()
        ),
    )
    _zapisz(page)

    status = page.locator(".fd-modal [data-fd-status]")
    expect(status).to_contain_text("Nie zapisano — wystąpił błąd serwera")
    # Strona błędu nie trafia do okna; formularz zostaje do ponowienia.
    expect(page.locator(".fd-modal h1")).to_have_count(0)
    expect(page.locator(".fd-modal [type=submit]")).to_be_enabled()


@pytest.mark.django_db(transaction=True)
def test_brak_sieci_przy_zapisie(strona_z_oknem: Page):
    page = strona_z_oknem
    page.route(
        "**/formdefaults/**",
        lambda route: (
            route.abort() if route.request.method == "POST" else route.continue_()
        ),
    )
    _zapisz(page)

    expect(page.locator(".fd-modal [data-fd-status]")).to_contain_text(
        "Nie zapisano — brak połączenia z serwerem"
    )
    expect(page.locator(".fd-modal [type=submit]")).to_be_enabled()
