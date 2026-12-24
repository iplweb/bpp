import logging

from django.http import JsonResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.generic.base import TemplateView

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Uczelnia
from pbn_downloader_app.models import (
    PbnDownloadTask,
    PbnInstitutionPeopleTask,
    PbnJournalsDownloadTask,
)
from pbn_downloader_app.tasks import (
    download_institution_people,
    download_institution_publications,
    download_journals,
)

logger = logging.getLogger(__name__)


# Custom group required decorator


def group_required(group_name):
    def decorator(view_func):
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                from django.contrib.auth.views import redirect_to_login

                return redirect_to_login(request.get_full_path())

            if (
                request.user.is_superuser
                or request.user.groups.filter(name=group_name).exists()
            ):
                return view_func(request, *args, **kwargs)
            else:
                from django.core.exceptions import PermissionDenied

                raise PermissionDenied("Nie masz uprawnień do dostępu do tej strony")

        return _wrapped_view

    return decorator


@method_decorator(group_required(GR_WPROWADZANIE_DANYCH), name="dispatch")
class PbnDownloaderMainView(TemplateView):
    """Main dashboard for PBN downloader status."""

    template_name = "pbn_downloader_app/main.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Zadania instytucji (publikacje, osoby) — tylko uczelni z domeny;
        # czasopisma są wspólne dla całej instalacji.
        uczelnia = Uczelnia.objects.get_for_request(self.request)

        # Add latest task information
        latest_task = PbnDownloadTask.get_latest_task(uczelnia)
        latest_people_task = PbnInstitutionPeopleTask.get_latest_task(uczelnia)
        latest_journals_task = PbnJournalsDownloadTask.get_latest_task(uczelnia)
        context["latest_task"] = latest_task
        context["latest_people_task"] = latest_people_task
        context["latest_journals_task"] = latest_journals_task

        return context


def _blad(komunikat):
    return JsonResponse({"success": False, "error": komunikat})


def _sukces(komunikat):
    return JsonResponse({"success": True, "message": komunikat})


@method_decorator(group_required(GR_WPROWADZANIE_DANYCH), name="dispatch")
class ZlecZadanieView(View):
    """Wspólny przebieg uruchomienia i ponowienia zadania pobierania z PBN.

    ``model`` sam wie, czy jego zadania są per uczelnia, czy wspólne dla
    instalacji (``PbnTaskMixin.PER_UCZELNIA``) — tu uczelnię przekazujemy
    zawsze.
    """

    model = None
    juz_uruchomione = None
    komunikat_sukcesu = None
    komunikat_bledu = None
    log_bledu = None

    def zlec(self, user_id, uczelnia_id):
        """Dodaj właściwe zadanie Celery do kolejki."""
        raise NotImplementedError

    def post(self, request):
        user = request.user
        pbn_user = user.get_pbn_user()
        uczelnia = Uczelnia.objects.get_for_request(request)

        if not pbn_user.pbn_token_dla(uczelnia):
            return _blad(
                "Nie jesteś zalogowany w PBN. Proszę najpierw zalogować się do PBN."
            )

        if not pbn_user.pbn_token_possibly_valid(uczelnia):
            return _blad("Twój token PBN wygasł. Proszę zalogować się ponownie do PBN.")

        # Najpierw sprzątamy osierocone zadania, żeby nie blokowały startu.
        self.model.cleanup_stale_running_tasks(uczelnia=uczelnia)

        if self.model.running_tasks(uczelnia).first():
            return _blad(self.juz_uruchomione)

        try:
            # Multi-hosted: entrypoint zna konkretną uczelnię z hosta
            # i przekazuje jej id do zadania. Zadanie NIE robi get_default() —
            # patrz UczelniaManager.get_for_pbn_background.
            self.zlec(user.pk, uczelnia.pk if uczelnia else None)
        except RuntimeError:
            logger.exception(self.log_bledu)
            return _blad(self.komunikat_bledu)
        return _sukces(self.komunikat_sukcesu)


@method_decorator(group_required(GR_WPROWADZANIE_DANYCH), name="dispatch")
class AnulujZadanieView(View):
    """Wspólny przebieg anulowania trwającego zadania pobierania z PBN."""

    model = None
    brak_zadania = None
    komunikat_sukcesu = None

    def post(self, request):
        uczelnia = Uczelnia.objects.get_for_request(request)

        running_task = self.model.running_tasks(uczelnia).first()
        if not running_task:
            return _blad(self.brak_zadania)

        running_task.status = "failed"
        running_task.error_message = "Zadanie anulowane przez użytkownika"
        running_task.completed_at = timezone.now()
        running_task.save()

        return _sukces(self.komunikat_sukcesu)


