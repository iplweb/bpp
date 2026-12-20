"""Sesja, z której utworzono pracę, jest tylko do podglądu — także po
stronie serwera. Wcześniej zapis kroku (np. weryfikacji) wysłany ze starej
karty cofał status, a „Utwórz pracę” tworzyło drugi rekord."""

import pytest
from django.urls import reverse
from model_bakery import baker

from importer_publikacji.models import ImportedAuthor, ImportSession

ADRESY_SESJI = [
    "verify",
    "zrodla",
    "zrodla-z-pbn",
    "source",
    "authors-create-unmatched",
    "authors-set-orcids",
    "authors-confirm",
    "punktacja",
    "pbn",
    "pbn-select",
    "pbn-clear",
    "create",
    "cancel",
    "zgloszenie-wybierz",
    "task-retry",
]

ADRESY_AUTORA = [
    "author-match",
    "author-delete",
    "author-create-new",
    "author-set-orcid",
    "author-set-pbn-uid",
    "author-use-pbn-person",
]


@pytest.fixture
def zakonczona(importer_user):
    session = baker.make(
        ImportSession,
        created_by=importer_user,
        status=ImportSession.Status.COMPLETED,
        provider_name="CrossRef",
        normalized_data={"title": "Praca"},
        raw_data={},
        matched_data={},
    )
    autor = baker.make(ImportedAuthor, session=session, order=0, family_name="Kowalski")
    return session, autor


def _sprawdz_bez_zmian(response, session, autor):
    assert response.status_code in (200, 302)
    session.refresh_from_db()
    assert session.status == ImportSession.Status.COMPLETED
    assert ImportedAuthor.objects.filter(pk=autor.pk).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa", ADRESY_SESJI)
def test_zapis_zakonczonej_sesji_odrzucony(nazwa, zakonczona, importer_client):
    session, autor = zakonczona
    response = importer_client.post(
        reverse(f"importer_publikacji:{nazwa}", args=[session.pk]),
        {"mongo_id": "x", "zadne": "1"},
        HTTP_HX_REQUEST="true",
    )
    _sprawdz_bez_zmian(response, session, autor)
    assert response.headers.get("HX-Redirect") == session.get_continue_url()


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa", ADRESY_AUTORA)
def test_zapis_autora_zakonczonej_sesji_odrzucony(nazwa, zakonczona, importer_client):
    session, autor = zakonczona
    response = importer_client.post(
        reverse(f"importer_publikacji:{nazwa}", args=[session.pk, autor.pk])
    )
    _sprawdz_bez_zmian(response, session, autor)
    assert response["Location"] == session.get_continue_url()


@pytest.mark.django_db
def test_podglad_zakonczonej_sesji_dziala(zakonczona, importer_client):
    session, _ = zakonczona
    response = importer_client.get(
        reverse("importer_publikacji:verify", args=[session.pk])
    )
    assert response.status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("htmx", [False, True])
def test_naglowek_strony_bledu(htmx, importer_user, importer_client):
    session = baker.make(
        ImportSession,
        created_by=importer_user,
        status=ImportSession.Status.IMPORT_FAILED,
        last_error_message="Błąd",
        raw_data={},
        normalized_data={},
        matched_data={},
    )
    extra = {"HTTP_HX_REQUEST": "true"} if htmx else {}
    html = importer_client.get(
        reverse("importer_publikacji:task-status", args=[session.pk]), **extra
    ).content.decode()

    assert "Import publikacji nie powiódł się" in html
    assert "Trwa import publikacji" not in html
    assert ('hx-swap-oob="true"' in html) is htmx
