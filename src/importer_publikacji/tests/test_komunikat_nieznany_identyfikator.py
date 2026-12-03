"""Literówka w identyfikatorze to nie „problem dostawcy”.

Przypadek z testów: DOI ``10.3846/tede.2026.2554`` (bez ostatniej cyfry)
dawał „Problem dostawcy: nie udało się pobrać danych”.
"""

from unittest.mock import patch

import pytest

from importer_publikacji.models import ImportSession
from importer_publikacji.tasks import fetch_session_task


def _pobierz(importer_user, dostawca, identyfikator):
    sesja = ImportSession.objects.create(
        created_by=importer_user,
        provider_name=dostawca,
        identifier=identyfikator,
        raw_data={},
        normalized_data={},
        status=ImportSession.Status.FETCHING,
    )
    fetch_session_task.apply(args=[sesja.pk, importer_user.pk])
    sesja.refresh_from_db()
    assert sesja.status == ImportSession.Status.IMPORT_FAILED
    return sesja.last_error_message


@pytest.mark.django_db
def test_nieznany_doi(importer_user):
    with patch(
        "crossref_bpp.models.CrossrefAPICacheManager.api_get_by_doi",
        return_value=None,
    ):
        komunikat = _pobierz(importer_user, "CrossRef", "10.3846/tede.2026.2554")
    assert komunikat.startswith("CrossRef nie zna numeru DOI „10.3846/tede.2026.2554”")
    assert "Problem dostawcy" not in komunikat


@pytest.mark.django_db
def test_brak_pracy_w_pbn(importer_user):
    from pbn_api.exceptions import PublicationNotFound

    brak = PublicationNotFound(422, "/api/v1/publications/id/x", "was not exists!")
    with patch("importer_publikacji.providers.pbn._get_pbn_client") as klient:
        klient.return_value.get_publication_by_id.side_effect = brak
        komunikat = _pobierz(importer_user, "PBN", "5e709189878c28a04737dc6f")
    assert komunikat.startswith("W PBN nie ma pracy o identyfikatorze")


@pytest.mark.django_db
def test_strona_bledu_wyroznia_doi_i_pozwala_poprawic(importer_client, importer_user):
    """Zgłoszone przy testach: kropka na końcu DOI była niewidoczna
    w komunikacie, a z błędu nie dało się wrócić do formularza z wpisanym
    DOI, żeby go poprawić."""
    from django.urls import reverse

    with patch(
        "crossref_bpp.models.CrossrefAPICacheManager.api_get_by_doi",
        return_value=None,
    ):
        _pobierz(importer_user, "CrossRef", "10.35808/ersj/4029.")
    sesja = ImportSession.objects.get(identifier="10.35808/ersj/4029.")

    tresc = importer_client.get(
        reverse("importer_publikacji:task-status", args=[sesja.pk])
    ).content.decode()

    assert '<code class="identyfikator">10.35808/ersj/4029.</code>' in tresc
    assert "?provider=CrossRef&amp;identifier=10.35808/ersj/4029." in tresc
    assert "Popraw i pobierz ponownie" in tresc


def test_wyroznienie_escapuje_html():
    from importer_publikacji.templatetags.importer_tags import (
        wyroznij_identyfikatory,
    )

    wynik = wyroznij_identyfikatory("DOI „<b>x</b>” nie istnieje")
    assert wynik == (
        'DOI <code class="identyfikator">&lt;b&gt;x&lt;/b&gt;</code> nie istnieje'
    )
