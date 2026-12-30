"""Koniec kreatora: przegląd, utworzenie rekordu, podsumowanie, anulowanie."""

from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views import View

from ...inny_pbn_uid import waliduj_pbn_uid_sesji
from ...models import ImportSession
from ...permissions import ImporterPermissionMixin
from ...tasks import create_publication_task
from ..helpers import (
    STEP_DONE,
    STEP_LANDING,
    STEP_PONOWNE_UTWORZENIE,
    _is_htmx_partial,
    _landing_context,
    _push_url,
    _render_full_page,
    _with_breadcrumbs_oob,
)
from ..steps import _render_review_step
from .paczki import nastepny_wpis


class ReviewView(ImporterPermissionMixin, View):
    """Przegląd końcowy przed utworzeniem rekordu."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        if _is_htmx_partial(request):
            return _render_review_step(request, session)
        from ..steps import _render_review_full

        return _render_review_full(request, session)


def _przekieruj(request, url):
    """Przekierowanie; dla HTMX pełne (``HX-Redirect``), żeby nie wstawić
    strony w fragment kreatora."""
    if request.headers.get("HX-Request"):
        response = HttpResponse(status=200)
        response["HX-Redirect"] = url
        return response
    return HttpResponseRedirect(url)


def _url_ponownego_utworzenia(session):
    return reverse(
        "importer_publikacji:create-again", kwargs={"session_id": session.pk}
    )


class CreateView(ImporterPermissionMixin, View):
    """Enqueueuje create_publication_task; redirect na task-status.

    Sesja, która utworzyła już pracę (zakończona albo w błędzie po
    utworzeniu rekordu), tworzy ją ponownie tylko z potwierdzeniem ze strony
    :class:`PonowneUtworzenieView` (pole ``potwierdz_ponowne``)."""

    dopusc_ponowne_utworzenie = True

    def post(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        potwierdzone = self.ponowne_utworzenie_potwierdzone()

        # Idempotency (C2): jesli sesja juz jest w trakcie tworzenia — nie
        # enqueueuj kolejnego taska. Redirect do task-status zamiast
        # podwojnego POST-a.
        if session.status == ImportSession.Status.CREATING:
            return _przekieruj(request, session.get_continue_url())

        if not potwierdzone and (
            session.status == ImportSession.Status.COMPLETED
            or session.created_record_id
        ):
            return _przekieruj(request, _url_ponownego_utworzenia(session))

        # #438: pre-flight afiliacji — zanim wejdziemy dalej w importera
        # (enqueue taska), odmów utworzenia pracy, gdy któryś dopasowany autor
        # afiliowałby do jednostki nieprzyjmującej afiliacji (np. wydział).
        # User dostaje komunikat na przeglądzie i może poprawić dopasowanie.
        from django.core.exceptions import ValidationError

        from ...dyscypliny import (
            autorzy_z_niezgodna_dyscyplina,
            waliduj_dopisywanie_dyscyplin,
            waliduj_dyscypliny_autorow_spoza_uczelni,
        )
        from ..publikacja import (
            waliduj_afiliacje_sesji,
            waliduj_jednostki_sesji,
            waliduj_zdublowanych_autorow_sesji,
        )
        from ..steps import _render_review_full, _render_review_step

        try:
            # BPP-3V: lista mogła się zmienić po kroku „Autorzy”.
            waliduj_zdublowanych_autorow_sesji(session)
            waliduj_afiliacje_sesji(session)
            waliduj_pbn_uid_sesji(session)
            # FD#749: jednostka zdjęta autorowi po kroku „Autorzy”.
            waliduj_jednostki_sesji(session)
            # FD#640: autor spoza uczelni z dyscypliną ze zgłoszenia (np.
            # redakcja odpięła go od jednostek uczelni po kroku „Autorzy”).
            waliduj_dyscypliny_autorow_spoza_uczelni(session)
            # Uczelnia z wyłączonym dopisywaniem dyscyplin — autor bez
            # przypisania na rok pracy nie może dostać wybranej dyscypliny.
            waliduj_dopisywanie_dyscyplin(session)
        except ValidationError as exc:
            error = " ".join(exc.messages)
            if request.headers.get("HX-Request"):
                return _render_review_step(request, session, error=error)
            return _render_review_full(request, session, error=error)

        # FD#623: autor przypisany na rok pracy do innej dyscypliny niż
        # wybrana — lista z odnośnikami (popraw w nowej karcie i kliknij
        # „Utwórz" ponownie), zamiast nieudanego taska.
        niezgodni = autorzy_z_niezgodna_dyscyplina(session)
        if niezgodni:
            extra = {"autorzy_niezgodna_dyscyplina": niezgodni}
            if request.headers.get("HX-Request"):
                return _render_review_step(request, session, extra=extra)
            return _render_review_full(request, session, extra=extra)

        # Patent nie ma ścieżki eksportu do PBN — ignoruj also_pbn nawet gdy
        # przyszło w POST (replay ze starej karty / ręczny POST).
        also_pbn = (
            "_create_and_pbn" in request.POST
            and session.rodzaj_rekordu != ImportSession.RodzajRekordu.PATENT
        )

        # Persist for retry path (Task 10 reads this)
        session.matched_data["pbn_export_pending"] = also_pbn

        # Warunkowy UPDATE zamiast ``save()``: przejście w CREATING wygrywa
        # dokładnie jedno żądanie (dwa kliknięcia, dwie karty), a sesja, która
        # w międzyczasie utworzyła pracę, nie zleci drugiej bez potwierdzenia.
        do_przelaczenia = ImportSession.objects.filter(pk=session.pk).exclude(
            status__in=[
                ImportSession.Status.CREATING,
                ImportSession.Status.CANCELLED,
            ]
        )
        if not potwierdzone:
            do_przelaczenia = do_przelaczenia.exclude(
                status=ImportSession.Status.COMPLETED
            ).filter(created_record_id__isnull=True)
        przelaczono = do_przelaczenia.update(
            matched_data=session.matched_data,
            status=ImportSession.Status.CREATING,
            last_error_message="",
            last_error_traceback="",
            last_failed_stage="",
            modified=timezone.now(),
        )
        if not przelaczono:
            session.refresh_from_db()
            if session.status != ImportSession.Status.CREATING and (
                session.created_record_id
            ):
                return _przekieruj(request, _url_ponownego_utworzenia(session))
            return _przekieruj(request, session.get_continue_url())

        task = create_publication_task.delay(session.pk, request.user.pk, also_pbn)
        session.celery_task_id = task.id
        session.save(update_fields=["celery_task_id"])

        url = reverse(
            "importer_publikacji:task-status",
            kwargs={"session_id": session.pk},
        )
        return _przekieruj(request, url)


class PonowneUtworzenieView(ImporterPermissionMixin, View):
    """Strona potwierdzenia ponownego utworzenia pracy (GET).

    Sesja utworzyła już pracę, a ktoś chce ją wprowadzić drugi raz (np.
    pracę skasowano w BPP). Strona mówi, co się stało z tamtą pracą,
    i wysyła formularz do :class:`CreateView` z polem potwierdzenia."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        if (
            session.status != ImportSession.Status.COMPLETED
            and not session.created_record_id
        ):
            # Nic jeszcze nie utworzono — potwierdzenie zbędne.
            return HttpResponseRedirect(session.get_continue_url())

        from ..steps import pokazac_utworz_i_pbn

        record, stan = session.stan_utworzonej_pracy()
        ctx = {
            "session": session,
            "record": record,
            "stan_pracy": stan,
            "show_save_and_pbn": pokazac_utworz_i_pbn(request, session),
            "anuluj_url": session.get_continue_url(),
        }
        return _render_full_page(request, STEP_PONOWNE_UTWORZENIE, ctx)


