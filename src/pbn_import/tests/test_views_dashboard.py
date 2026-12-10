"""Unit tests for pbn_import dashboard and start views"""

import json
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth.models import Group
from django.test import Client
from django.urls import reverse
from model_bakery import baker

from bpp.models import Uczelnia
from pbn_import.models import ImportSession
from pbn_import.utils.institution_import import znajdz_lub_utworz_obca_jednostke

# ============================================================================
# DASHBOARD VIEW TESTS
# ============================================================================


@pytest.mark.django_db
class TestImportDashboardView:
    """Test ImportDashboardView"""

    def test_dashboard_requires_login(self):
        """Test dashboard requires authentication"""
        client = Client()
        response = client.get(reverse("pbn_import:dashboard"))

        assert response.status_code == 302  # Redirect to login

    def test_dashboard_requires_permission(self, django_user_model):
        """Test dashboard requires pbn_import permission"""
        client = Client()
        user = baker.make(django_user_model)
        client.force_login(user)

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.status_code == 403  # Forbidden

    def test_dashboard_accessible_with_superuser(self, django_user_model):
        """Test dashboard is accessible to superuser"""
        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        client.force_login(user)
        baker.make(Uczelnia, pbn_integracja=True)

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.status_code == 200

    def test_dashboard_accessible_with_permission(self, django_user_model):
        """Test dashboard accessible with add_importsession permission"""
        from django.contrib.auth.models import Permission
        from django.contrib.contenttypes.models import ContentType

        client = Client()
        user = baker.make(django_user_model)

        # Get or create the permission with correct content type
        content_type = ContentType.objects.get_for_model(ImportSession)
        perm, _ = Permission.objects.get_or_create(
            codename="add_importsession",
            content_type=content_type,
            defaults={"name": "Can add import session"},
        )
        user.user_permissions.add(perm)

        client.force_login(user)
        baker.make(Uczelnia, pbn_integracja=True)

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.status_code == 200

    def test_dashboard_accessible_with_group(self, django_user_model):
        """Test dashboard accessible with 'wprowadzanie danych' group"""
        client = Client()
        user = baker.make(django_user_model)
        group, _ = Group.objects.get_or_create(name="wprowadzanie danych")
        user.groups.add(group)
        client.force_login(user)
        baker.make(Uczelnia, pbn_integracja=True)

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.status_code == 200

    def test_dashboard_context_recent_sessions(self, django_user_model):
        """Test dashboard context includes recent sessions"""
        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        client.force_login(user)
        baker.make(Uczelnia, pbn_integracja=True)

        baker.make(ImportSession, user=user)
        baker.make(ImportSession, user=user)

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.status_code == 200
        assert "recent_sessions" in response.context
        assert len(response.context["recent_sessions"]) == 2

    def test_dashboard_context_active_session(self, django_user_model):
        """Test dashboard context includes active session if running"""
        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        client.force_login(user)
        baker.make(Uczelnia, pbn_integracja=True)

        running_session = baker.make(
            ImportSession,
            user=user,
            status="running",
        )
        baker.make(
            ImportSession,
            user=user,
            status="completed",
        )

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.context["active_session"] == running_session

    def test_dashboard_shows_only_user_sessions(self, django_user_model):
        """Test dashboard only shows sessions for logged-in user"""
        client = Client()
        user1 = baker.make(django_user_model, is_superuser=True)
        user2 = baker.make(django_user_model)
        client.force_login(user1)
        baker.make(Uczelnia, pbn_integracja=True)

        session1 = baker.make(ImportSession, user=user1)
        session2 = baker.make(ImportSession, user=user2)

        response = client.get(reverse("pbn_import:dashboard"))

        assert session1 in response.context["recent_sessions"]
        assert session2 not in response.context["recent_sessions"]

    def test_dashboard_default_unit_prefers_domyslna_name(self, django_user_model):
        """Default unit must be the one whose nazwa contains 'Domyśln…'."""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        client.force_login(user)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True)

        # A real unit that sorts first under the default ordering (by nazwa),
        # to prove the name match wins over mere queryset ordering.
        baker.make(
            Jednostka,
            nazwa="AAA Prawdziwa Jednostka",
            skupia_pracownikow=True,
            uczelnia=uczelnia,
        )
        domyslna = baker.make(
            Jednostka,
            nazwa="Jednostka Domyślna",
            skupia_pracownikow=True,
            uczelnia=uczelnia,
        )

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.context["jednostka_domyslna"] == domyslna

    def test_dashboard_default_unit_empty_without_domyslna(self, django_user_model):
        """No 'Domyśln…' unit → no pre-selected unit (user must choose)."""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        client.force_login(user)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True)

        baker.make(
            Jednostka,
            nazwa="Katedra Czegokolwiek",
            skupia_pracownikow=True,
            uczelnia=uczelnia,
        )
        baker.make(
            Jednostka,
            nazwa="Instytut Czegoś Innego",
            skupia_pracownikow=True,
            uczelnia=uczelnia,
        )

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.context["jednostka_domyslna"] is None

    def test_dashboard_default_faculty_prefers_domyslny_name(self, django_user_model):
        """Default faculty must be the one whose nazwa contains 'Domyśln…'."""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        client.force_login(user)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True)

        baker.make(Jednostka, nazwa="AAA Wydział Prawdziwy", uczelnia=uczelnia)
        domyslny = baker.make(Jednostka, nazwa="Wydział Domyślny", uczelnia=uczelnia)

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.context["wydzial_domyslny"] == domyslny

    def test_dashboard_default_faculty_empty_without_domyslny(self, django_user_model):
        """No 'Domyśln…' faculty → no pre-selected faculty (user must choose)."""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        client.force_login(user)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True)

        baker.make(Jednostka, nazwa="Wydział Lekarski", uczelnia=uczelnia)
        baker.make(Jednostka, nazwa="Wydział Farmaceutyczny", uczelnia=uczelnia)

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.context["wydzial_domyslny"] is None

    def test_dashboard_lists_only_request_uczelnia_units(self, django_user_model):
        """Multi-hosted: formularz pokazuje jednostki/wydziały TYLKO tej uczelni."""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        client.force_login(user)
        request_uczelnia = baker.make(Uczelnia, pbn_integracja=True)
        foreign_uczelnia = baker.make(Uczelnia, pbn_integracja=True)

        mine = baker.make(Jednostka, skupia_pracownikow=True, uczelnia=request_uczelnia)
        foreign = baker.make(
            Jednostka, skupia_pracownikow=True, uczelnia=foreign_uczelnia
        )
        my_wydzial = baker.make(Jednostka, uczelnia=request_uczelnia)
        foreign_wydzial = baker.make(Jednostka, uczelnia=foreign_uczelnia)

        with patch.object(
            Uczelnia.objects, "get_for_request", return_value=request_uczelnia
        ):
            response = client.get(reverse("pbn_import:dashboard"))

        jednostki = list(response.context["jednostki"])
        wydzialy = list(response.context["wydzialy"])
        assert mine in jednostki
        assert foreign not in jednostki
        assert my_wydzial in wydzialy
        assert foreign_wydzial not in wydzialy

    def test_dashboard_warns_when_obca_jednostka_missing(self, django_user_model):
        """Wejście na dashboard sygnalizuje brak obcej jednostki (gate-check)."""
        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        baker.make(Uczelnia, pbn_integracja=True)
        client.force_login(user)

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.context["obca_jednostka_problem"] is not None
        assert "Brak obcej jednostki" in response.content.decode("utf-8")

    def test_dashboard_no_warning_when_obca_jednostka_present(self, django_user_model):
        """Gdy obca jednostka jest skonfigurowana — brak ostrzeżenia."""
        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True)
        znajdz_lub_utworz_obca_jednostke(uczelnia)
        client.force_login(user)

        response = client.get(reverse("pbn_import:dashboard"))

        assert response.context["obca_jednostka_problem"] is None

    def test_dashboard_single_real_unit_renders_select_not_hidden(
        self, django_user_model
    ):
        """A lone real unit must be choosable (select), never auto-forced."""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        client.force_login(user)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True, uzywaj_wydzialow=False)
        baker.make(
            Jednostka,
            nazwa="Jedyna Realna Jednostka",
            skupia_pracownikow=True,
            uczelnia=uczelnia,
        )

        response = client.get(reverse("pbn_import:dashboard"))
        content = response.content.decode("utf-8")

        assert response.context["jednostka_domyslna"] is None
        # The empty placeholder option proves a real select (conscious choice),
        # not a hidden auto-submitted value.
        assert "-- Wybierz jednostkę --" in content