class ZlecPublikacjeView(ZlecZadanieView):
    model = PbnDownloadTask
    juz_uruchomione = (
        "Zadanie pobierania jest już uruchomione. Proszę poczekać na jego zakończenie."
    )

    def zlec(self, user_id, uczelnia_id):
        download_institution_publications.delay(user_id, uczelnia_id=uczelnia_id)


class ZlecOsobyView(ZlecZadanieView):
    model = PbnInstitutionPeopleTask
    juz_uruchomione = (
        "Zadanie pobierania osób jest już uruchomione. "
        "Proszę poczekać na jego zakończenie."
    )

    def zlec(self, user_id, uczelnia_id):
        download_institution_people.delay(user_id, uczelnia_id=uczelnia_id)


class ZlecCzasopismaView(ZlecZadanieView):
    model = PbnJournalsDownloadTask
    juz_uruchomione = (
        "Zadanie pobierania źródeł jest już uruchomione. "
        "Proszę poczekać na jego zakończenie."
    )

    def zlec(self, user_id, uczelnia_id):
        download_journals.delay(user_id, uczelnia_id=uczelnia_id)


class StartPbnDownloadView(ZlecPublikacjeView):
    """API view to start PBN download task."""

    komunikat_sukcesu = "Zadanie pobierania rozpoczęte."
    komunikat_bledu = "Nie udało się uruchomić zadania. Prosimy spróbować później."
    log_bledu = "Nie udało się dodać zadania do kolejki Celery"


@method_decorator(group_required(GR_WPROWADZANIE_DANYCH), name="dispatch")
class TaskStatusView(View):
    """API view to check task status."""

    def get(self, request):
        uczelnia = Uczelnia.objects.get_for_request(request)
        # Get latest task
        latest_task = PbnDownloadTask.get_latest_task(uczelnia)

        # Check if any task is currently running using database
        is_running = PbnDownloadTask.running_tasks(uczelnia).exists()

        response_data = {"is_running": is_running, "latest_task": None}

        if latest_task:
            response_data["latest_task"] = {
                "id": latest_task.id,
                "status": latest_task.status,
                "started_at": latest_task.started_at.isoformat(),
                "completed_at": (
                    latest_task.completed_at.isoformat()
                    if latest_task.completed_at
                    else None
                ),
                "error_message": latest_task.error_message,
                "user": latest_task.user.username if latest_task.user else "system",
                "current_step": latest_task.current_step,
                "progress_percentage": latest_task.progress_percentage,
                "publications_processed": latest_task.publications_processed,
                "statements_processed": latest_task.statements_processed,
                "total_publications": latest_task.total_publications,
                "total_statements": latest_task.total_statements,
                "last_updated": latest_task.last_updated.isoformat(),
                "is_outdated": latest_task.is_outdated(),
                "is_stalled": latest_task.is_stalled(),
            }

        return JsonResponse(response_data)


class RetryTaskView(ZlecPublikacjeView):
    """API view to retry a failed task."""

    komunikat_sukcesu = "Zadanie pobierania uruchomione ponownie."
    komunikat_bledu = (
        "Nie udało się ponownie uruchomić zadania. Prosimy spróbować później."
    )
    log_bledu = "Nie udało się dodać zadania do kolejki Celery (retry)"


class StartPbnPeopleDownloadView(ZlecOsobyView):
    """API view to start PBN people download task."""

    komunikat_sukcesu = "Zadanie pobierania osób rozpoczęte."
    komunikat_bledu = (
        "Nie udało się uruchomić zadania pobierania osób. Prosimy spróbować później."
    )
    log_bledu = "Nie udało się dodać zadania pobierania osób do kolejki Celery"


