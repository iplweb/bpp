"""Krok „Pobierz dane”: walidacja identyfikatora i start sesji importu."""

import uuid

from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View

from bpp.models import Uczelnia

from ...forms import FetchForm
from ...models import ImportSession, MultipleWorksImport, MultipleWorksImportEntry
from ...permissions import ImporterPermissionMixin
from ...providers import InputMode, get_provider
from ...tasks import fetch_session_task
from ..helpers import STEP_FETCH, _fetch_context
from .wspolne import _hx_or_redirect


def _create_batch(request, provider_name, normalized, records):
    """Utwórz ``MultipleWorksImport`` + wszystkie jego wpisy naraz."""
    batch = MultipleWorksImport.objects.create(
        created_by=request.user,
        uczelnia=Uczelnia.objects.get_for_request(request),
        provider_name=provider_name,
        raw_input=normalized,
    )
    MultipleWorksImportEntry.objects.bulk_create(
        [
            MultipleWorksImportEntry(
                parent=batch,
                order=i,
                raw_bibtex=rec.raw,
                title=rec.title,
                parse_error="" if rec.ok else rec.error,
            )
            for i, rec in enumerate(records)
        ]
    )
    return batch


def _zgloszenie_z_pola(request, value):
    """Zwaliduj wartość ukrytego pola ``zgloszenie`` z ``FetchForm``.

    Zwraca instancję ``Zgloszenie_Publikacji`` albo ``None``.

    Ukryte pole to zwykły ``<input type=hidden>`` — jego wartość jest w pełni
    pod kontrolą klienta (wystarczy jeden POST z podmienionym pk). Dlatego
    ścieżka jawna („Użyj importera") MUSI przejść przez tę samą bramkę, co
    ścieżki automatyczna i operatorska: :func:`zgloszenia.zgloszenie_dozwolone`
    egzekwuje prawo do czytania zgłoszeń, granicę uczelni (D8) i wykluczone
    statusy (D9), a
    ``SoftDeleteManager`` odsiewa zgłoszenia soft-usunięte. Bez tego redaktor
    jednej uczelni mógłby przestemplować zgłoszenie innej (albo zgłoszenie
    w statusie SPAM/ODRZUCONO/WYMAGA_ZMIAN) na ZAIMPORTOWANY.

    Wartość niepoprawna (nieistniejąca, spoza uczelni, w wykluczonym statusie)
    jest ignorowana po cichu — import startuje bez wiązania i operator nie
    dostaje błędu.
    """
    if not value:
        return None

    from ...zgloszenia import zgloszenie_dozwolone

    return zgloszenie_dozwolone(
        value, Uczelnia.objects.get_for_request(request), request.user
    )


def _powrot_z_pola(form):
    """Wartość ``ImportSession.powrot_do_zgloszen`` dla tego POST-a (FD#482).

    O tym, że operator przyszedł z modułu zgłoszeń, rozstrzyga SUROWE ukryte
    pole ``zgloszenie`` — przycisk „Użyj importera" zawsze je wypełnia. Nie
    patrzymy na wynik :func:`_zgloszenie_z_pola`: zgłoszenie odrzucone przez
    walidację (np. w międzyczasie zwrócone autorowi) nie zmienia tego, że
    operator ma dokąd wracać.
    """
    if not form.data.get("zgloszenie"):
        return None

    from ...zgloszenia import normalizuj_filtry_listy_zgloszen

    return normalizuj_filtry_listy_zgloszen(form.cleaned_data.get("zgloszenia_filtry"))


def _start_import_session(
    request, provider_name, identifier, zgloszenie=None, powrot_do_zgloszen=None
):
    """Utwórz sesję importu (FETCHING) + wystartuj task fetch.

    BEZ guardu double-click po ``identifier`` — używane też przez import
    pojedynczego wpisu paczki, gdzie duplikaty wpisów są dozwolone, a przed
    podwójnym startem chroni ``entry.session`` po stronie wołającego.

    ``zgloszenie`` (opcjonalne) wiąże sesję ze zgłoszeniem publikacji, które
    ten import ma domknąć — musi być zapisane już przy tworzeniu, bo zadanie
    Celery dostaje wyłącznie id sesji.

    ``powrot_do_zgloszen`` — patrz :func:`_powrot_z_pola` (FD#482).
    """
    session = ImportSession.objects.create(
        created_by=request.user,
        uczelnia=Uczelnia.objects.get_for_request(request),
        provider_name=provider_name,
        identifier=identifier,
        status=ImportSession.Status.FETCHING,
        raw_data={},
        normalized_data={},
        zgloszenie=zgloszenie,
        powrot_do_zgloszen=powrot_do_zgloszen,
    )
    # Identyfikator zadania zapisujemy PRZED wysłaniem (FD#512): zadanie
    # sprawdza po nim, czy wciąż jest zadaniem tej sesji.
    session.celery_task_id = str(uuid.uuid4())
    session.save(update_fields=["celery_task_id"])
    fetch_session_task.apply_async(
        args=[session.pk, request.user.pk], task_id=session.celery_task_id
    )
    return session


