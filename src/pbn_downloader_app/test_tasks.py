"""Tests for pbn_downloader_app Celery tasks."""

from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from model_bakery import baker

from pbn_downloader_app.models import (
    PbnDownloadTask,
    PbnInstitutionPeopleTask,
    PbnJournalsDownloadTask,
)
from pbn_downloader_app.tasks import (
    create_task_with_lock,
    download_institution_people,
    download_institution_publications,
    download_journals,
    get_pbn_client,
    mark_task_completed,
    mark_task_failed,
    validate_pbn_user,
)

User = get_user_model()


# ============================================================================
# Helper function tests
# ============================================================================


@pytest.mark.django_db
def test_validate_pbn_user_success(uczelnia, token_pbn):
    """Test validate_pbn_user with valid user and token."""
    user = User.objects.create_user("testuser", password="testpass")
    token_pbn(user, uczelnia, "valid-token")

    result_user, result_pbn_user = validate_pbn_user(user.pk, uczelnia)

    assert result_user.pk == user.pk
    assert result_pbn_user.pbn_token_dla(uczelnia) == "valid-token"


@pytest.mark.django_db
def test_validate_pbn_user_no_token(uczelnia):
    """Test validate_pbn_user raises ValueError when no token."""
    user = User.objects.create_user("testuser", password="testpass")

    with pytest.raises(ValueError) as exc_info:
        validate_pbn_user(user.pk, uczelnia)

    assert "not authorized" in str(exc_info.value)


@pytest.mark.django_db
def test_validate_pbn_user_token_innej_uczelni(uczelnia, token_pbn):
    """Token wydany dla aplikacji PBN innej uczelni nie autoryzuje tej."""
    from django.contrib.sites.models import Site

    from bpp.models import Uczelnia

    druga = Uczelnia.objects.create(
        skrot="DR",
        nazwa="Druga",
        site=Site.objects.create(domain="druga.testserver", name="druga"),
    )
    user = User.objects.create_user("testuser", password="testpass")
    token_pbn(user, druga)

    with pytest.raises(ValueError, match="not authorized"):
        validate_pbn_user(user.pk, uczelnia)


@pytest.mark.django_db
def test_validate_pbn_user_expired_token(uczelnia, token_pbn):
    """Test validate_pbn_user raises ValueError when token is expired."""
    from datetime import timedelta

    from django.utils import timezone

    user = User.objects.create_user("testuser", password="testpass")
    token_pbn(user, uczelnia, updated=timezone.now() - timedelta(days=30))

    with pytest.raises(ValueError) as exc_info:
        validate_pbn_user(user.pk, uczelnia)

    assert "invalid or expired" in str(exc_info.value)


@pytest.mark.django_db
def test_create_task_with_lock_success():
    """Test create_task_with_lock creates task when none running."""
    user = User.objects.create_user("testuser", password="testpass")

    task = create_task_with_lock(PbnDownloadTask, user, "Starting...")

    assert task.pk is not None
    assert task.status == "running"
    assert task.current_step == "Starting..."
    assert task.progress_percentage == 0


@pytest.mark.django_db
def test_create_task_with_lock_fails_when_running():
    """Test create_task_with_lock raises ValueError when task already running."""
    user = User.objects.create_user("testuser", password="testpass")

    PbnDownloadTask.objects.create(user=user, status="running")

    with pytest.raises(ValueError) as exc_info:
        create_task_with_lock(PbnDownloadTask, user, "Starting...")

    assert "already running" in str(exc_info.value)


@pytest.mark.django_db
def test_mark_task_completed():
    """Test mark_task_completed sets correct status."""
    user = User.objects.create_user("testuser", password="testpass")
    task = PbnDownloadTask.objects.create(user=user, status="running")

    mark_task_completed(task, "Done successfully")

    task.refresh_from_db()
    assert task.status == "completed"
    assert task.current_step == "Done successfully"
    assert task.progress_percentage == 100
    assert task.completed_at is not None


@pytest.mark.django_db
def test_mark_task_failed():
    """Test mark_task_failed sets error status."""
    user = User.objects.create_user("testuser", password="testpass")
    task = PbnDownloadTask.objects.create(user=user, status="running")

    mark_task_failed(task, Exception("Test error"))

    task.refresh_from_db()
    assert task.status == "failed"
    assert "Test error" in task.error_message
    assert task.completed_at is not None


@pytest.mark.django_db
def test_mark_task_failed_handles_none():
    """Test mark_task_failed handles None task_record gracefully."""
    mark_task_failed(None, Exception("Test error"))