# ============================================================================
# START IMPORT VIEW TESTS
# ============================================================================


@pytest.mark.django_db
class TestStartImportView:
    """Test StartImportView"""

    def test_start_import_requires_permission(self, django_user_model):
        """Test start import requires permission"""
        client = Client()
        user = baker.make(django_user_model)
        client.force_login(user)

        response = client.post(reverse("pbn_import:start"))

        assert response.status_code == 403

    def test_start_import_creates_session(self, django_user_model):
        """Test start import creates ImportSession"""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        # uzywaj_wydzialow=False → only the default unit is required.
        uczelnia = baker.make(Uczelnia, pbn_integracja=True, uzywaj_wydzialow=False)
        jednostka = baker.make(Jednostka, skupia_pracownikow=True, uczelnia=uczelnia)
        znajdz_lub_utworz_obca_jednostke(uczelnia)
        client.force_login(user)

        with (
            patch("pbn_import.tasks.run_pbn_import") as mock_task,
        ):
            mock_task.delay.return_value = MagicMock(id="task-123")

            client.post(
                reverse("pbn_import:start"),
                {
                    "initial": "on",
                    "zrodla": "on",
                    "wydawcy": "on",
                    "jednostka_domyslna_id": jednostka.pk,
                },
            )

        session = ImportSession.objects.get(user=user)
        assert session.status == "pending"
        assert session.user == user

    def test_start_import_stores_config(self, django_user_model):
        """Test start import stores configuration from POST data"""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True)
        wydzial = baker.make(Jednostka, nazwa="IT Department", uczelnia=uczelnia)
        jednostka = baker.make(Jednostka, skupia_pracownikow=True, uczelnia=uczelnia)
        znajdz_lub_utworz_obca_jednostke(uczelnia)
        client.force_login(user)

        with (
            patch("pbn_import.tasks.run_pbn_import") as mock_task,
        ):
            mock_task.delay.return_value = MagicMock(id="task-123")

            client.post(
                reverse("pbn_import:start"),
                {
                    "initial": "on",
                    "zrodla": "on",
                    "delete_existing": "on",
                    "wydzial_domyslny_id": wydzial.pk,
                    "jednostka_domyslna_id": jednostka.pk,
                },
            )

        session = ImportSession.objects.get(user=user)
        assert session.config["delete_existing"] is True
        assert session.config["wydzial_domyslny"] == "IT Department"
        assert session.config["wydzial_domyslny_id"] == wydzial.pk

    def test_start_import_passes_uczelnia_id_from_request(
        self, uczelnia, django_user_model
    ):
        """Entrypoint MUSI przekazać id uczelni z requestu do zadania w tle."""
        from bpp.models import Jednostka

        uczelnia.pbn_integracja = True
        # Test dotyczy przepływu uczelnia_id z requestu, nie wydziałów — wyłączamy
        # wymóg wydziału, by walidacja domyślnej jednostki/wydziału nie blokowała
        # startu importu (jednostkę domyślną podajemy niżej).
        uczelnia.uzywaj_wydzialow = False
        uczelnia.save()
        jednostka = baker.make(Jednostka, skupia_pracownikow=True, uczelnia=uczelnia)
        znajdz_lub_utworz_obca_jednostke(uczelnia)

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        client.force_login(user)

        with (
            patch("pbn_import.tasks.run_pbn_import") as mock_task,
        ):
            mock_task.delay.return_value = MagicMock(id="task-123")

            client.post(
                reverse("pbn_import:start"),
                {"initial": "on", "jednostka_domyslna_id": jednostka.pk},
            )

        mock_task.delay.assert_called_once()
        call = mock_task.delay.call_args
        passed = call.kwargs.get("uczelnia_id")
        if passed is None and len(call.args) > 1:
            passed = call.args[1]
        assert passed == uczelnia.pk

    def test_start_import_redirects_to_dashboard(self, django_user_model):
        """Test start import redirects to dashboard after creation"""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True, uzywaj_wydzialow=False)
        jednostka = baker.make(Jednostka, skupia_pracownikow=True, uczelnia=uczelnia)
        client.force_login(user)

        with (
            patch("pbn_import.tasks.run_pbn_import") as mock_task,
        ):
            mock_task.delay.return_value = MagicMock(id="task-123")

            response = client.post(
                reverse("pbn_import:start"),
                {"jednostka_domyslna_id": jednostka.pk},
                follow=False,
            )

        assert response.status_code in [302, 303, 307]  # Redirect codes

    def test_start_import_blocked_without_unit(self, django_user_model):
        """Empty default-unit field must block the import (conscious choice)."""
        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        baker.make(Uczelnia, pbn_integracja=True, uzywaj_wydzialow=False)
        client.force_login(user)

        with (
            patch("pbn_import.tasks.run_pbn_import") as mock_task,
        ):
            mock_task.delay.return_value = MagicMock(id="task-123")

            response = client.post(
                reverse("pbn_import:start"),
                {"initial": "on"},
            )

        assert not ImportSession.objects.filter(user=user).exists()
        assert response.status_code in [302, 303, 307]

    def test_start_import_blocked_without_faculty_when_used(self, django_user_model):
        """When wydziały are used, an empty faculty field blocks the import."""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True, uzywaj_wydzialow=True)
        jednostka = baker.make(Jednostka, skupia_pracownikow=True, uczelnia=uczelnia)
        client.force_login(user)

        with (
            patch("pbn_import.tasks.run_pbn_import") as mock_task,
        ):
            mock_task.delay.return_value = MagicMock(id="task-123")

            client.post(
                reverse("pbn_import:start"),
                {"jednostka_domyslna_id": jednostka.pk},
            )

        assert not ImportSession.objects.filter(user=user).exists()

    def test_start_import_allowed_without_faculty_when_not_used(
        self, django_user_model
    ):
        """When wydziały are not used, faculty is not required."""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True, uzywaj_wydzialow=False)
        jednostka = baker.make(Jednostka, skupia_pracownikow=True, uczelnia=uczelnia)
        znajdz_lub_utworz_obca_jednostke(uczelnia)
        client.force_login(user)

        with (
            patch("pbn_import.tasks.run_pbn_import") as mock_task,
        ):
            mock_task.delay.return_value = MagicMock(id="task-123")

            client.post(
                reverse("pbn_import:start"),
                {"jednostka_domyslna_id": jednostka.pk},
            )

        assert ImportSession.objects.filter(user=user).exists()

    def test_start_import_persists_canonical_default_jednostka_id(
        self, django_user_model
    ):
        """Formularz zapisuje też kanoniczny ``default_jednostka_id``/``wydzial_id``.

        Regresja: kroki importu (publication/statement) czytają
        ``default_jednostka_id``, więc wybór z formularza musi trafić pod ten
        klucz — inaczej import od źródeł (bez kroku institution_setup) nie zna
        domyślnej jednostki i rzuca ValueError.
        """
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True, uzywaj_wydzialow=True)
        wydzial = baker.make(Jednostka, uczelnia=uczelnia)
        jednostka = baker.make(Jednostka, skupia_pracownikow=True, uczelnia=uczelnia)
        znajdz_lub_utworz_obca_jednostke(uczelnia)
        client.force_login(user)

        with (
            patch("pbn_import.tasks.run_pbn_import") as mock_task,
        ):
            mock_task.delay.return_value = MagicMock(id="task-123")

            client.post(
                reverse("pbn_import:start"),
                {
                    "wydzial_domyslny_id": wydzial.pk,
                    "jednostka_domyslna_id": jednostka.pk,
                },
            )

        session = ImportSession.objects.get(user=user)
        assert session.config["default_jednostka_id"] == jednostka.pk
        assert session.config["wydzial_id"] == wydzial.pk

    def test_start_import_blocked_without_obca_jednostka(self, django_user_model):
        """Gate-check: brak obcej jednostki uczelni → blokada startu importu."""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        uczelnia = baker.make(Uczelnia, pbn_integracja=True, uzywaj_wydzialow=False)
        jednostka = baker.make(Jednostka, skupia_pracownikow=True, uczelnia=uczelnia)
        # celowo NIE provisionujemy obcej jednostki
        client.force_login(user)

        with patch("pbn_import.tasks.run_pbn_import") as mock_task:
            mock_task.delay.return_value = MagicMock(id="task-123")

            client.post(
                reverse("pbn_import:start"),
                {"jednostka_domyslna_id": jednostka.pk},
            )

        assert not ImportSession.objects.filter(user=user).exists()
        mock_task.delay.assert_not_called()

    def test_start_import_rejects_foreign_uczelnia_jednostka(self, django_user_model):
        """Gate-check: jednostka z innej uczelni niż request → blokada startu."""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        request_uczelnia = baker.make(
            Uczelnia, pbn_integracja=True, uzywaj_wydzialow=False
        )
        foreign_uczelnia = baker.make(Uczelnia, pbn_integracja=True)
        foreign_jednostka = baker.make(
            Jednostka, skupia_pracownikow=True, uczelnia=foreign_uczelnia
        )
        client.force_login(user)

        with (
            patch("pbn_import.tasks.run_pbn_import") as mock_task,
            patch.object(
                Uczelnia.objects, "get_for_request", return_value=request_uczelnia
            ),
        ):
            mock_task.delay.return_value = MagicMock(id="task-123")

            client.post(
                reverse("pbn_import:start"),
                {"jednostka_domyslna_id": foreign_jednostka.pk},
            )

        assert not ImportSession.objects.filter(user=user).exists()
        mock_task.delay.assert_not_called()

    def test_start_import_rejects_foreign_uczelnia_wydzial(self, django_user_model):
        """Gate-check: wydział z innej uczelni niż request → blokada startu."""
        from bpp.models import Jednostka

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        request_uczelnia = baker.make(
            Uczelnia, pbn_integracja=True, uzywaj_wydzialow=True
        )
        foreign_uczelnia = baker.make(Uczelnia, pbn_integracja=True)
        jednostka = baker.make(
            Jednostka, skupia_pracownikow=True, uczelnia=request_uczelnia
        )
        foreign_wydzial = baker.make(Jednostka, uczelnia=foreign_uczelnia)
        client.force_login(user)

        with (
            patch("pbn_import.tasks.run_pbn_import") as mock_task,
            patch.object(
                Uczelnia.objects, "get_for_request", return_value=request_uczelnia
            ),
        ):
            mock_task.delay.return_value = MagicMock(id="task-123")

            client.post(
                reverse("pbn_import:start"),
                {
                    "jednostka_domyslna_id": jednostka.pk,
                    "wydzial_domyslny_id": foreign_wydzial.pk,
                },
            )

        assert not ImportSession.objects.filter(user=user).exists()
        mock_task.delay.assert_not_called()


