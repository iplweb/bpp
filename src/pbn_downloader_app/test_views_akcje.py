"""Zachowanie widoków uruchamiających, ponawiających i anulujących zadania
pobierania z PBN — dokładne komunikaty, logi i argumenty zadań Celery."""

import json
import logging
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from bpp.const import GR_WPROWADZANIE_DANYCH
from fixtures.conftest_multisite import make_request_for_site
from pbn_downloader_app import views
from pbn_downloader_app.models import (
    PbnDownloadTask,
    PbnInstitutionPeopleTask,
    PbnJournalsDownloadTask,
)

PUBLIKACJE = (PbnDownloadTask, "download_institution_publications")
OSOBY = (PbnInstitutionPeopleTask, "download_institution_people")
CZASOPISMA = (PbnJournalsDownloadTask, "download_journals")

TRWA_PUBLIKACJE = (
    "Zadanie pobierania jest już uruchomione. Proszę poczekać na jego zakończenie."
)
TRWA_OSOBY = (
    "Zadanie pobierania osób jest już uruchomione. Proszę poczekać na jego zakończenie."
)
TRWA_CZASOPISMA = (
    "Zadanie pobierania źródeł jest już uruchomione. "
    "Proszę poczekać na jego zakończenie."
)

# widok, (model, zadanie), już trwa, sukces, błąd kolejki, wpis w logu
URUCHOMIENIA = [
    pytest.param(
        views.StartPbnDownloadView,
        PUBLIKACJE,
        TRWA_PUBLIKACJE,
        "Zadanie pobierania rozpoczęte.",
        "Nie udało się uruchomić zadania. Prosimy spróbować później.",
        "Nie udało się dodać zadania do kolejki Celery",
        id="publikacje-start",
    ),
    pytest.param(
        views.RetryTaskView,
        PUBLIKACJE,
        TRWA_PUBLIKACJE,
        "Zadanie pobierania uruchomione ponownie.",
        "Nie udało się ponownie uruchomić zadania. Prosimy spróbować później.",
        "Nie udało się dodać zadania do kolejki Celery (retry)",
        id="publikacje-ponowienie",
    ),
    pytest.param(
        views.StartPbnPeopleDownloadView,
        OSOBY,
        TRWA_OSOBY,
        "Zadanie pobierania osób rozpoczęte.",
        "Nie udało się uruchomić zadania pobierania osób. Prosimy spróbować później.",
        "Nie udało się dodać zadania pobierania osób do kolejki Celery",
        id="osoby-start",
    ),
    pytest.param(
        views.RetryPeopleTaskView,
        OSOBY,
        TRWA_OSOBY,
        "Zadanie pobierania osób uruchomione ponownie.",
        "Nie udało się ponownie uruchomić zadania pobierania osób. "
        "Prosimy spróbować później.",
        "Nie udało się dodać zadania pobierania osób do kolejki Celery (retry)",
        id="osoby-ponowienie",
    ),
    pytest.param(
        views.StartJournalsDownloadView,
        CZASOPISMA,
        TRWA_CZASOPISMA,
        "Zadanie pobierania źródeł rozpoczęte.",
        "Nie udało się uruchomić zadania pobierania źródeł. Prosimy spróbować później.",
        "Nie udało się dodać zadania pobierania źródeł do kolejki Celery",
        id="czasopisma-start",
    ),
    pytest.param(
        views.RetryJournalsTaskView,
        CZASOPISMA,
        TRWA_CZASOPISMA,
        "Zadanie pobierania źródeł uruchomione ponownie.",
        "Nie udało się ponownie uruchomić zadania pobierania źródeł. "
        "Prosimy spróbować później.",
        "Nie udało się dodać zadania pobierania źródeł do kolejki Celery (retry)",
        id="czasopisma-ponowienie",
    ),
]

ANULOWANIA = [
    pytest.param(
        views.CancelTaskView,
        PbnDownloadTask,
        "Brak uruchomionego zadania do anulowania.",
        "Zadanie zostało anulowane.",
        id="publikacje",
    ),
    pytest.param(
        views.CancelPeopleTaskView,
        PbnInstitutionPeopleTask,
        "Brak uruchomionego zadania pobierania osób do anulowania.",
        "Zadanie pobierania osób zostało anulowane.",
        id="osoby",
    ),
    pytest.param(
        views.CancelJournalsTaskView,
        PbnJournalsDownloadTask,
        "Brak uruchomionego zadania pobierania źródeł do anulowania.",
        "Zadanie pobierania źródeł zostało anulowane.",
        id="czasopisma",
    ),
]

WSZYSTKIE_WIDOKI = [p.values[0] for p in URUCHOMIENIA + ANULOWANIA]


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


def _post(widok, site, user):
    request = make_request_for_site(site, user=user)
    request.method = "POST"
    request.session = {}
    return widok.as_view()(request)


def _json(response):
    assert response.status_code == 200
    return json.loads(response.content)


def _zadanie(model, uczelnia, user, **kwargs):
    if model.PER_UCZELNIA:
        kwargs["uczelnia"] = uczelnia
    return model.objects.create(user=user, status="running", **kwargs)


@pytest.mark.django_db
@pytest.mark.parametrize("widok,co,trwa,sukces,blad,log", URUCHOMIENIA)
def test_uruchomienie_zleca_zadanie(
    widok, co, trwa, sukces, blad, log, uczelnia1, site1, redaktor
):
    with patch(f"pbn_downloader_app.views.{co[1]}") as zadanie:
        dane = _json(_post(widok, site1, redaktor))

    assert dane == {"success": True, "message": sukces}
    zadanie.delay.assert_called_once_with(redaktor.pk, uczelnia_id=uczelnia1.pk)


