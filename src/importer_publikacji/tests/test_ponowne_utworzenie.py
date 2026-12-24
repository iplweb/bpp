"""Ponowne utworzenie pracy z sesji, która już ją utworzyła.

Jest możliwe (ktoś mógł skasować pracę w BPP i chce ją wprowadzić drugi
raz), ale tylko po wyraźnym potwierdzeniu na osobnej stronie. Wcześniej
„Spróbuj ponownie” po błędzie w etapie PO utworzeniu rekordu (np. kolejka
PBN) zlecało tworzenie od nowa, a zapis kroku ze starej karty w trakcie
tworzenia cofał status sesji i odblokowywał „Utwórz pracę”.
"""

from unittest.mock import patch

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from model_bakery import baker

from bpp.models import Wydawnictwo_Ciagle
from importer_publikacji.models import ImportSession
from importer_publikacji.permissions import SesjaZakonczona
from importer_publikacji.tasks import create_publication_task


@pytest.fixture
def praca(db):
    return baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Praca z importu")


def _sesja(user, status, praca=None, **kw):
    if praca is not None:
        kw["created_record_content_type"] = ContentType.objects.get_for_model(praca)
        kw["created_record_id"] = praca.pk
    return baker.make(
        ImportSession,
        created_by=user,
        status=status,
        provider_name="CrossRef",
        normalized_data={"title": "Praca z importu", "year": 2024},
        raw_data={},
        matched_data={},
        **kw,
    )


def _url(nazwa, session):
    return reverse(f"importer_publikacji:{nazwa}", args=[session.pk])


@pytest.mark.django_db
def test_task_zapamietuje_prace_mimo_bledu_po_utworzeniu(importer_user, praca):
    session = _sesja(importer_user, ImportSession.Status.CREATING)

    with (
        patch("importer_publikacji.tasks._create_publication", return_value=praca),
        patch(
            "importer_publikacji.tasks._enqueue_pbn_export",
            side_effect=RuntimeError("PBN nie działa"),
        ),
        pytest.raises(RuntimeError),
    ):
        create_publication_task.apply(args=[session.pk, importer_user.pk, True]).get()

    session.refresh_from_db()
    assert session.status == ImportSession.Status.IMPORT_FAILED
    assert session.created_record_id == praca.pk
    assert session.created_record == praca


@pytest.mark.django_db
def test_ponow_po_utworzeniu_pracy_wymaga_potwierdzenia(
    importer_user, importer_client, praca
):
    session = _sesja(
        importer_user,
        ImportSession.Status.IMPORT_FAILED,
        praca,
        last_failed_stage="create",
        last_error_message="PBN nie działa",
    )

    with patch("importer_publikacji.views.retry.create_publication_task") as task:
        response = importer_client.post(_url("task-retry", session))

    assert response.status_code == 302
    assert response["Location"] == _url("create-again", session)
    task.delay.assert_not_called()
    session.refresh_from_db()
    assert session.status == ImportSession.Status.IMPORT_FAILED
    assert session.created_record_id == praca.pk


@pytest.mark.django_db
def test_utworz_bez_potwierdzenia_gdy_praca_juz_powstala(
    importer_user, importer_client, praca
):
    session = _sesja(
        importer_user,
        ImportSession.Status.IMPORT_FAILED,
        praca,
        last_failed_stage="create",
    )

    with patch(
        "importer_publikacji.views.wizard.tworzenie.create_publication_task"
    ) as task:
        response = importer_client.post(_url("create", session))

    assert response.status_code == 302
    assert response["Location"] == _url("create-again", session)
    task.delay.assert_not_called()
    session.refresh_from_db()
    assert session.status == ImportSession.Status.IMPORT_FAILED


@pytest.mark.django_db
def test_strona_potwierdzenia_pokazuje_istniejaca_prace(
    importer_user, importer_client, praca
):
    session = _sesja(importer_user, ImportSession.Status.COMPLETED, praca)

    html = importer_client.get(_url("create-again", session)).content.decode()

    assert "Ta sesja utworzyła już pracę" in html
    assert "Praca z importu" in html
    assert session.created_record_admin_url in html
    assert 'name="potwierdz_ponowne"' in html


@pytest.mark.django_db
def test_strona_potwierdzenia_praca_w_koszu(importer_user, importer_client, praca):
    session = _sesja(importer_user, ImportSession.Status.COMPLETED, praca)
    praca.delete()
    assert Wydawnictwo_Ciagle.global_objects.filter(pk=praca.pk).exists()

    html = importer_client.get(_url("create-again", session)).content.decode()

    assert "jest w koszu" in html


