"""FD#615 — lista sesji importu w przeglądarce: szybki filtr „Tylko błędy
importu”, sortowanie i filtry w adresie URL, przywrócenie widoku po powrocie
z kafelków importera z komunikatem i przyciskiem „Wyczyść”."""

import re
from contextlib import contextmanager

import pytest
from playwright.sync_api import Page, expect

from importer_publikacji.models import ImportSession

S = ImportSession.Status
LISTA = "/importer_publikacji/sessions/"


@contextmanager
def _podmiana_htmx(page: Page):
    """Czeka, aż htmx skończy podmianę listy wywołaną w bloku ``with``.

    Adres URL zmienia się już przy podmianie, a obsługę nowego formularza
    (``hx-trigger``) i jego skrypt htmx podpina dopiero po fazie „settle”
    (~20 ms później). Zmiana pola w tym oknie nic nie robi — człowiek tak
    szybko nie kliknie, test tak (FD#737)."""
    page.evaluate(
        "() => { window.bppPodmianaHtmx = new Promise(r =>"
        " document.addEventListener('htmx:afterSettle', r, {once: true})); }"
    )
    yield
    page.evaluate("() => window.bppPodmianaHtmx")


def _sesja(user, status, tytul):
    return ImportSession.objects.create(
        created_by=user,
        provider_name="CrossRef",
        identifier=f"10.1/{tytul}",
        raw_data={},
        normalized_data={"title": tytul, "doi": f"10.1/{tytul}"},
        status=status,
    )


@pytest.mark.playwright
def test_tylko_bledy_zapamietane_po_powrocie(
    channels_live_server, admin_page: Page, admin_user, uczelnia, transactional_db
):
    _sesja(admin_user, S.COMPLETED, "Praca zakonczona")
    _sesja(admin_user, S.IMPORT_FAILED, "Praca z bledem")
    _sesja(admin_user, S.FETCHED, "Praca w toku")

    page = admin_page
    page.goto(channels_live_server.url + LISTA)
    wiersze = page.locator("#sessions-table tbody tr")
    expect(wiersze).to_have_count(3)

    przycisk = page.locator("#session-filter-tylko-bledy")
    expect(przycisk).to_have_attribute("aria-pressed", "false")
    przycisk.click()

    expect(page).to_have_url(re.compile(r"status=import_failed"))
    expect(wiersze).to_have_count(1)
    expect(wiersze.first).to_contain_text("Praca z bledem")
    expect(page.locator("#session-filter-tylko-bledy")).to_have_attribute(
        "aria-pressed", "true"
    )

    # Sortowanie klikiem w nagłówek trafia do adresu URL.
    page.locator("#sessions-table thead th", has_text="Źródło").click()
    expect(page).to_have_url(re.compile(r"sort=(-)?provider_name"))

    # Powrót przez kafelki importera i link „Importy w toku / ostatnie”.
    page.goto(channels_live_server.url + "/importer_publikacji/")
    page.locator("#import-sessions-link").click()

    komunikat = page.locator("#session-list-przywrocone")
    expect(komunikat).to_contain_text("Pokazuję zapamiętane filtry")
    expect(komunikat).to_contain_text("Status: Błąd importu")
    expect(page).to_have_url(re.compile(r"status=import_failed"))
    expect(wiersze).to_have_count(1)

    page.locator("#session-filter-wyczysc").click()
    expect(page.locator("#session-list-przywrocone")).to_have_count(0)
    expect(wiersze).to_have_count(3)
    expect(page).to_have_url(re.compile(re.escape(LISTA) + r"$"))

    # Wybór wielokrotny: lista statusów zostaje otwarta między kliknięciami,
    # filtr działa po jej zamknięciu.
    page.wait_for_load_state("networkidle")
    # Od samej góry strony lista otwiera się w górę, aż pod przyklejone menu —
    # wszystkie pozycje mają być mimo to klikalne.
    page.evaluate("() => window.scrollTo(0, 0)")
    page.locator("#session-filter-form .select2-selection--multiple").click()
    expect(page.locator(".select2-container--open")).not_to_have_count(0)
    page.locator(".select2-results__option", has_text="Zakończono").click()
    page.locator(".select2-results__option", has_text="Pobrano dane").click()
    expect(wiersze).to_have_count(3)
    # Zamknięcie listy kliknięciem obok.
    page.locator("h5", has_text="Sesje importu").click()
    expect(page).to_have_url(re.compile(r"status=completed"))
    expect(page).to_have_url(re.compile(r"status=fetched"))
    expect(wiersze).to_have_count(2)
    expect(page.locator(".select2-container--open")).to_have_count(0)


@pytest.mark.playwright
def test_zmiana_zwyklego_pola_filtruje(
    channels_live_server, admin_page: Page, admin_user, uczelnia, transactional_db
):
    """Natywne „change” z nazwanego pola (zwykły select, pole paczki) odświeża
    listę — bez filtra htmx `change[target.name]`, którego CSP bez
    'unsafe-eval' nie wpuszcza (skrypt listy wysyła zdarzenie „filtry”)."""
    _sesja(admin_user, S.COMPLETED, "Praca zakonczona")

    page = admin_page
    page.goto(channels_live_server.url + LISTA)
    wiersze = page.locator("#sessions-table tbody tr")
    expect(wiersze).to_have_count(1)
    page.wait_for_load_state("networkidle")

    with _podmiana_htmx(page):
        page.locator('#session-filter-form select[name="rekord"]').select_option("jest")
    expect(page).to_have_url(re.compile(r"rekord=jest"))
    expect(page.locator("#session-list-container")).not_to_contain_text(
        "Praca zakonczona"
    )

    # Po podmianie formularza nasłuch działa na nowym elemencie.
    pole = page.locator('#session-filter-form input[name="paczka"]')
    pole.fill("12")
    pole.press("Tab")
    expect(page).to_have_url(re.compile(r"paczka=12"))
    expect(page).to_have_url(re.compile(r"rekord=jest"))
