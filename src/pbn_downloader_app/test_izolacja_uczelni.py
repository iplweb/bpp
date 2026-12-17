"""Zadania pobierania z PBN w instalacji wielouczelnianej.

Zadania instytucji (publikacje/oświadczenia instytucji, osoby z instytucji)
są per uczelnia: status, „czy coś już działa”, sprzątanie i anulowanie
dotyczą tylko uczelni z domeny. Zadania czasopism zostają globalne.
"""

import json
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth.models import Group
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from fixtures.conftest_multisite import make_request_for_site
from pbn_downloader_app.models import (
    PbnDownloadTask,
    PbnInstitutionPeopleTask,
    PbnJournalsDownloadTask,
)
from pbn_downloader_app.tasks import create_task_with_lock
from pbn_downloader_app.views import (
    CancelJournalsTaskView,
    CancelPeopleTaskView,
    CancelTaskView,
    PbnDownloaderMainView,
    PeopleTaskStatusView,
    StartJournalsDownloadView,
    StartPbnDownloadView,
    StartPbnPeopleDownloadView,
    TaskStatusView,
)


@pytest.fixture
def redaktor(django_user_model, settings):
    settings.ALLOWED_HOSTS = ["*"]
    user = django_user_model.objects.create_user(
        username="redaktor-pbn", password="x" + "y1"
    )
    user.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    pbn_user = MagicMock()
    pbn_user.pbn_token_dla.return_value = "tok" + "en"
    pbn_user.pbn_token_possibly_valid.return_value = True
    user.get_pbn_user = lambda: pbn_user
    return user


def _request(site, user):
    request = make_request_for_site(site, user=user)
    request.session = {}
    return request


def _json(response):
    return json.loads(response.content)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "model,widok,zadanie",
    [
        (
            PbnDownloadTask,
            StartPbnDownloadView,
            "pbn_downloader_app.views.download_institution_publications",
        ),
        (
            PbnInstitutionPeopleTask,
            StartPbnPeopleDownloadView,
            "pbn_downloader_app.views.download_institution_people",
        ),
    ],
)
def test_zadanie_innej_uczelni_nie_blokuje_startu(
    uczelnia1, uczelnia2, site1, redaktor, model, widok, zadanie
):
    baker.make(model, status="running", uczelnia=uczelnia2)
    # Stary wiersz bez uczelni też nie blokuje.
    baker.make(model, status="running", uczelnia=None)

    with patch(zadanie) as mock_task:
        odp = _json(widok().post(_request(site1, redaktor)))

    assert odp["success"] is True, odp
    mock_task.delay.assert_called_once()


@pytest.mark.django_db
def test_zadanie_tej_samej_uczelni_blokuje_start(uczelnia1, uczelnia2, site1, redaktor):
    baker.make(PbnDownloadTask, status="running", uczelnia=uczelnia1)

    with patch(
        "pbn_downloader_app.views.download_institution_publications"
    ) as mock_task:
        odp = _json(StartPbnDownloadView().post(_request(site1, redaktor)))

    assert odp["success"] is False
    mock_task.delay.assert_not_called()


@pytest.mark.django_db
def test_czasopisma_zostaja_globalne(uczelnia1, uczelnia2, site1, redaktor):
    baker.make(PbnJournalsDownloadTask, status="running")

    with patch("pbn_downloader_app.views.download_journals") as mock_task:
        odp = _json(StartJournalsDownloadView().post(_request(site1, redaktor)))

    assert odp["success"] is False
    mock_task.delay.assert_not_called()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "model,widok",
    [
        (PbnDownloadTask, TaskStatusView),
        (PbnInstitutionPeopleTask, PeopleTaskStatusView),
    ],
)
def test_status_tylko_zadan_uczelni(
    uczelnia1, uczelnia2, site1, redaktor, model, widok
):
    moje = baker.make(model, status="completed", uczelnia=uczelnia1)
    baker.make(model, status="running", uczelnia=uczelnia2)

    odp = _json(widok().get(_request(site1, redaktor)))

    assert odp["is_running"] is False
    assert odp["latest_task"]["id"] == moje.pk


@pytest.mark.django_db
def test_panel_glowny_tylko_zadan_uczelni(uczelnia1, uczelnia2, site1, redaktor):
    baker.make(PbnDownloadTask, status="completed", uczelnia=uczelnia2)
    baker.make(PbnInstitutionPeopleTask, status="completed", uczelnia=uczelnia2)
    czasopisma = baker.make(PbnJournalsDownloadTask, status="completed")

    view = PbnDownloaderMainView()
    view.request = _request(site1, redaktor)
    ctx = view.get_context_data()

    assert ctx["latest_task"] is None
    assert ctx["latest_people_task"] is None
    assert ctx["latest_journals_task"] == czasopisma


@pytest.mark.django_db
@pytest.mark.parametrize(
    "model,widok",
    [
        (PbnDownloadTask, CancelTaskView),
        (PbnInstitutionPeopleTask, CancelPeopleTaskView),
    ],
)
def test_anulowanie_tylko_zadania_uczelni(
    uczelnia1, uczelnia2, site1, redaktor, model, widok
):
    obce = baker.make(model, status="running", uczelnia=uczelnia2)

    odp = _json(widok().post(_request(site1, redaktor)))
    assert odp["success"] is False
    obce.refresh_from_db()
    assert obce.status == "running"

    # Zawieszone zadanie własnej uczelni da się zresetować, żeby uruchomić je
    # ponownie.
    moje = baker.make(model, status="running", uczelnia=uczelnia1)
    odp = _json(widok().post(_request(site1, redaktor)))
    assert odp["success"] is True
    moje.refresh_from_db()
    assert moje.status == "failed"


@pytest.mark.django_db
def test_anulowanie_czasopism_globalne(uczelnia1, uczelnia2, site1, redaktor):
    zadanie = baker.make(PbnJournalsDownloadTask, status="running")

    odp = _json(CancelJournalsTaskView().post(_request(site1, redaktor)))

    assert odp["success"] is True
    zadanie.refresh_from_db()
    assert zadanie.status == "failed"


@pytest.mark.django_db
def test_sprzatanie_tylko_zadan_uczelni(uczelnia1, uczelnia2):
    from datetime import timedelta

    from django.utils import timezone

    stare = timezone.now() - timedelta(hours=48)
    moje = baker.make(PbnDownloadTask, status="running", uczelnia=uczelnia1)
    obce = baker.make(PbnDownloadTask, status="running", uczelnia=uczelnia2)
    PbnDownloadTask.objects.filter(pk__in=[moje.pk, obce.pk]).update(started_at=stare)

    assert PbnDownloadTask.cleanup_stale_running_tasks(uczelnia=uczelnia1) == 1

    moje.refresh_from_db()
    obce.refresh_from_db()
    assert moje.status == "failed"
    assert obce.status == "running"


@pytest.mark.django_db
def test_create_task_with_lock_zapisuje_uczelnie(uczelnia1, uczelnia2, redaktor):
    baker.make(PbnDownloadTask, status="running", uczelnia=uczelnia2)

    zadanie = create_task_with_lock(PbnDownloadTask, redaktor, "start", uczelnia1)

    assert zadanie.uczelnia == uczelnia1
    with pytest.raises(ValueError):
        create_task_with_lock(PbnDownloadTask, redaktor, "start", uczelnia1)