@pytest.mark.django_db
def test_get_pbn_client_success(uczelnia):
    """get_pbn_client buduje klienta przez kanoniczną Uczelnia.pbn_client()
    dla konkretnej (przekazanej po id) uczelni."""

    class MockPbnUser:
        def pbn_token_dla(self, uczelnia):
            return "valid-token"

    uczelnia.pbn_app_name = "test-app"
    uczelnia.pbn_app_token = "test-app-token"
    uczelnia.pbn_api_root = "https://pbn-api.test/"
    uczelnia.save()

    client, returned_uczelnia = get_pbn_client(MockPbnUser(), uczelnia.pk)

    assert client is not None
    assert returned_uczelnia == uczelnia


@pytest.mark.django_db
def test_get_pbn_client_requires_uczelnia_id():
    """Bez uczelnia_id => ValueError (brak fallbacku do get_default())."""

    class MockPbnUser:
        def pbn_token_dla(self, uczelnia):
            return "valid-token"

    with pytest.raises(ValueError) as exc_info:
        get_pbn_client(MockPbnUser(), None)

    assert "uczelnia_id" in str(exc_info.value)


@pytest.mark.django_db
def test_get_pbn_client_incomplete_config(uczelnia):
    """Niekompletna konfiguracja PBN uczelni => ImproperlyConfigured
    (rzucane przez kanoniczną Uczelnia.pbn_client())."""
    from django.core.exceptions import ImproperlyConfigured

    class MockPbnUser:
        def pbn_token_dla(self, uczelnia):
            return "valid-token"

    # pbn_app_name has NOT NULL constraint, so use empty string to test
    uczelnia.pbn_app_name = ""
    uczelnia.pbn_app_token = "test-token"
    uczelnia.pbn_api_root = "https://pbn-api.test/"
    uczelnia.save()

    with pytest.raises(ImproperlyConfigured) as exc_info:
        get_pbn_client(MockPbnUser(), uczelnia.pk)

    assert "Brak nazwy aplikacji" in str(exc_info.value)


# ============================================================================
# download_institution_publications task tests
# ============================================================================


@pytest.mark.django_db
def test_download_institution_publications_already_running(uczelnia):
    """Test download_institution_publications fails when task already running."""
    user = User.objects.create_user("testuser", password="testpass")
    # Zadania instytucji są per uczelnia — blokuje zadanie tej samej uczelni.
    PbnDownloadTask.objects.create(user=user, status="running", uczelnia=uczelnia)

    class MockPbnUser:
        def pbn_token_dla(self, uczelnia):
            return "valid-token"

        def pbn_token_possibly_valid(self, uczelnia):
            return True

    # Strażnik współbieżności (create_task_with_lock) działa PO walidacji
    # użytkownika, więc mockujemy walidację, by dojść do testowanego guardu.
    with patch("pbn_downloader_app.tasks.validate_pbn_user") as mock_validate:
        mock_validate.return_value = (user, MockPbnUser())

        with pytest.raises(ValueError) as exc_info:
            download_institution_publications(user.pk, uczelnia.pk)

    assert "already running" in str(exc_info.value)


@pytest.mark.django_db
def test_download_institution_publications_success(uczelnia):
    """Test download_institution_publications succeeds with mocked dependencies."""
    user = User.objects.create_user("testuser", password="testpass")

    class MockPbnUser:
        def pbn_token_dla(self, uczelnia):
            return "valid-token"

        def pbn_token_possibly_valid(self, uczelnia):
            return True

    with patch("pbn_downloader_app.tasks.validate_pbn_user") as mock_validate:
        mock_validate.return_value = (user, MockPbnUser())

        # call_command is imported locally, so mock at source
        with patch("django.core.management.call_command") as mock_call:
            with patch("pbn_downloader_app.tasks.tqdm_progress_context"):
                download_institution_publications(user.pk, uczelnia.pk)

    assert mock_call.call_count == 2

    task = PbnDownloadTask.objects.filter(user=user).first()
    assert task is not None
    assert task.status == "completed"


@pytest.mark.django_db
def test_download_institution_publications_handles_error(uczelnia):
    """Test download_institution_publications marks task failed on error."""
    user = User.objects.create_user("testuser", password="testpass")

    class MockPbnUser:
        def pbn_token_dla(self, uczelnia):
            return "valid-token"

        def pbn_token_possibly_valid(self, uczelnia):
            return True

    with patch("pbn_downloader_app.tasks.validate_pbn_user") as mock_validate:
        mock_validate.return_value = (user, MockPbnUser())

        with patch(
            "django.core.management.call_command",
            side_effect=Exception("API Error"),
        ):
            with patch("pbn_downloader_app.tasks.tqdm_progress_context"):
                with pytest.raises(Exception, match="API Error"):
                    download_institution_publications(user.pk, uczelnia.pk)

    task = PbnDownloadTask.objects.filter(user=user).first()
    assert task is not None
    assert task.status == "failed"
    assert "API Error" in task.error_message


# ============================================================================
# download_institution_people task tests
# ============================================================================


