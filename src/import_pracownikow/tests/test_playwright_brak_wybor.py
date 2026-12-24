"""Wiersz „brak” w podglądzie importu pracowników: radio „Pomiń” / „Utwórz”
zapisuje wybór (hx-post) przez zdarzenie „brak-wybor” ze skryptu listy —
bez filtra htmx `change[…]`, którego CSP bez 'unsafe-eval' nie wpuszcza."""

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from import_pracownikow.models import ImportPracownikow, ImportPracownikowRow
from import_pracownikow.pewnosc import STATUS_BRAK


@pytest.mark.playwright
def test_radio_utworz_zapisuje_wybor(
    channels_live_server, admin_page: Page, admin_user, uczelnia, transactional_db
):
    imp = baker.make(
        ImportPracownikow,
        owner=admin_user,
        stan=ImportPracownikow.STAN_PRZEANALIZOWANY,
        finished_successfully=True,
    )
    row = ImportPracownikowRow.objects.create(
        parent=imp,
        confidence=STATUS_BRAK,
        zmiany_potrzebne=False,
        dane_z_xls={"__xls_loc_sheet__": 0, "__xls_loc_row__": 0},
        dane_znormalizowane={"nazwisko": "Nowak", "imię": "Jan"},
    )

    page = admin_page
    page.goto(
        channels_live_server.url
        + reverse("import_pracownikow:importpracownikow-results", kwargs={"pk": imp.pk})
    )
    wiersz = page.locator(f"#wiersz-{row.pk}")
    page.wait_for_load_state("networkidle")

    with page.expect_response(lambda r: r.request.method == "POST"):
        wiersz.locator('input[value="utworz"]').check()
    expect(wiersz.locator('input[value="utworz"]')).to_be_checked()
    row.refresh_from_db()
    assert row.utworz_nowego is True

    with page.expect_response(lambda r: r.request.method == "POST"):
        wiersz.locator('input[value="pomin"]').check()
    row.refresh_from_db()
    assert row.utworz_nowego is False

    # „Dopasuj” niczego nie wysyła, tylko odsłania wybór autora.
    wiersz.locator('input[value="dopasuj"]').check()
    expect(wiersz.locator(".js-autor-picker")).to_be_visible()
    row.refresh_from_db()
    assert row.utworz_nowego is False