@method_decorator(group_required(GR_WPROWADZANIE_DANYCH), name="dispatch")
class PeopleTaskStatusView(View):
    """API view to check people task status."""

    def get(self, request):
        uczelnia = Uczelnia.objects.get_for_request(request)
        # Get latest task
        latest_task = PbnInstitutionPeopleTask.get_latest_task(uczelnia)

        # Check if any task is currently running using database
        is_running = PbnInstitutionPeopleTask.running_tasks(uczelnia).exists()

        response_data = {"is_running": is_running, "latest_task": None}

        if latest_task:
            response_data["latest_task"] = {
                "id": latest_task.id,
                "status": latest_task.status,
                "started_at": latest_task.started_at.isoformat(),
                "completed_at": (
                    latest_task.completed_at.isoformat()
                    if latest_task.completed_at
                    else None
                ),
                "error_message": latest_task.error_message,
                "user": latest_task.user.username if latest_task.user else "system",
                "current_step": latest_task.current_step,
                "progress_percentage": latest_task.progress_percentage,
                "people_processed": latest_task.people_processed,
                "total_people": latest_task.total_people,
                "last_updated": latest_task.last_updated.isoformat(),
                "is_outdated": latest_task.is_outdated(),
                "is_stalled": latest_task.is_stalled(),
            }

        return JsonResponse(response_data)


class RetryPeopleTaskView(ZlecOsobyView):
    """API view to retry a failed people task."""

    komunikat_sukcesu = "Zadanie pobierania osób uruchomione ponownie."
    komunikat_bledu = (
        "Nie udało się ponownie uruchomić zadania pobierania osób. "
        "Prosimy spróbować później."
    )
    log_bledu = "Nie udało się dodać zadania pobierania osób do kolejki Celery (retry)"


class StartJournalsDownloadView(ZlecCzasopismaView):
    """API view to start PBN journals download task."""

    komunikat_sukcesu = "Zadanie pobierania źródeł rozpoczęte."
    komunikat_bledu = (
        "Nie udało się uruchomić zadania pobierania źródeł. Prosimy spróbować później."
    )
    log_bledu = "Nie udało się dodać zadania pobierania źródeł do kolejki Celery"


@method_decorator(group_required(GR_WPROWADZANIE_DANYCH), name="dispatch")
class JournalsTaskStatusView(View):
    """API view to check journals task status."""

    def get(self, request):
        uczelnia = Uczelnia.objects.get_for_request(request)
        # Get latest task
        latest_task = PbnJournalsDownloadTask.get_latest_task(uczelnia)

        # Check if any task is currently running using database
        is_running = PbnJournalsDownloadTask.running_tasks(uczelnia).exists()

        response_data = {"is_running": is_running, "latest_task": None}

        if latest_task:
            response_data["latest_task"] = {
                "id": latest_task.id,
                "status": latest_task.status,
                "started_at": latest_task.started_at.isoformat(),
                "completed_at": (
                    latest_task.completed_at.isoformat()
                    if latest_task.completed_at
                    else None
                ),
                "error_message": latest_task.error_message,
                "user": latest_task.user.username if latest_task.user else "system",
                "current_step": latest_task.current_step,
                "progress_percentage": latest_task.progress_percentage,
                "journals_processed": latest_task.journals_processed,
                "total_journals": latest_task.total_journals,
                "zrodla_integrated": latest_task.zrodla_integrated,
                "last_updated": latest_task.last_updated.isoformat(),
                "is_outdated": latest_task.is_outdated(),
                "is_stalled": latest_task.is_stalled(),
            }

        return JsonResponse(response_data)


class RetryJournalsTaskView(ZlecCzasopismaView):
    """API view to retry a failed journals task."""

    komunikat_sukcesu = "Zadanie pobierania źródeł uruchomione ponownie."
    komunikat_bledu = (
        "Nie udało się ponownie uruchomić zadania pobierania źródeł. "
        "Prosimy spróbować później."
    )
    log_bledu = (
        "Nie udało się dodać zadania pobierania źródeł do kolejki Celery (retry)"
    )


class CancelTaskView(AnulujZadanieView):
    """API view to cancel a running publications download task."""

    model = PbnDownloadTask
    brak_zadania = "Brak uruchomionego zadania do anulowania."
    komunikat_sukcesu = "Zadanie zostało anulowane."


class CancelPeopleTaskView(AnulujZadanieView):
    """API view to cancel a running people download task."""

    model = PbnInstitutionPeopleTask
    brak_zadania = "Brak uruchomionego zadania pobierania osób do anulowania."
    komunikat_sukcesu = "Zadanie pobierania osób zostało anulowane."


class CancelJournalsTaskView(AnulujZadanieView):
    """API view to cancel a running journals download task."""

    model = PbnJournalsDownloadTask
    brak_zadania = "Brak uruchomionego zadania pobierania źródeł do anulowania."
    komunikat_sukcesu = "Zadanie pobierania źródeł zostało anulowane."