@pytest.mark.django_db
def test_download_institution_people_already_running(uczelnia):
    """Test download_institution_people fails when task already running."""
    user = User.objects.create_user("testuser", password="testpass")
    # Zadania instytucji są per uczelnia — blokuje zadanie tej samej uczelni.
    PbnInstitutionPeopleTask.objects.create(
        user=user, status="running", uczelnia=uczelnia
    )

    with pytest.raises(ValueError) as exc_info:
        download_institution_people(user.pk, uczelnia.pk)

    assert "already running" in str(exc_info.value)


@pytest.mark.django_db
def test_download_institution_people_no_pbn_uid(uczelnia):
    """Test download_institution_people fails when uczelnia has no PBN UID."""
    user = User.objects.create_user("testuser", password="testpass")

    uczelnia.pbn_uid_id = None
    uczelnia.save()

    class MockPbnUser:
        def pbn_token_dla(self, uczelnia):
            return "valid-token"

        def pbn_token_possibly_valid(self, uczelnia):
            return True

    with patch("pbn_downloader_app.tasks.validate_pbn_user") as mock_validate:
        mock_validate.return_value = (user, MockPbnUser())

        with pytest.raises(ValueError) as exc_info:
            download_institution_people(user.pk, uczelnia.pk)

    assert "PBN UID" in str(exc_info.value)


@pytest.mark.django_db
def test_download_institution_people_passes_client_from_correct_uczelnia(uczelnia):
    """download_institution_people MUSI zbudować klienta z PRZEKAZANEJ
    uczelni i podać go (obiekt, nie token) do pobierz_ludzi_z_uczelni —
    inaczej integrator wewnętrznie zbuduje klienta przez get_default()
    (ten sam bug multi-hosted, warstwę niżej)."""
    from bpp.models import Uczelnia

    user = User.objects.create_user("testuser", password="testpass")

    pbn_institution = baker.make("pbn_api.Institution")
    uczelnia.pbn_uid = pbn_institution
    uczelnia.pbn_app_name = "APP"
    uczelnia.pbn_app_token = "TOK"
    uczelnia.pbn_api_root = "https://x.example/"
    uczelnia.save()

    class MockPbnUser:
        def pbn_token_dla(self, uczelnia):
            return "valid-token"

        def pbn_token_possibly_valid(self, uczelnia):
            return True

    sentinel_client = MagicMock(name="pbn_client")
    recorded_pk = []

    def fake_pbn_client(self, token):
        recorded_pk.append(self.pk)
        return sentinel_client

    with patch("pbn_downloader_app.tasks.validate_pbn_user") as mock_validate:
        mock_validate.return_value = (user, MockPbnUser())
        with patch("pbn_downloader_app.tasks.tqdm_progress_context"):
            with patch.object(Uczelnia, "pbn_client", fake_pbn_client):
                with patch(
                    "pbn_integrator.utils.pobierz_ludzi_z_uczelni"
                ) as mock_pobierz:
                    download_institution_people(user.pk, uczelnia.pk)

    # klient zbudowany z właściwej uczelni i przekazany jako obiekt
    assert recorded_pk == [uczelnia.pk]
    first_arg = mock_pobierz.call_args.args[0]
    assert first_arg is sentinel_client


@pytest.mark.django_db
def test_download_institution_people_success(uczelnia):
    """Test download_institution_people succeeds with mocked dependencies."""
    user = User.objects.create_user("testuser", password="testpass")

    pbn_institution = baker.make("pbn_api.Institution")
    uczelnia.pbn_uid = pbn_institution
    uczelnia.pbn_app_name = "APP"
    uczelnia.pbn_app_token = "TOK"
    uczelnia.pbn_api_root = "https://x.example/"
    uczelnia.save()

    class MockPbnUser:
        def pbn_token_dla(self, uczelnia):
            return "valid-token"

        def pbn_token_possibly_valid(self, uczelnia):
            return True

    with patch("pbn_downloader_app.tasks.validate_pbn_user") as mock_validate:
        mock_validate.return_value = (user, MockPbnUser())

        with patch("pbn_downloader_app.tasks.tqdm_progress_context"):
            # pobierz_ludzi_z_uczelni is imported locally from pbn_integrator.utils
            with patch("pbn_integrator.utils.pobierz_ludzi_z_uczelni") as mock_pobierz:
                download_institution_people(user.pk, uczelnia.pk)

    mock_pobierz.assert_called_once()

    task = PbnInstitutionPeopleTask.objects.filter(user=user).first()
    assert task is not None
    assert task.status == "completed"


# ============================================================================
# download_journals task tests
# ============================================================================


@pytest.mark.django_db
def test_download_journals_already_running(uczelnia):
    """Test download_journals fails when task already running."""
    user = User.objects.create_user("testuser", password="testpass")
    PbnJournalsDownloadTask.objects.create(user=user, status="running")

    with pytest.raises(ValueError) as exc_info:
        download_journals(user.pk, uczelnia.pk)

    assert "already running" in str(exc_info.value)