def _invalid_identifier_message(provider, raw_input) -> str:
    """Komunikat dla odrzuconego identyfikatora: konkretny powód od providera
    (np. „tylko HTTPS na porcie 443”), a gdy go brak — ogólny opis formatu."""
    explain = provider.identifier_error(raw_input)
    if isinstance(explain, str) and explain:
        return explain
    help_hint = getattr(provider, "input_help_text", "")
    placeholder = getattr(provider, "input_placeholder", "")
    msg = _("Nie rozpoznano formatu dla dostawcy „%(dostawca)s”.") % {
        "dostawca": _(provider.name)
    }
    if help_hint:
        msg += " " + _("Oczekiwany format: %(format)s") % {"format": help_hint}
    if placeholder:
        msg += " " + _("Przykład: %(przyklad)s") % {"przyklad": placeholder}
    return msg


class FetchView(ImporterPermissionMixin, View):
    """Walidacja identyfikatora + utworzenie sesji + enqueue Celery task-a."""

    def post(self, request):
        form = FetchForm(request.POST, request.FILES)
        if not form.is_valid():
            return render(
                request,
                STEP_FETCH,
                _fetch_context(form, provider_name=request.POST.get("provider")),
            )

        provider_name = form.cleaned_data["provider"]
        request.session["importer_last_provider"] = provider_name
        provider = get_provider(provider_name)
        zgloszenie = _zgloszenie_z_pola(request, form.cleaned_data.get("zgloszenie"))
        powrot_do_zgloszen = _powrot_z_pola(form)

        if provider.input_mode == InputMode.TEXT:
            raw_input = form.cleaned_data["text_input"]
            error_field = "text_input"
        elif provider.input_mode == InputMode.FILE:
            # Plik zapisujemy od razu — zadanie Celery dostaje tylko id
            # sesji, a identyfikatorem jest klucz zapisanego pliku. Każde
            # przesłanie to nowy klucz, więc guard double-click niżej go nie
            # złapie; podwójne upuszczenie da dwie sesje, nic gorszego.
            from ...pdf_storage import zapisz_pdf

            raw_input = zapisz_pdf(form.cleaned_data["plik"])
            error_field = "plik"
        else:
            raw_input = form.cleaned_data["identifier"]
            error_field = "identifier"

        normalized = provider.validate_identifier(raw_input)
        if normalized is None:
            form.add_error(
                error_field, _invalid_identifier_message(provider, raw_input)
            )
            return render(
                request,
                STEP_FETCH,
                _fetch_context(form, provider_name=provider_name),
            )

        # Wielo-rekordowe wejście (BibTeX z ≥2 wpisami) → paczka, nie
        # pojedyncza sesja. Pojedyncze sesje powstają leniwie przy
        # imporcie wpisu.
        records = provider.split_input(normalized)
        if len(records) >= 2:
            batch = _create_batch(request, provider_name, normalized, records)
            url = reverse(
                "importer_publikacji:batch-detail",
                kwargs={"batch_id": batch.pk},
            )
            return _hx_or_redirect(request, url)

        # Idempotency (C2): jesli juz jest sesja in-flight tego samego usera
        # dla tego samego (provider, identifier), nie startuj kolejnej —
        # zredirectuj do istniejacej. Defense przed double-click i refresh.
        recent_in_flight = (
            ImportSession.objects.filter(
                created_by=request.user,
                provider_name=provider_name,
                identifier=normalized,
                status__in=[
                    ImportSession.Status.FETCHING,
                    ImportSession.Status.FETCHED,
                ],
            )
            .order_by("-created")
            .first()
        )
        if recent_in_flight is not None:
            # Ta gałąź omija _start_import_session, więc wiązanie ze
            # zgłoszeniem zginęłoby po cichu. Dopisz je, gdy sesja jeszcze
            # żadnego nie ma; NIE nadpisuj, gdy ma już inne — pierwsze
            # wiązanie wygrywa, inaczej przypadkowy re-submit przestemplowałby
            # sesję na cudze zgłoszenie.
            #
            # Warunkowy UPDATE, nie load-modify-save: sesja jest z definicji
            # in-flight, więc ``fetch_session_task`` trzyma RÓWNOLEGLE własną,
            # starszą instancję tego wiersza. Zapis przez ``.save()`` przegrałby
            # z pełnym ``session.save()`` workera (lost update — worker wpisałby
            # z powrotem ``zgloszenie_id = NULL``). „Dopisz gdy puste" siedzi tu
            # w klauzuli WHERE, więc rozstrzyga baza, nie kolejność zapisów.
            if zgloszenie is not None:
                ImportSession.objects.filter(
                    pk=recent_in_flight.pk, zgloszenie__isnull=True
                ).update(zgloszenie=zgloszenie)
            # To samo dla „Wróć do zgłoszeń" (FD#482): dopisz, gdy puste.
            if powrot_do_zgloszen is not None:
                ImportSession.objects.filter(
                    pk=recent_in_flight.pk, powrot_do_zgloszen__isnull=True
                ).update(powrot_do_zgloszen=powrot_do_zgloszen)
            return _hx_or_redirect(request, recent_in_flight.get_continue_url())

        session = _start_import_session(
            request,
            provider_name,
            normalized,
            zgloszenie=zgloszenie,
            powrot_do_zgloszen=powrot_do_zgloszen,
        )

        url = reverse(
            "importer_publikacji:task-status",
            kwargs={"session_id": session.pk},
        )
        return _hx_or_redirect(request, url)