@pytest.mark.django_db
@pytest.mark.parametrize("widok,co,trwa,sukces,blad,log", URUCHOMIENIA)
@pytest.mark.parametrize(
    "metoda,komunikat",
    [
        (
            "pbn_token_dla",
            "Nie jesteś zalogowany w PBN. Proszę najpierw zalogować się do PBN.",
        ),
        (
            "pbn_token_possibly_valid",
            "Twój token PBN wygasł. Proszę zalogować się ponownie do PBN.",
        ),
    ],
)
def test_uruchomienie_wymaga_waznego_tokenu(
    metoda,
    komunikat,
    widok,
    co,
    trwa,
    sukces,
    blad,
    log,
    uczelnia1,
    site1,
    redaktor,
):
    getattr(redaktor.get_pbn_user(), metoda).return_value = None

    with patch(f"pbn_downloader_app.views.{co[1]}") as zadanie:
        dane = _json(_post(widok, site1, redaktor))

    assert dane == {"success": False, "error": komunikat}
    getattr(redaktor.get_pbn_user(), metoda).assert_called_once_with(uczelnia1)
    zadanie.delay.assert_not_called()


@pytest.mark.django_db
@pytest.mark.parametrize("widok,co,trwa,sukces,blad,log", URUCHOMIENIA)
def test_uruchomienie_blokuje_trwajace_zadanie(
    widok, co, trwa, sukces, blad, log, uczelnia1, site1, redaktor
):
    _zadanie(co[0], uczelnia1, redaktor)

    with patch(f"pbn_downloader_app.views.{co[1]}") as zadanie:
        dane = _json(_post(widok, site1, redaktor))

    assert dane == {"success": False, "error": trwa}
    zadanie.delay.assert_not_called()


@pytest.mark.django_db
@pytest.mark.parametrize("widok,co,trwa,sukces,blad,log", URUCHOMIENIA)
def test_uruchomienie_sprzata_osierocone_zadanie(
    widok, co, trwa, sukces, blad, log, uczelnia1, site1, redaktor
):
    model = co[0]
    stare = _zadanie(model, uczelnia1, redaktor)
    # started_at jest auto_now_add — przesuwamy przez update().
    model.objects.filter(pk=stare.pk).update(
        started_at=timezone.now() - timedelta(hours=25)
    )

    with patch(f"pbn_downloader_app.views.{co[1]}") as zadanie:
        dane = _json(_post(widok, site1, redaktor))

    assert dane["success"] is True
    zadanie.delay.assert_called_once()
    stare.refresh_from_db()
    assert stare.status == "failed"


@pytest.mark.django_db
@pytest.mark.parametrize("widok,co,trwa,sukces,blad,log", URUCHOMIENIA)
def test_uruchomienie_blad_kolejki(
    widok, co, trwa, sukces, blad, log, uczelnia1, site1, redaktor
):
    # Własny uchwyt zamiast caplog: konfiguracja LOGGING może wyłączać
    # propagację.
    with (
        patch(f"pbn_downloader_app.views.{co[1]}") as zadanie,
        patch.object(views.logger, "handle") as handle,
    ):
        zadanie.delay.side_effect = RuntimeError("broker")
        dane = _json(_post(widok, site1, redaktor))

    assert dane == {"success": False, "error": blad}
    (wpis,) = [c.args[0] for c in handle.call_args_list]
    assert wpis.getMessage() == log
    assert wpis.levelno == logging.ERROR
    assert wpis.exc_info[0] is RuntimeError


@pytest.mark.django_db
@pytest.mark.parametrize("widok,model,brak,sukces", ANULOWANIA)
def test_anulowanie_bez_zadania(widok, model, brak, sukces, uczelnia1, site1, redaktor):
    dane = _json(_post(widok, site1, redaktor))

    assert dane == {"success": False, "error": brak}


@pytest.mark.django_db
@pytest.mark.parametrize("widok,model,brak,sukces", ANULOWANIA)
def test_anulowanie_trwajacego_zadania(
    widok, model, brak, sukces, uczelnia1, site1, redaktor
):
    zadanie = _zadanie(model, uczelnia1, redaktor)

    dane = _json(_post(widok, site1, redaktor))

    assert dane == {"success": True, "message": sukces}
    zadanie.refresh_from_db()
    assert zadanie.status == "failed"
    assert zadanie.error_message == "Zadanie anulowane przez użytkownika"
    assert zadanie.completed_at is not None


@pytest.mark.django_db
@pytest.mark.parametrize("widok", WSZYSTKIE_WIDOKI)
def test_widoki_wymagaja_grupy(widok, uczelnia1, site1, redaktor):
    redaktor.groups.clear()
    with pytest.raises(PermissionDenied):
        _post(widok, site1, redaktor)


@pytest.mark.django_db
@pytest.mark.parametrize("widok", WSZYSTKIE_WIDOKI)
def test_widoki_anonim_na_logowanie(widok, uczelnia1, site1, settings):
    settings.ALLOWED_HOSTS = ["*"]
    odpowiedz = _post(widok, site1, AnonymousUser())
    assert odpowiedz.status_code == 302
    assert "/login/" in odpowiedz.url


@pytest.mark.django_db
@pytest.mark.parametrize("widok", WSZYSTKIE_WIDOKI)
def test_widoki_tylko_post(widok, uczelnia1, site1, redaktor):
    request = make_request_for_site(site1, user=redaktor)
    request.method = "GET"
    assert widok.as_view()(request).status_code == 405