@pytest.mark.django_db
def test_download_journals_success(uczelnia):
    """Test download_journals succeeds with mocked dependencies."""
    user = User.objects.create_user("testuser", password="testpass")

    uczelnia.pbn_app_name = "test-app"
    uczelnia.pbn_app_token = "test-app-token"
    uczelnia.pbn_api_root = "https://pbn-api.test/"
    uczelnia.save()

    class MockPbnUser:
        def pbn_token_dla(self, uczelnia):
            return "valid-token"

        def pbn_token_possibly_valid(self, uczelnia):
            return True

    with patch("pbn_downloader_app.tasks.validate_pbn_user") as mock_validate:
        mock_validate.return_value = (user, MockPbnUser())

        with patch("pbn_downloader_app.tasks.get_pbn_client") as mock_get_client:
            mock_client = MagicMock()
            mock_get_client.return_value = (mock_client, uczelnia)

            # Local imports from pbn_integrator.utils
            with patch("pbn_integrator.utils.pobierz_zrodla_mnisw") as mock_pobierz:
                with patch("pbn_integrator.utils.integruj_zrodla") as mock_integruj:
                    with patch(
                        "pbn_komparator_zrodel.utils.aktualizuj_brakujace_dyscypliny_pbn"
                    ):
                        download_journals(user.pk, uczelnia.pk)

    mock_pobierz.assert_called_once()
    mock_integruj.assert_called_once()

    task = PbnJournalsDownloadTask.objects.filter(user=user).first()
    assert task is not None
    assert task.status == "completed"


@pytest.mark.django_db
def test_download_journals_handles_error(uczelnia):
    """Test download_journals marks task failed on error."""
    user = User.objects.create_user("testuser", password="testpass")

    uczelnia.pbn_app_name = "test-app"
    uczelnia.pbn_app_token = "test-app-token"
    uczelnia.pbn_api_root = "https://pbn-api.test/"
    uczelnia.save()

    class MockPbnUser:
        def pbn_token_dla(self, uczelnia):
            return "valid-token"

        def pbn_token_possibly_valid(self, uczelnia):
            return True

    with patch("pbn_downloader_app.tasks.validate_pbn_user") as mock_validate:
        mock_validate.return_value = (user, MockPbnUser())

        with patch("pbn_downloader_app.tasks.get_pbn_client") as mock_get_client:
            mock_client = MagicMock()
            mock_get_client.return_value = (mock_client, uczelnia)

            with patch(
                "pbn_integrator.utils.pobierz_zrodla_mnisw",
                side_effect=Exception("API Error"),
            ):
                with pytest.raises(Exception, match="API Error"):
                    download_journals(user.pk, uczelnia.pk)

    task = PbnJournalsDownloadTask.objects.filter(user=user).first()
    assert task is not None
    assert task.status == "failed"
    assert "API Error" in task.error_message


# ============================================================================
# JournalsProgressCallback tests
# ============================================================================


@pytest.mark.django_db
def test_journals_progress_callback():
    """Test JournalsProgressCallback updates task progress."""
    from pbn_downloader_app.tasks import JournalsProgressCallback

    user = User.objects.create_user("testuser", password="testpass")
    task = PbnJournalsDownloadTask.objects.create(
        user=user, status="running", progress_percentage=0
    )

    callback = JournalsProgressCallback(task)
    callback.update(50, 100, "Pobieranie źródeł")

    task.refresh_from_db()
    assert task.journals_processed == 50
    assert task.total_journals == 100
    assert task.progress_percentage > 0
    assert "Pobieranie" in task.current_step


@pytest.mark.django_db
def test_journals_progress_callback_clear():
    """Test JournalsProgressCallback.clear does nothing."""
    from pbn_downloader_app.tasks import JournalsProgressCallback

    user = User.objects.create_user("testuser", password="testpass")
    task = PbnJournalsDownloadTask.objects.create(user=user, status="running")

    callback = JournalsProgressCallback(task)
    callback.clear()


# ============================================================================
# TqdmProgressPatcher tests
# ============================================================================


@pytest.mark.django_db
def test_tqdm_progress_patcher_apply_and_restore():
    """Test TqdmProgressPatcher can apply patches without errors."""
    from pbn_downloader_app.tasks import TqdmProgressPatcher

    user = User.objects.create_user("testuser", password="testpass")
    task = PbnDownloadTask.objects.create(user=user, status="running")

    patcher = TqdmProgressPatcher(task, "_task_record")

    # Apply should not raise
    patcher.apply()

    # Restore should not raise
    patcher.restore()

    # After restore, tqdm should still be importable and usable
    import tqdm

    assert hasattr(tqdm, "tqdm")
