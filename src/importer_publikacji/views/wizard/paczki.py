"""Import paczki prac: lista wpisów, start importu wpisu, pomijanie."""

from django.db import transaction
from django.http import HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View

from ...models import (
    EntryStatus,
    ImportSession,
    MultipleWorksImport,
    MultipleWorksImportEntry,
)
from ...permissions import ImporterPermissionMixin
from ..helpers import BATCH_DETAIL, _is_htmx_partial, _render_full_page
from .pobieranie import _start_import_session


class MultipleWorksImportDetailView(ImporterPermissionMixin, View):
    """Lista wpisów paczki z per-wpis statusem i akcjami (drip import)."""

    def get(self, request, batch_id):
        batch = self.get_scoped_or_404(MultipleWorksImport, pk=batch_id)
        entries = list(batch.entries.select_related("session"))
        # Sweep zombie: martwy worker zostawia sesje w FETCHING/CREATING —
        # bez tego wpis wisialby "w toku" i paczka nigdy nie bylaby gotowa.
        for entry in entries:
            if entry.session is not None and entry.session.is_stalled():
                entry.session.mark_stalled()
        if batch.jest_lista_doi:
            # Paczka z „Importu wielu DOI” (FD#483) ma własny ekran zbiorczy.
            from ..wiele_doi import render_paczka_doi

            return render_paczka_doi(request, batch, entries)
        return _render_full_page(
            request,
            BATCH_DETAIL,
            {
                "batch": batch,
                "entries": entries,
                "progress": batch.progress,
                "nastepny": nastepny_wpis(batch, entries),
            },
        )


#: Statusy TERMINALNE (odwrotność in-flight): sesja w którymkolwiek z nich
#: jest skończona/martwa, więc wolno wystartować import wpisu od nowa.
#: NB: NIE mylić z ``ImportSession._INFLIGHT_STATUSES`` (FETCHING/CREATING),
#: które trzyma statusy przeciwne — stąd celowo inna, jednoznaczna nazwa.
_TERMINAL_STATUSES = (
    ImportSession.Status.COMPLETED,
    ImportSession.Status.IMPORT_FAILED,
    ImportSession.Status.CANCELLED,
)


def _importuj_wpis(request, entry):
    """Wystartuj (albo kontynuuj) import wpisu paczki; zwraca przekierowanie.

    Wiersz wpisu jest blokowany na czas sprawdzenia i startu sesji — dwa
    równoległe kliknięcia (albo dwie karty) nie założą dwóch sesji dla
    jednej pracy; drugie trafi do sesji założonej przez pierwsze.
    """
    with transaction.atomic():
        entry = (
            # of=("self",): PostgreSQL nie blokuje strony NULL złączenia
            # zewnętrznego (wpis może nie mieć sesji).
            MultipleWorksImportEntry.objects.select_for_update(of=("self",))
            .select_related("session", "parent")
            .get(pk=entry.pk)
        )
        return _importuj_zablokowany_wpis(request, entry)


def _importuj_zablokowany_wpis(request, entry):
    if entry.status == EntryStatus.IMPORTED:
        # Wpis juz zaimportowany — nie startuj kolejnej sesji (defense
        # przed stalym formularzem "Importuj" w drugiej karcie albo
        # powtorzonym POST-em), tylko odesle do gotowej strony wpisu.
        return HttpResponseRedirect(entry.session.get_continue_url())
    if entry.parse_error:
        return HttpResponseBadRequest(_("Wpis uszkodzony — nie można zaimportować."))
    session = entry.session
    if (
        session is not None
        and session.status not in _TERMINAL_STATUSES
        and not session.is_stalled()
    ):
        # Juz sie importuje — nie startuj drugiej sesji (defense double-click).
        return HttpResponseRedirect(session.get_continue_url())
    session = _start_import_session(
        request, entry.parent.provider_name, entry.raw_bibtex
    )
    entry.session = session
    entry.save(update_fields=["session"])
    url = reverse(
        "importer_publikacji:task-status",
        kwargs={"session_id": session.pk},
    )
    return HttpResponseRedirect(url)