# ============================================================================
# CANCEL IMPORT VIEW TESTS
# ============================================================================


@pytest.mark.django_db
class TestCancelImportView:
    """Test CancelImportView"""

    def test_cancel_import_requires_permission(self, django_user_model):
        """Test cancel import requires permission"""
        client = Client()
        user = baker.make(django_user_model)
        session = baker.make(ImportSession, user=user)
        client.force_login(user)

        response = client.post(reverse("pbn_import:cancel", args=[session.id]))

        assert response.status_code == 403

    def test_cancel_running_import(self, django_user_model):
        """Test cancelling a running import session"""
        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        session = baker.make(
            ImportSession,
            user=user,
            status="running",
            task_id="task-123",
        )
        client.force_login(user)

        with patch("celery.current_app"):
            client.post(reverse("pbn_import:cancel", args=[session.id]))

        session.refresh_from_db()
        assert session.status == "cancelled"
        assert session.completed_at is not None

    def test_cancel_pending_import(self, django_user_model):
        """Test cancelling a pending import session"""
        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        session = baker.make(
            ImportSession,
            user=user,
            status="pending",
        )
        client.force_login(user)

        client.post(reverse("pbn_import:cancel", args=[session.id]))

        session.refresh_from_db()
        assert session.status == "cancelled"

    def test_cannot_cancel_completed_import(self, django_user_model):
        """Test cannot cancel already completed import"""
        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        session = baker.make(
            ImportSession,
            user=user,
            status="completed",
        )
        client.force_login(user)

        client.post(reverse("pbn_import:cancel", args=[session.id]))

        session.refresh_from_db()
        assert session.status == "completed"  # Unchanged

    def test_cancel_creates_log_entry(self, django_user_model):
        """Test cancellation creates log entry"""
        from pbn_import.models import ImportLog

        client = Client()
        user = baker.make(django_user_model, is_superuser=True)
        session = baker.make(
            ImportSession,
            user=user,
            status="running",
        )
        client.force_login(user)

        with patch("celery.current_app"):
            client.post(reverse("pbn_import:cancel", args=[session.id]))

        log = ImportLog.objects.filter(session=session).last()
        assert log is not None
        assert "anulowany" in log.message.lower()

    def test_cancel_only_own_sessions(self, django_user_model):
        """Test user can only cancel their own sessions"""
        from django.contrib.auth.models import Permission
        from django.contrib.contenttypes.models import ContentType

        client = Client()
        user1 = baker.make(django_user_model, is_superuser=False)
        user2 = baker.make(django_user_model, is_superuser=False)
        session = baker.make(ImportSession, user=user2, status="running")

        content_type = ContentType.objects.get_for_model(ImportSession)
        perm, _ = Permission.objects.get_or_create(
            codename="add_importsession",
            content_type=content_type,
            defaults={"name": "Can add import session"},
        )
        user1.user_permissions.add(perm)
        client.force_login(user1)

        response = client.post(reverse("pbn_import:cancel", args=[session.id]))

        assert response.status_code == 404


