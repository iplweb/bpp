"""Krok „Sprawdź w innych źródłach”: wybór odpowiednika pracy w PBN."""

import uuid

from django.db import transaction
from django.http import HttpResponseBadRequest
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View

from ...inny_pbn_uid import wiersze_bez_zgody
from ...models import KLUCZ_ZRODLA_SPRAWDZONE, ImportSession
from ...permissions import ImporterPermissionMixin
from ...tasks import fetch_session_task
from ..helpers import _is_htmx_partial
from ..steps import _render_authors_step, _render_verify_step, _render_zrodla_step
from .wspolne import _hx_or_redirect, _patent_guard


class PbnCheckView(ImporterPermissionMixin, View):
    """Dawny krok „Sprawdź w PBN” przed przeglądem.

    Odpowiednik wybiera się teraz w kroku 2 („Sprawdź w innych źródłach”);
    stary adres (zakładki, otwarte karty) prowadzi tam."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        return _hx_or_redirect(
            request,
            reverse("importer_publikacji:zrodla", kwargs={"session_id": session.pk}),
        )

    def post(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        return _hx_or_redirect(
            request, session.get_continue_url() or reverse("importer_publikacji:index")
        )


class ZrodlaView(ImporterPermissionMixin, View):
    """Krok 2 „Sprawdź w innych źródłach” (PBN, a przy imporcie z PBN —
    CrossRef). „Dalej” = zostaw źródło i uzupełnij z drugiego tylko braki."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        guard = _patent_guard(request, session)
        if guard is not None:
            return guard
        if _is_htmx_partial(request):
            return _render_zrodla_step(request, session)
        from ..steps import _render_zrodla_full

        return _render_zrodla_full(request, session)

    def post(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        session.matched_data[KLUCZ_ZRODLA_SPRAWDZONE] = True
        session.modified_by = request.user
        session.save(update_fields=["matched_data", "modified_by", "modified"])
        if session.status == ImportSession.Status.FETCHED:
            return _render_verify_step(request, session)
        # Powrót z przeglądu (zmiana odpowiednika) — tam, gdzie sesja stoi.
        return _hx_or_redirect(
            request, session.get_continue_url() or reverse("importer_publikacji:index")
        )


class WezDaneZPbnView(ImporterPermissionMixin, View):
    """„Weź dane z PBN”: odpowiednik w PBN staje się źródłem głównym.

    Sesja zostaje ta sama (wiązanie ze zgłoszeniem, powrót do listy
    zgłoszeń), ale dane pobieramy od nowa z PBN — tak jak „Ponów” po błędzie
    pobierania. Pierwotne źródło sprawdzi i uzupełni braki samo, jako drugie.
    """

    def post(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        mongo_id = (request.POST.get("mongo_id") or "").strip()
        if (
            session.provider_name == "PBN"
            or session.status != ImportSession.Status.FETCHED
            or not mongo_id
            or mongo_id != (session.matched_data or {}).get("pbn_mongo_id")
        ):
            return HttpResponseBadRequest(_("Nie można przełączyć źródła na PBN."))

        with transaction.atomic():
            ImportSession.objects.select_for_update().get(pk=session.pk)
            session.authors.all().delete()
            session.matched_data = {
                "poprzednie_zrodlo": {
                    "provider": session.provider_name,
                    "identifier": session.identifier,
                }
            }
            session.provider_name = "PBN"
            session.identifier = mongo_id
            session.raw_data = {}
            session.normalized_data = {}
            session.status = ImportSession.Status.FETCHING
            session.modified_by = request.user
            session.celery_task_id = str(uuid.uuid4())
            session.save()

        fetch_session_task.apply_async(
            args=[session.pk, request.user.pk], task_id=session.celery_task_id
        )
        return _hx_or_redirect(
            request,
            reverse(
                "importer_publikacji:task-status", kwargs={"session_id": session.pk}
            ),
        )


def _po_zmianie_odpowiednika(request, session, poprzedni):
    """FD#512: przelicz sesję po zmianie/usunięciu odpowiednika w PBN.

    Dane autorów wzięte z poprzedniej pracy w PBN są wycofywane (patrz
    ``zrodla.po_zmianie_odpowiednika``). Jeśli przez to któryś autor
    przestał być dopasowany, sesja wraca do kroku „Dopasowanie autorów” —
    niedopasowany autor zostałby przy tworzeniu rekordu po cichu pominięty.
    Zwraca odpowiedź z krokiem autorów albo ``None``.
    """
    from ...zrodla import po_zmianie_odpowiednika

    if not po_zmianie_odpowiednika(session, request.user, poprzedni):
        return None
    # W kroku 2 (zaraz po pobraniu) autorzy nie są jeszcze potwierdzeni —
    # redaktor dojdzie do nich zwykłą drogą (weryfikacja, źródło, autorzy).
    if session.status in (
        ImportSession.Status.FETCHED,
        ImportSession.Status.VERIFIED,
    ):
        return None
    niedopasowani = session.authors.filter(matched_autor=None).count()
    niedopasowani += len(wiersze_bez_zgody(session))
    if not niedopasowani:
        return None
    session.status = ImportSession.Status.SOURCE_MATCHED
    session.modified_by = request.user
    session.save(update_fields=["status", "modified_by", "modified"])
    return _render_authors_step(
        request,
        session,
        error=_(
            "Po zmianie odpowiednika w PBN wycofano dane wzięte z poprzedniej "
            "pracy. Autorów do ponownego dopasowania: %(liczba)s — "
            "importer rozpoznał ich wcześniej po identyfikatorze osoby z tamtej "
            "pracy albo mają w BPP inny PBN UID niż w nowej. Dopasuj ich "
            "i potwierdź autorów jeszcze raz."
        )
        % {"liczba": niedopasowani},
    )


class PbnSelectView(ImporterPermissionMixin, View):
    """Wybierz rekord PBN jako odpowiednik importowanej pracy."""

    def post(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        guard = _patent_guard(request, session)
        if guard is not None:
            return guard
        from ..pbn_search import _select_pbn_equivalent, wyluskaj_pbn_uid
        from ..steps import _render_zrodla_step as _render

        reczny = "pbn_reczny" in request.POST
        if reczny:
            # Redaktor wpisał PBN UID albo wkleił link do pracy w PBN.
            wpisane = (request.POST.get("pbn_reczny") or "").strip()
            mongo_id = wyluskaj_pbn_uid(wpisane)
            if mongo_id is None:
                return _render(
                    request,
                    session,
                    blad_wyboru=_(
                        "Nie rozpoznano PBN UID w „%(wpisane)s”. Wpisz PBN UID "
                        "(24 znaki, cyfry i litery a–f) albo wklej link "
                        "do pracy w PBN."
                    )
                    % {"wpisane": wpisane},
                )
        else:
            # Ukryte pole formularza — nie ufamy mu bardziej niż polu
            # wpisywanemu ręcznie: tylko 24 znaki szesnastkowe.
            from ...pbn_siec import pbn_uid_lub_none

            mongo_id = pbn_uid_lub_none((request.POST.get("mongo_id") or "").strip())
            if mongo_id is None:
                return _render(
                    request,
                    session,
                    blad_wyboru=_("Niepoprawny PBN UID — wybierz rekord z listy."),
                )

        poprzedni = session.matched_data.get("pbn_mongo_id")
        if not _select_pbn_equivalent(session, request.user, mongo_id):
            return _render(
                request,
                session,
                blad_wyboru=_(
                    "Nie udało się wskazać rekordu PBN UID %(pbn_uid)s: nie ma "
                    "go w PBN albo został tam usunięty."
                )
                % {"pbn_uid": mongo_id},
            )
        wymaga_autorow = _po_zmianie_odpowiednika(request, session, poprzedni)
        if wymaga_autorow is not None:
            return wymaga_autorow
        # Nie ponawiamy wyszukiwania — pokazujemy wynik wyboru.
        return _render(request, session, do_search=False)


class PbnClearView(ImporterPermissionMixin, View):
    """Usuń wybrany odpowiednik PBN."""

    def post(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        guard = _patent_guard(request, session)
        if guard is not None:
            return guard

        from ..pbn_search import _clear_pbn_equivalent

        poprzedni = session.matched_data.get("pbn_mongo_id")
        _clear_pbn_equivalent(session)
        wymaga_autorow = _po_zmianie_odpowiednika(request, session, poprzedni)
        if wymaga_autorow is not None:
            return wymaga_autorow
        return _render_zrodla_step(request, session)
