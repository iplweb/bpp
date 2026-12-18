"""FD#743: „Pomiń” na ekranie paczki z „Importu wielu DOI” nie przewija
strony na samą górę.

Wcześniej przycisk wysyłał zwykły formularz, serwer odpowiadał
przekierowaniem i przeglądarka ładowała stronę od nowa — od góry listy.
Teraz przycisk idzie przez HTMX i podmienia sam fragment ``#paczka-doi``.
"""

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from importer_publikacji.models import (
    ImportSession,
    MultipleWorksImport,
    MultipleWorksImportEntry,
)


def _url_pomin(entry):
    return reverse(
        "importer_publikacji:batch-entry-skip", kwargs={"entry_id": entry.pk}
    )


def _url_paczki(batch):
    return reverse("importer_publikacji:batch-detail", kwargs={"batch_id": batch.pk})


def _paczka_doi(user, ile=2):
    batch = baker.make(MultipleWorksImport, provider_name="CrossRef", created_by=user)
    wpisy = [
        baker.make(
            MultipleWorksImportEntry,
            parent=batch,
            order=i,
            raw_bibtex=f"10.1234/fd743.{i}",
            session=None,
            skipped=False,
            parse_error="",
        )
        for i in range(ile)
    ]
    return batch, wpisy


@pytest.mark.django_db
def test_pomin_przez_htmx_oddaje_fragment_zamiast_przekierowania(
    importer_client, importer_user
):
    batch, (wpis, _drugi) = _paczka_doi(importer_user)

    resp = importer_client.post(_url_pomin(wpis), HTTP_HX_REQUEST="true")

    wpis.refresh_from_db()
    assert wpis.skipped is True
    # Fragment do podmiany, nie przekierowanie (przeładowanie = skok na górę).
    assert resp.status_code == 200
    tresc = resp.content.decode()
    assert "<html" not in tresc
    assert 'id="paczka-doi"' in tresc
    assert "(+1 pominiętych)" in tresc
    assert "Przywróć" in tresc


@pytest.mark.django_db
def test_przyciski_pomin_i_przywroc_wysylaja_przez_htmx(importer_client, importer_user):
    batch, (wpis, drugi) = _paczka_doi(importer_user)
    importer_client.post(_url_pomin(drugi))  # drugi wpis już pominięty

    tresc = importer_client.get(_url_paczki(batch)).content.decode()

    for entry in (wpis, drugi):
        assert f'hx-post="{_url_pomin(entry)}"' in tresc
    assert 'name="pomin" value="1"' in tresc  # „Pomiń” przy pierwszym
    assert 'name="pomin" value="0"' in tresc  # „Przywróć” przy drugim


@pytest.mark.django_db
def test_pomin_ustawia_stan_a_nie_przelacza(importer_client, importer_user):
    """Powtórzone (albo spóźnione) „Pomiń” nie przywraca wpisu."""
    _batch, (wpis, _drugi) = _paczka_doi(importer_user)

    for _ in range(2):
        importer_client.post(_url_pomin(wpis), {"pomin": "1"}, HTTP_HX_REQUEST="true")
    wpis.refresh_from_db()
    assert wpis.skipped is True

    importer_client.post(_url_pomin(wpis), {"pomin": "0"}, HTTP_HX_REQUEST="true")
    wpis.refresh_from_db()
    assert wpis.skipped is False


@pytest.mark.django_db
def test_pomin_zaimportowanego_przez_htmx_oddaje_swiezy_fragment(
    importer_client, importer_user
):
    """Nieaktualna lista: wpis już zaimportowany — zamiast błędu 400
    (który wyczyściłby kreator) świeży fragment ze stanem wpisu."""
    batch, (wpis, _drugi) = _paczka_doi(importer_user)
    wpis.session = baker.make(
        ImportSession, status=ImportSession.Status.COMPLETED, created_by=importer_user
    )
    wpis.save()

    resp = importer_client.post(
        _url_pomin(wpis), {"pomin": "1"}, HTTP_HX_REQUEST="true"
    )

    wpis.refresh_from_db()
    assert wpis.skipped is False
    assert resp.status_code == 200
    assert 'id="paczka-doi"' in resp.content.decode()


@pytest.mark.django_db
def test_straznik_pomin_bez_htmx_nadal_przekierowuje(importer_client, importer_user):
    """Bez JavaScriptu (zwykły POST formularza) zachowanie bez zmian."""
    batch, (wpis, _drugi) = _paczka_doi(importer_user)

    resp = importer_client.post(_url_pomin(wpis))

    wpis.refresh_from_db()
    assert wpis.skipped is True
    assert resp.status_code == 302
    assert resp["Location"] == _url_paczki(batch)


@pytest.mark.django_db
def test_straznik_paczka_bibtex_bez_zmian(importer_client, importer_user):
    """Paczka BibTeX ma własny ekran — tam nadal przekierowanie."""
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    wpis = baker.make(MultipleWorksImportEntry, parent=batch, order=0)

    resp = importer_client.post(_url_pomin(wpis), HTTP_HX_REQUEST="true")

    assert resp.status_code == 302
    assert resp["Location"] == _url_paczki(batch)


@pytest.mark.playwright
def test_pomin_nie_przewija_strony_na_gore(
    channels_live_server, admin_page: Page, admin_user, uczelnia, transactional_db
):
    batch, wpisy = _paczka_doi(admin_user, ile=40)
    page = admin_page
    page.set_viewport_size({"width": 1280, "height": 700})
    page.goto(channels_live_server.url + _url_paczki(batch))

    wiersz = page.locator("#paczka-doi-tabela tbody tr").nth(30)
    wiersz.scroll_into_view_if_needed()
    przed = page.evaluate("() => window.scrollY")
    assert przed > 500  # naprawdę jesteśmy daleko od góry

    wiersz.get_by_role("button", name="Pomiń").click()

    odswiezony = page.locator("#paczka-doi-tabela tbody tr").nth(30)
    expect(odswiezony.get_by_role("button", name="Przywróć")).to_be_visible()
    expect(page.locator("#paczka-doi-podsumowanie")).to_contain_text("(+1 pominiętych)")
    # Fokus wraca na przycisk tego samego wiersza (klawiatura: dalej Tab).
    expect(page.locator(f"#pomin-{wpisy[30].pk}")).to_be_focused()
    po = page.evaluate("() => window.scrollY")
    assert abs(po - przed) < 50
    wpisy[30].refresh_from_db()
    assert wpisy[30].skipped is True
