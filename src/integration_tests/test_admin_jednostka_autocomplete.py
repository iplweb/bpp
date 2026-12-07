"""Formularz jednostki w adminie: jednostkę nadrzędną wybiera się przez
autocomplete (select2), zarówno w formularzu, jak i w wierszach „powiązań
jednostka-rodzic” — także w wierszu dodanym przyciskiem."""

import pytest
from django.urls import reverse
from playwright.sync_api import Page, expect

from bpp.models.jednostka import Jednostka_Rodzic
from django_bpp.playwright_util import wait_for_page_load


def _wybierz(page: Page, nazwa_pola: str, szukany: str, etykieta: str):
    kontener = page.locator(f"select[name='{nazwa_pola}'] + span.select2-container")
    kontener.scroll_into_view_if_needed()
    kontener.click()
    pole = page.locator(".select2-container--open .select2-search__field")
    pole.fill(szukany)
    wynik = page.locator(
        ".select2-container--open .select2-results__option", has_text=etykieta
    ).first
    expect(wynik).to_be_visible()
    wynik.click()
    expect(kontener.locator(".select2-selection__rendered")).to_contain_text(etykieta)


@pytest.mark.django_db(transaction=True)
def test_jednostka_nadrzedna_autocomplete_i_zapis(
    channels_live_server, admin_page: Page, jednostka, druga_jednostka
):
    admin_page.goto(
        channels_live_server.url
        + reverse("admin:bpp_jednostka_change", args=(jednostka.pk,))
    )
    wait_for_page_load(admin_page)

    _wybierz(admin_page, "parent", druga_jednostka.nazwa[:6], druga_jednostka.nazwa)

    # Wiersz „powiązania jednostka-rodzic” dodany przyciskiem.
    wiersze = admin_page.locator(
        "#jednostka_rodzic_set-group select[name$='-parent']:not([name*='__prefix__'])"
    )
    przed = wiersze.count()
    admin_page.locator(
        "#jednostka_rodzic_set-group .grp-add-handler:visible"
    ).last.click()
    expect(wiersze).to_have_count(przed + 1)
    nazwa_nowego = wiersze.last.get_attribute("name")
    _wybierz(admin_page, nazwa_nowego, druga_jednostka.nazwa[:6], druga_jednostka.nazwa)
    admin_page.locator(f"input[name='{nazwa_nowego[: -len('parent')]}od']").fill(
        "2020-01-01"
    )

    admin_page.locator("input[name='_continue']").click()
    wait_for_page_load(admin_page)

    jednostka.refresh_from_db()
    assert jednostka.parent_id == druga_jednostka.pk
    assert Jednostka_Rodzic.objects.filter(
        jednostka=jednostka, parent=druga_jednostka
    ).exists()
