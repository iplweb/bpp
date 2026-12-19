"""Widok statusu Celery task-a dla wizard-a importera.

Source of truth dla "done/failed" to session.status. AsyncResult używamy
TYLKO dla task.info (progress meta). Powód: race condition gdy task w
Redis już SUCCESS, ale session.save() jeszcze nie zafiałduje w DB.
"""

from celery.result import AsyncResult
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.views import View

from ..models import ImportSession
from ..permissions import ImporterPermissionMixin
from ..progress import przetlumacz_komunikat, przetlumacz_postep

TERMINAL_STATUSES = {
    ImportSession.Status.FETCHED,
    ImportSession.Status.VERIFIED,
    ImportSession.Status.SOURCE_MATCHED,
    ImportSession.Status.AUTHORS_MATCHED,
    ImportSession.Status.PUNKTACJA,
    ImportSession.Status.PBN_CHECK,
    ImportSession.Status.REVIEW,
    ImportSession.Status.COMPLETED,
    ImportSession.Status.CANCELLED,
}


class ImportTaskStatusView(ImporterPermissionMixin, View):
    """GET — renderuje partial postępu (HTMX) lub pełną stronę."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        is_htmx = request.headers.get("HX-Request") == "true"

        if session.status == ImportSession.Status.IMPORT_FAILED:
            return self._render_error(request, session, is_htmx)

        if session.status in TERMINAL_STATUSES:
            return self._redirect_to_continue(session, is_htmx)

        # Watchdog: sesja w locie (FETCHING/CREATING) tkwiąca ponad próg to
        # martwy/zgubiony worker — task nie wykona bloku except, więc bez tego
        # sesja wisiałaby wiecznie. Poll (every 3s) jest tu, gdy user patrzy
        # na spinner, więc self-heal ma natychmiastowy efekt bez osobnej infry.
        if session.is_stalled():
            session.mark_stalled()
            return self._render_error(request, session, is_htmx)

        info = None
        if session.celery_task_id:
            task = AsyncResult(session.celery_task_id)
            if isinstance(task.info, dict):
                info = task.info

        return self._render_progress(request, session, info, is_htmx)

    def _render_error(self, request, session, is_htmx):
        template = (
            "importer_publikacji/partials/task_error.html"
            if is_htmx
            else "importer_publikacji/step_task_status.html"
        )
        # HTMX podmienia tylko blok postępu — nagłówek strony zmieniamy
        # przez hx-swap-oob w task_error.html.
        ctx = {
            "session": session,
            "naglowek_oob": is_htmx,
            # Komunikat zapisany po polsku — w bieżącym języku interfejsu.
            "komunikat_bledu": przetlumacz_komunikat(session.last_error_message),
        }
        if session.last_failed_stage == "create":
            # FD#623: tworzenie rekordu odrzucone z powodu dyscyplin autorów
            # — pokaż listę z odnośnikami; po poprawce „Spróbuj ponownie".
            from ..dyscypliny import autorzy_z_niezgodna_dyscyplina

            ctx["autorzy_niezgodna_dyscyplina"] = autorzy_z_niezgodna_dyscyplina(
                session
            )
        return render(request, template, ctx)

    def _redirect_to_continue(self, session, is_htmx):
        url = session.get_continue_url()
        if url is None:
            from django.urls import reverse

            url = reverse("importer_publikacji:index")
        if is_htmx:
            response = HttpResponse(status=200)
            response["HX-Redirect"] = url
            return response
        return HttpResponseRedirect(url)

    def _render_progress(self, request, session, info, is_htmx):
        ctx = {"session": session, "info": przetlumacz_postep(info)}
        template = (
            "importer_publikacji/partials/task_progress.html"
            if is_htmx
            else "importer_publikacji/step_task_status.html"
        )
        return render(request, template, ctx)