# ============================================================================
# PRESETS VIEW TESTS
# ============================================================================


@pytest.mark.django_db
def test_presets_sources_only_enables_both_source_phases(client, admin_user):
    client.force_login(admin_user)
    resp = client.get(reverse("pbn_import:presets"))
    assert resp.status_code == 200
    presets = json.loads(resp.content)["presets"]
    sources_only = next(p for p in presets if p["id"] == "sources_only")
    cfg = sources_only["config"]
    assert cfg.get("disable_zrodla_download", False) is False
    assert cfg.get("disable_zrodla_process", False) is False
    assert cfg["disable_wydawcy_download"] is True
    assert cfg["disable_wydawcy_process"] is True


@pytest.mark.django_db
def test_start_import_delete_existing_odrzucone_dla_nie_superuzytkownika(
    django_user_model,
):
    """Opcja „usuń istniejące” tylko dla superużytkownika — inaczej 403
    i żadna sesja importu nie powstaje."""
    from bpp.models import Jednostka

    client = Client()
    user = baker.make(django_user_model, is_superuser=False)
    group, _ = Group.objects.get_or_create(name="wprowadzanie danych")
    user.groups.add(group)
    uczelnia = baker.make(Uczelnia, pbn_integracja=True, uzywaj_wydzialow=False)
    jednostka = baker.make(Jednostka, skupia_pracownikow=True, uczelnia=uczelnia)
    znajdz_lub_utworz_obca_jednostke(uczelnia)
    client.force_login(user)

    with patch("pbn_import.tasks.run_pbn_import") as mock_task:
        mock_task.delay.return_value = MagicMock(id="task-123")
        response = client.post(
            reverse("pbn_import:start"),
            {"delete_existing": "on", "jednostka_domyslna_id": jednostka.pk},
        )

    assert response.status_code == 403
    assert not ImportSession.objects.filter(user=user).exists()
    mock_task.delay.assert_not_called()


@pytest.mark.django_db
def test_start_import_bez_delete_existing_dziala_dla_grupy(django_user_model):
    """Użytkownik z grupy „wprowadzanie danych” nadal uruchamia zwykły import."""
    from bpp.models import Jednostka

    client = Client()
    user = baker.make(django_user_model, is_superuser=False)
    group, _ = Group.objects.get_or_create(name="wprowadzanie danych")
    user.groups.add(group)
    uczelnia = baker.make(Uczelnia, pbn_integracja=True, uzywaj_wydzialow=False)
    jednostka = baker.make(Jednostka, skupia_pracownikow=True, uczelnia=uczelnia)
    znajdz_lub_utworz_obca_jednostke(uczelnia)
    client.force_login(user)

    with patch("pbn_import.tasks.run_pbn_import") as mock_task:
        mock_task.delay.return_value = MagicMock(id="task-123")
        client.post(
            reverse("pbn_import:start"),
            {"delete_existing": "", "jednostka_domyslna_id": jednostka.pk},
        )

    session = ImportSession.objects.get(user=user)
    assert session.config["delete_existing"] is False