def _domkniete_zgloszenie(session):
    """Zgłoszenie faktycznie domknięte przez tę sesję albo ``None``.

    Trzy warunki: sesja ma wiązanie, zgłoszenie nie jest soft-usunięte (dostęp
    przez FK idzie ``_base_manager``, który usuniętych NIE filtruje) i ma
    status ``ZAIMPORTOWANY`` — czyli zapis zwrotny naprawdę się wykonał.
    """
    from zglos_publikacje.models import Zgloszenie_Publikacji

    zgloszenie = session.zgloszenie
    if zgloszenie is None or zgloszenie.is_deleted:
        return None
    if zgloszenie.status != Zgloszenie_Publikacji.Statusy.ZAIMPORTOWANY:
        return None
    return zgloszenie


class DoneView(ImporterPermissionMixin, View):
    """Strona potwierdzenia utworzenia rekordu (GET).

    O domknięciu zgłoszenia informuje callout w ``partials/step_done.html``
    (kontekst ``domkniete_zgloszenie``) — NIE flash z ``django.contrib
    .messages``. Ramka komunikatów renderuje się w ``base.html`` dwukrotnie,
    a partial dokładał trzecie wystąpienie tej samej treści. Callout jest
    z natury idempotentny (stan wyliczony z bazy przy każdym GET), więc nie
    potrzebuje buchalterii „pokaż dokładnie raz" i — inaczej niż flash —
    nie znika po F5.
    """

    def get(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        from ...zgloszenia import url_powrotu_do_zgloszen

        record, stan_pracy = session.stan_utworzonej_pracy()
        if stan_pracy != ImportSession.PRACA_ISTNIEJE:
            record = None
        ctx = {
            "session": session,
            "record": record,
            "stan_pracy": stan_pracy,
            "powrot_do_zgloszen_url": url_powrotu_do_zgloszen(session),
        }
        batch_entry = getattr(session, "batch_entry", None)
        if batch_entry is not None:
            batch = batch_entry.parent
            ctx["batch"] = batch
            ctx["batch_progress"] = batch.progress
            ctx["batch_nastepny"] = nastepny_wpis(batch)

        zgloszenie = _domkniete_zgloszenie(session)
        if zgloszenie is not None:
            ctx["domkniete_zgloszenie"] = zgloszenie
            ctx["domkniete_zgloszenie_url"] = reverse(
                "admin:zglos_publikacje_zgloszenie_publikacji_change",
                args=[zgloszenie.pk],
            )

        return _render_full_page(request, STEP_DONE, ctx)


class CancelView(ImporterPermissionMixin, View):
    """Anuluj sesję importu."""

    def post(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        session.status = ImportSession.Status.CANCELLED
        session.modified_by = request.user
        session.save()

        batch_entry = getattr(session, "batch_entry", None)
        if batch_entry is not None:
            url = reverse(
                "importer_publikacji:batch-detail",
                kwargs={"batch_id": batch_entry.parent_id},
            )
            if request.headers.get("HX-Request"):
                response = HttpResponse(status=200)
                response["HX-Redirect"] = url
                return response
            return HttpResponseRedirect(url)

        # Wraca na kaflową stronę główną (bez ``?provider=``) — musi być
        # ta sama treść, co przy zwykłym GET/refreshu tego samego URL-a
        # (patrz IndexView._get_landing), inaczej Back/refresh po anulowaniu
        # pokazywałby co innego niż to, co właśnie wypchnięto do historii.
        url = reverse("importer_publikacji:index")
        ctx = _landing_context(request)
        ctx["cancelled"] = True
        response = render(request, STEP_LANDING, ctx)
        response = _with_breadcrumbs_oob(response, request)
        return _push_url(response, url)