@pytest.mark.django_db
def test_strona_potwierdzenia_praca_nie_istnieje(importer_user, importer_client):
    session = _sesja(
        importer_user,
        ImportSession.Status.COMPLETED,
        created_record_content_type=ContentType.objects.get_for_model(
            Wydawnictwo_Ciagle
        ),
        created_record_id=987654321,
    )

    html = importer_client.get(_url("create-again", session)).content.decode()

    assert "już nie istnieje" in html


@pytest.mark.django_db
def test_potwierdzone_ponowne_utworzenie_zakonczonej_sesji(
    importer_user, importer_client, praca
):
    session = _sesja(importer_user, ImportSession.Status.COMPLETED, praca)

    with patch(
        "importer_publikacji.views.wizard.tworzenie.create_publication_task"
    ) as task:
        task.delay.return_value.id = "ponowne-zadanie"
        response = importer_client.post(
            _url("create", session), {"potwierdz_ponowne": "1"}
        )

    assert response.status_code == 302
    assert response["Location"] == _url("task-status", session)
    task.delay.assert_called_once_with(session.pk, importer_user.pk, False)
    session.refresh_from_db()
    assert session.status == ImportSession.Status.CREATING
    assert session.celery_task_id == "ponowne-zadanie"


@pytest.mark.django_db
def test_zapis_weryfikacji_w_trakcie_tworzenia_nie_cofa_statusu(
    importer_user, importer_client
):
    session = _sesja(importer_user, ImportSession.Status.CREATING)

    response = importer_client.post(
        _url("verify", session),
        {"rodzaj_rekordu": "ciagle", "rok": "2024"},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert response["HX-Redirect"] == session.get_continue_url()
    session.refresh_from_db()
    assert session.status == ImportSession.Status.CREATING


@pytest.mark.django_db
@pytest.mark.parametrize(
    "w_bazie",
    [ImportSession.Status.CREATING, ImportSession.Status.COMPLETED],
)
def test_nieaktualny_obiekt_sesji_nie_cofa_statusu(importer_user, w_bazie):
    """Wyścig: formularz wczytał sesję przed „Utwórz pracę”, a zapisuje ją
    już po zmianie statusu w bazie — zapis jest odrzucany atomowo."""
    session = _sesja(importer_user, ImportSession.Status.REVIEW)
    nieaktualna = ImportSession.objects.get(pk=session.pk)
    ImportSession.objects.filter(pk=session.pk).update(status=w_bazie)

    nieaktualna.status = ImportSession.Status.VERIFIED
    with pytest.raises(SesjaZakonczona):
        nieaktualna.save()

    session.refresh_from_db()
    assert session.status == w_bazie


@pytest.mark.django_db
def test_strona_zakonczenia_prowadzi_do_potwierdzenia(
    importer_user, importer_client, praca
):
    session = _sesja(importer_user, ImportSession.Status.COMPLETED, praca)

    html = importer_client.get(_url("done", session)).content.decode()

    assert _url("create-again", session) in html
    assert "Publikacja została utworzona" in html


@pytest.mark.django_db
def test_strona_zakonczenia_mowi_o_usunietej_pracy(
    importer_user, importer_client, praca
):
    session = _sesja(importer_user, ImportSession.Status.COMPLETED, praca)
    praca.delete()

    html = importer_client.get(_url("done", session)).content.decode()

    assert "Utworzona praca została usunięta" in html
    assert "jest w koszu" in html
    assert "Publikacja została utworzona" not in html


@pytest.mark.django_db
def test_strona_potwierdzenia_dla_sesji_w_bledzie(
    importer_user, importer_client, praca
):
    session = _sesja(
        importer_user,
        ImportSession.Status.IMPORT_FAILED,
        praca,
        last_failed_stage="create",
        last_error_message="PBN nie działa",
    )

    html = importer_client.get(_url("create-again", session)).content.decode()
    assert "Ta sesja utworzyła już pracę" in html
    assert _url("task-status", session) in html

    blad = importer_client.get(_url("task-status", session)).content.decode()
    assert "Praca została już utworzona w BPP" in blad


@pytest.mark.django_db
def test_bez_utworzonej_pracy_potwierdzenie_zbedne(importer_user, importer_client):
    session = _sesja(importer_user, ImportSession.Status.REVIEW)

    response = importer_client.get(_url("create-again", session))

    assert response.status_code == 302
    assert response["Location"] == _url("review", session)
