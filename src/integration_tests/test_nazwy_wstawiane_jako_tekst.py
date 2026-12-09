"""Nazwy jednostek i nazwiska autorów są zwykłym tekstem — JavaScript
importera publikacji i panelu filtrów listy w adminie nie może po
odkodowaniu wstawić ich do strony jako HTML (GHSA-27vf-275g-9h6r).

Nazwa zawiera znacznik ``<img>`` z ``onerror``, który podbija licznik
``window.__xss``. Test sprawdza, że licznik się nie zmienia, a nazwa jest
widoczna dosłownie.
"""

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Autor, Jednostka
from django_bpp.playwright_util import wait_for_page_load
from importer_publikacji.models import (
    ImportedAuthor,
    ImportedAuthor_Candidate,
    ImportSession,
)

ZNACZNIK = '<img src=x onerror="window.__xss=(window.__xss||0)+1">'
NAZWA_JEDNOSTKI = "Katedra " + ZNACZNIK
NAZWISKO = "Kowalski" + ZNACZNIK


def _brak_wykonania(page: Page):
    # onerror odpala się asynchronicznie, po nieudanym ładowaniu obrazka.
    page.wait_for_timeout(1000)
    assert page.evaluate("window.__xss || 0") == 0
    assert page.locator("img[src='x']").count() == 0


@pytest.fixture
def jednostka_z_html(jednostka):
    Jednostka.objects.filter(pk=jednostka.pk).update(nazwa=NAZWA_JEDNOSTKI)
    jednostka.refresh_from_db()
    return jednostka


@pytest.mark.django_db(transaction=True)
def test_importer_autorzy_nazwy_jako_tekst(
    channels_live_server, admin_page: Page, admin_user, uczelnia, jednostka_z_html
):
    autor = baker.make(
        Autor, nazwisko=NAZWISKO, imiona="Jan", aktualna_jednostka=jednostka_z_html
    )
    sesja = ImportSession.objects.create(
        created_by=admin_user,
        provider_name="CrossRef",
        identifier="10.1/ghsa",
        raw_data={},
        normalized_data={"title": "Praca", "year": 2024, "authors": []},
    )
    importowany = baker.make(
        ImportedAuthor,
        session=sesja,
        order=0,
        family_name="Kowalski",
        given_name="Jan",
        match_status=ImportedAuthor.MatchStatus.MANUAL,
        matched_autor=autor,
        matched_jednostka=jednostka_z_html,
        zapisany_jako="Kowalski Jan",
    )
    baker.make(
        ImportedAuthor_Candidate,
        imported_author=importowany,
        autor=autor,
        pewnosc=1.0,
        powod="nazwisko",
    )
    tekst_jednostki = str(jednostka_z_html)
    tekst_autora = str(autor)
    assert ZNACZNIK in tekst_jednostki and ZNACZNIK in tekst_autora

    page = admin_page
    page.goto(
        channels_live_server.url
        + reverse("importer_publikacji:authors", args=(sesja.pk,))
    )
    wait_for_page_load(page)

    # Filtr kolumny „Jednostka” (DataTables) budowany po załadowaniu strony.
    opcje = page.locator("select[data-col='5'] option")
    expect(opcje).to_have_count(2)
    assert opcje.nth(1).text_content() == tekst_jednostki
    assert opcje.nth(1).get_attribute("value") == tekst_jednostki
    _brak_wykonania(page)

    # Modal edycji: autor i jednostka z atrybutów data-* wiersza.
    page.locator(f"#author-row-{importowany.pk} .btn-edit-author").click()
    expect(page.locator("#author-edit-modal")).to_be_visible()
    assert (
        page.locator("#modal-autor-select option:checked").text_content()
        == tekst_autora
    )
    assert (
        page.locator("#modal-jednostka-select option:checked").text_content()
        == tekst_jednostki
    )
    _brak_wykonania(page)

    # Klik w kandydata w modalu (atrybuty data-* przycisku).
    przycisk = page.locator(".modal-candidate-button").first
    expect(przycisk).to_be_visible()
    przycisk.click()
    assert (
        page.locator("#modal-autor-select option:checked").text_content()
        == tekst_autora
    )
    assert (
        page.locator("#modal-jednostka-select option:checked").text_content()
        == tekst_jednostki
    )
    _brak_wykonania(page)

    # Krok przeglądu: ten sam filtr kolumny „Jednostka”.
    page.goto(
        channels_live_server.url
        + reverse("importer_publikacji:review", args=(sesja.pk,))
    )
    wait_for_page_load(page)
    opcje = page.locator("#review-authors-table select[data-col='3'] option")
    expect(opcje).to_have_count(2)
    assert opcje.nth(1).text_content() == tekst_jednostki
    _brak_wykonania(page)


@pytest.mark.django_db(transaction=True)
def test_admin_filtr_jednostki_nazwa_jako_tekst(
    channels_live_server, admin_page: Page, jednostka_z_html
):
    baker.make(Autor, nazwisko="Nowak", aktualna_jednostka=jednostka_z_html)
    tekst_jednostki = str(jednostka_z_html)

    page = admin_page
    page.goto(channels_live_server.url + reverse("admin:bpp_autor_changelist"))
    wait_for_page_load(page)
    _brak_wykonania(page)

    page.locator("#filter-panel-toggle").click()
    link = page.locator("a.filter-option-link", has_text=tekst_jednostki)
    expect(link).to_have_count(1)
    lista = link.evaluate("el => el.closest('ul.filter-options').id")
    page.locator(f".filter-collapsible[data-filter-id='{lista}']").click()
    expect(link).to_be_visible()
    link.click()

    wybrana = page.locator(".filter-collapsible.has-selection .selected-filter-value")
    expect(wybrana.first).to_contain_text(tekst_jednostki)
    _brak_wykonania(page)