def nastepny_wpis(batch, entries=None):
    """Pierwszy (wg kolejności) wpis paczki, nad którym redaktor może teraz
    pracować — dla przycisku „Importuj następną” (FD#743).

    Pomija wpisy zaimportowane, pominięte, uszkodzone, z błędem (te mają
    własny przycisk „Ponów”), anulowane w kreatorze, a także sesje w trakcie
    pobierania/tworzenia. „Następna” to zawsze pierwsza taka praca od góry
    listy, nie kolejna po bieżącej — porzuconą w połowie pracę przycisk
    otworzy ponownie, dopóki redaktor jej nie skończy albo nie pominie.
    W paczce DOI pomija też wpisy czekające w kolejce pobierania w tle —
    chyba że pobieranie stoi (wtedy import startuje ręcznie, jak „Pobierz”).
    Zwraca ``None``, gdy nie ma nic do zrobienia.
    """
    if entries is None:
        entries = list(batch.entries.select_related("session"))
    kolejka_dziala = False
    if batch.jest_lista_doi:
        from ...wiele_doi import pobieranie_przerwane

        kolejka_dziala = not pobieranie_przerwane(batch, entries)
    for entry in entries:
        status = entry.status
        if status == EntryStatus.PENDING:
            if entry.session is not None:
                # Sesja anulowana: redaktor zrezygnował z tej pracy w kreatorze
                # („Anuluj”) — nie wracamy do niej sami; w wierszu zostaje
                # ręczny przycisk „Importuj”/„Pobierz”.
                continue
            if kolejka_dziala:
                continue  # DOI czeka na pobranie w tle
            return entry
        if status == EntryStatus.IN_PROGRESS:
            if entry.session.status in (
                ImportSession.Status.FETCHING,
                ImportSession.Status.CREATING,
            ):
                continue
            return entry
    return None


class BatchEntryImportView(ImporterPermissionMixin, View):
    """Wystartuj import pojedynczego wpisu paczki (leniwy drip)."""

    def post(self, request, entry_id):
        entry = self.get_scoped_or_404(
            MultipleWorksImportEntry, uczelnia_path="parent__uczelnia", pk=entry_id
        )
        return _importuj_wpis(request, entry)


class BatchNextView(ImporterPermissionMixin, View):
    """„Importuj następną”: otwórz w kreatorze pierwszą pracę z paczki, która
    czeka na redaktora (FD#743). Gdy nie ma żadnej — powrót do paczki."""

    def post(self, request, batch_id):
        batch = self.get_scoped_or_404(MultipleWorksImport, pk=batch_id)
        entry = nastepny_wpis(batch)
        if entry is None:
            return HttpResponseRedirect(
                reverse(
                    "importer_publikacji:batch-detail",
                    kwargs={"batch_id": batch.pk},
                )
            )
        return _importuj_wpis(request, entry)


class BatchEntrySkipView(ImporterPermissionMixin, View):
    """Pomiń lub przywróć wpis paczki (listy DOI i BibTeX).

    Pole ``pomin`` (``1``/``0``) ustawia żądany stan — powtórzone albo
    spóźnione żądanie niczego nie odwraca (FD#743). Bez tego pola widok
    przełącza stan, jak dotąd. Żądanie HTMX dostaje sam fragment listy,
    więc strona nie przeładowuje się i nie skacze na górę.
    """

    def post(self, request, entry_id):
        entry = self.get_scoped_or_404(
            MultipleWorksImportEntry, uczelnia_path="parent__uczelnia", pk=entry_id
        )
        htmx = _is_htmx_partial(request)
        if entry.status == EntryStatus.IMPORTED:
            if htmx:
                # Lista była nieaktualna (rekord utworzono np. w innej karcie):
                # pokaż świeży stan zamiast błędu, który wyczyściłby kreator.
                return self._fragment_paczki(request, entry.parent)
            return HttpResponseBadRequest(_("Nie można pominąć zaimportowanego wpisu."))
        if "pomin" in request.POST:
            entry.skipped = request.POST["pomin"] == "1"
        else:
            entry.skipped = not entry.skipped
        entry.save(update_fields=["skipped"])
        if htmx:
            return self._fragment_paczki(request, entry.parent)
        url = reverse(
            "importer_publikacji:batch-detail",
            kwargs={"batch_id": entry.parent_id},
        )
        return HttpResponseRedirect(url)

    @staticmethod
    def _fragment_paczki(request, batch):
        entries = list(batch.entries.select_related("session"))
        if batch.jest_lista_doi:
            from ..wiele_doi import render_paczka_doi

            return render_paczka_doi(request, batch, entries)
        return render(
            request,
            BATCH_DETAIL,
            {"batch": batch, "entries": entries, "progress": batch.progress},
        )
