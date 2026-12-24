"""Class-based views wizarda importera publikacji.

Każdy widok odpowiada jednemu krokowi (Index → Fetch → Verify → Source →
Authors → Review → Create → Done) plus boczne akcje na autorach i
anulowanie sesji.
"""

import uuid

from django.db import transaction
from django.http import (
    HttpResponse,
    HttpResponseBadRequest,
    HttpResponseRedirect,
    JsonResponse,
    QueryDict,
)
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views import View

from bpp.models import Uczelnia
from bpp.views.api import ostatnia_dyscyplina, ostatnia_jednostka

from ..forms import (
    AuthorMatchForm,
    FetchForm,
    PunktacjaForm,
    SourceForm,
    VerifyForm,
)
from ..inny_pbn_uid import (
    inny_pbn_uid,
    jest_zgoda,
    waliduj_pbn_uid_sesji,
    wiersze_bez_zgody,
    zapisz_zgode,
)
from ..inny_pbn_uid import (
    komunikat as komunikat_innego_pbn_uid,
)
from ..models import (
    KLUCZ_ZRODLA_SPRAWDZONE,
    EntryStatus,
    ImportedAuthor,
    ImportSession,
    MultipleWorksImport,
    MultipleWorksImportEntry,
)
from ..permissions import ImporterPermissionMixin
from ..providers import InputMode, get_provider, get_providers_metadata
from ..tasks import create_publication_task, fetch_session_task
from ..zrodla import przyjmij_osobe_z_pbn
from .authors import (
    _create_single_author,
    _create_unmatched_authors,
    _orcid_settable_qs,
    _ustaw_orcid_autora,
    _ustaw_pbn_uid_autora,
    dociagnij_osoby_pbn,
    mozna_ustawic_orcid,
)
from .helpers import (
    BATCH_DETAIL,
    SESSIONS_PARTIAL,
    SESSIONS_SAVED_VIEW_KEY,
    STEP_DONE,
    STEP_FETCH,
    STEP_LANDING,
    STEP_PONOWNE_UTWORZENIE,
    _fetch_context,
    _is_htmx_partial,
    _landing_context,
    _push_url,
    _render_full_page,
    _sessions_filters_description,
    _sessions_list_context,
    _with_breadcrumbs_oob,
)
from .steps import (
    _is_chapter,
    _render_authors_step,
    _render_klasyfikacja_full,
    _render_klasyfikacja_step,
    _render_punktacja_step,
    _render_review_step,
    _render_source_step,
    _render_verify_full,
    _render_verify_step,
    _render_zrodla_step,
)


class SessionListView(ImporterPermissionMixin, View):
    """Lista sesji z filtrami, sortowaniem i paginacją.

    Dostępna jako samodzielna strona (link z paska „importy w toku" na
    kaflowej stronie głównej — patrz ``IndexView``) — stąd
    ``standalone=True`` w kontekście, żeby partial doklejał link powrotny
    (przy embedowaniu w kroku fetch tego klucza nie ma, więc link nie
    dubluje się tam, gdzie i tak już jesteśmy na stronie importera).

    Filtry i sortowanie (FD#615) są w adresie URL (odświeżenie i „Wstecz”
    pokazują ten sam widok), a ostatni zestaw jest też zapamiętany w sesji
    użytkownika: wejście na listę bez parametrów (link z paska importów,
    okruszki) przywraca go i pokazuje komunikat z przyciskiem „Wyczyść”.
    """

    # Żądania HTMX z tych elementów zmieniają widok listy „w miejscu” —
    # podmieniamy bieżący wpis historii zamiast dokładać nowy, żeby
    # „Wstecz” nie przechodził po kolejnych zmianach filtrów.
    _ZMIANA_W_MIEJSCU = ("session-filter-form", "session-filter-wyczysc")

    @staticmethod
    def _parametry_widoku(request):
        """Parametry listy i informacja, czy pochodzą z zapamiętanego widoku."""
        params = request.GET
        if "wyczysc" in params:
            request.session.pop(SESSIONS_SAVED_VIEW_KEY, None)
            return QueryDict(), False
        if not params:
            zapamietane = request.session.get(SESSIONS_SAVED_VIEW_KEY)
            if zapamietane:
                return QueryDict(zapamietane), True
        return params, False

    @staticmethod
    def _zapamietaj_widok(request, ctx, przywrocono):
        """Zapisz bieżący widok w sesji albo — przy przywróceniu — przygotuj
        komunikat; niepoprawny zapamiętany zestaw usuń."""
        form = ctx["filter_form"]
        if przywrocono:
            opis = _sessions_filters_description(form, ctx["sort"])
            if opis and form.is_valid():
                ctx["przywrocone_filtry"] = opis
            else:
                # Zapamiętany zestaw przestał być poprawny (np. usunięty
                # użytkownik w filtrze „Utworzył”) — nie trzymamy go dalej.
                request.session.pop(SESSIONS_SAVED_VIEW_KEY, None)
        elif form.is_valid():
            if ctx["sessions_querystring"]:
                request.session[SESSIONS_SAVED_VIEW_KEY] = ctx["sessions_querystring"]
            else:
                request.session.pop(SESSIONS_SAVED_VIEW_KEY, None)

    def get(self, request):
        params, przywrocono = self._parametry_widoku(request)
        ctx = _sessions_list_context(request, params)
        self._zapamietaj_widok(request, ctx, przywrocono)
        querystring = ctx["sessions_querystring"]

        url = reverse("importer_publikacji:sessions")
        if querystring:
            url = f"{url}?{querystring}"
        ctx["standalone"] = True
        ctx["sessions_url"] = url

        if _is_htmx_partial(request):
            response = render(request, SESSIONS_PARTIAL, ctx)
            if request.headers.get("HX-Trigger") in self._ZMIANA_W_MIEJSCU:
                response["HX-Replace-Url"] = url
            else:
                response["HX-Push-Url"] = url
            return response
        ctx["sessions_full_page"] = True
        return _render_full_page(request, SESSIONS_PARTIAL, ctx)


class IndexView(ImporterPermissionMixin, View):
    """Strona główna importera: kafelki dostawców danych albo (z parametrem
    ``?provider=``) formularz pobrania danych od konkretnego dostawcy.

    ``?provider=`` (opcjonalnie z ``?identifier=``) jest zachowane wstecznie
    kompatybilnie — używają go istniejące linki z adminowych list zmian
    (menu przy „Dodaj …” na listach Wydawnictwo_Ciagle/Zwarte, przekierowania
    dawnego „Pobierz z CrossRef”) oraz przycisk
    „Użyj importera" w adminie Zgłoszeń Publikacji. Kafle na stronie
    głównej celują w ten sam parametr, więc kliknięcie kafla renderuje
    dokładnie tę samą stronę co bezpośredni deep-link/refresh/Back.
    """

    def get(self, request):
        if request.GET.get("provider"):
            return self._get_fetch_form(request)
        return self._get_landing(request)

    def _get_fetch_form(self, request):
        provider_name = request.GET["provider"]
        # Nieznany provider (stary/zepsuty deep-link) → wróć do kafelków,
        # zamiast renderować pusty nagłówek jednego źródła.
        if provider_name not in get_providers_metadata():
            return self._get_landing(request)
        initial = {"provider": provider_name}
        if request.GET.get("identifier"):
            initial["identifier"] = request.GET["identifier"]
        # ``?zgloszenie=<pk>`` z przycisku „Użyj importera" w adminie
        # Zgłoszeń Publikacji. Ten widok NIE tworzy sesji importu (robi to
        # dopiero FetchView.post), więc parametr musi przejechać rundę
        # GET → render → POST w ukrytym polu formularza — inaczej ginie.
        # Bez walidacji: wartość nieprawidłowa i tak zostanie odrzucona
        # przy odczycie w FetchView.post.
        if request.GET.get("zgloszenie"):
            initial["zgloszenie"] = request.GET["zgloszenie"]
        # Filtry listy zgłoszeń dla „Wróć do zgłoszeń" (FD#482) — ta sama
        # runda GET → render → POST, co ``zgloszenie``.
        if request.GET.get("zgloszenia_filtry"):
            initial["zgloszenia_filtry"] = request.GET["zgloszenia_filtry"]
        form = FetchForm(initial=initial)

        ctx = _fetch_context(form, request=request, provider_name=provider_name)
        if _is_htmx_partial(request):
            response = render(request, STEP_FETCH, ctx)
            return _with_breadcrumbs_oob(response, request)
        return _render_full_page(request, STEP_FETCH, ctx)

    def _get_landing(self, request):
        ctx = _landing_context(request)
        if _is_htmx_partial(request):
            response = render(request, STEP_LANDING, ctx)
            return _with_breadcrumbs_oob(response, request)
        return _render_full_page(request, STEP_LANDING, ctx)


def _hx_or_redirect(request, url):
    """Zwróć ``HX-Redirect`` dla żądań HTMX, w przeciwnym razie zwykły 302."""
    if request.headers.get("HX-Request"):
        response = HttpResponse(status=200)
        response["HX-Redirect"] = url
        return response
    return HttpResponseRedirect(url)


def _date_to_iso(value):
    """``datetime.date`` → string ISO ``YYYY-MM-DD`` (JSON-owalny) lub None."""
    return value.isoformat() if value else None


def _patent_guard(request, session):
    """Guard kroków Source/PBN: patenty je pomijają.

    Gdy sesja jest patentem, zwróć przekierowanie na właściwy krok
    (``get_continue_url`` po gałęzi patentowej → Authors/Review) zamiast
    pozwolić widokowi Source/PBN przetworzyć request (co skorumpowałoby sesję
    patentową — zapis ``zrodlo``/``pbn_mongo_id``). Zwraca ``None`` dla
    nie-patentów (widok działa normalnie).
    """
    if session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT:
        # get_continue_url zwraca None dla statusów spoza mapy (np. CANCELLED)
        # — nie przekierowuj wtedy na literalne "None", tylko na listę sesji.
        url = session.get_continue_url() or reverse("importer_publikacji:index")
        return _hx_or_redirect(request, url)
    return None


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

    from ..zgloszenia import zgloszenie_dozwolone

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

    from ..zgloszenia import normalizuj_filtry_listy_zgloszen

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
            from ..pdf_storage import zapisz_pdf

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
            from .wiele_doi import render_paczka_doi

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
        from ..wiele_doi import pobieranie_przerwane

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
            from .wiele_doi import render_paczka_doi

            return render_paczka_doi(request, batch, entries)
        return render(
            request,
            BATCH_DETAIL,
            {"batch": batch, "entries": entries, "progress": batch.progress},
        )


class VerifyView(ImporterPermissionMixin, View):
    """Weryfikacja typu publikacji i duplikatów."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        if _is_htmx_partial(request):
            return _render_verify_step(request, session)
        return _render_verify_full(request, session)

    def post(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        form = VerifyForm(request.POST, ukryty_jezyk=session.ukryty_jezyk)

        if not form.is_valid():
            # Formularz jest w kroku „Klasyfikacja” — tam pokazujemy błędy.
            return _render_klasyfikacja_step(request, session, form=form)

        rodzaj = form.cleaned_data["rodzaj_rekordu"]
        session.rodzaj_rekordu = rodzaj
        # back-compat: downstream (dispatch tworzenia, punktacja, krok źródła)
        # nadal czyta boolean; wyliczamy go z radia.
        session.jest_wydawnictwem_zwartym = rodzaj == ImportSession.RodzajRekordu.ZWARTE
        # Rok wpisany/poprawiony przez operatora → jedyne źródło prawdy o roku.
        # Ustawiamy go tu (najwcześniejszy edytowalny krok), żeby działały
        # kroki zależne od roku: dopasowanie dyscyplin autorów, punktacja
        # źródła, sugestia punktów, tworzenie rekordu.
        session.normalized_data["year"] = form.cleaned_data["rok"]
        session.status = ImportSession.Status.VERIFIED
        session.modified_by = request.user

        if rodzaj == ImportSession.RodzajRekordu.PATENT:
            self._apply_patent_fields(session, form)
            session.save()
            # Patent pomija krok Source (brak źródła/wydawcy) → prosto Autorzy.
            return _render_authors_step(request, session)

        session.charakter_formalny = form.cleaned_data["charakter_formalny"]
        session.typ_kbn = form.cleaned_data["typ_kbn"]
        session.jezyk = form.cleaned_data["jezyk"]
        session.save()

        return _render_source_step(request, session)

    @staticmethod
    def _apply_patent_fields(session, form):
        """Zapisz pola patentowe do ``normalized_data`` i wyczyść stale stan
        nie-patentowy (scenariusz toggle CIAGLE/ZWARTE → PATENT).

        Wszystkie klucze patentowe są zapisywane bezwarunkowo (nawet jako
        ``None``), żeby prefill kroku Verify odróżnił „operator wyczyścił pole"
        (klucz obecny = None) od „pierwsze wejście" (klucz nieobecny → dozwolony
        best-effort z BibTeX).
        """
        cd = form.cleaned_data
        # Patent hardkoduje charakter_formalny/jezyk i nie ma typ_kbn — wyzeruj
        # ewentualne wartości sesyjne (żeby _create_publication nie zbudował
        # z nich common_fields trujących Patent.objects.create()).
        session.charakter_formalny = None
        session.typ_kbn = None
        session.jezyk = None
        # Wyczyść pola źródła/PBN — stale wartości (toggle po kroku Source/PBN)
        # inaczej: uzupelnij_punktacje_z_zrodla wlałaby punktację czasopisma do
        # patentu, a stale pbn_mongo_id → _link_pbn_uid ustawiłby pole pbn_uid,
        # którego Patent NIE MA (create task by się wywalił).
        session.zrodlo = None
        session.wydawca = None
        session.wydawnictwo_nadrzedne = None
        session.wydawnictwo_nadrzedne_w_pbn = None
        session.matched_data.pop("pbn_mongo_id", None)
        session.matched_data.pop("wydawca_opis", None)
        # Punkty policzone na ścieżce czasopisma nie dotyczą patentu (brak
        # źródła) — wyczyść, żeby krok Punktacja patentu nie prefillował ich.
        session.matched_data.pop("punkty_kbn", None)

        nd = session.normalized_data
        nd["patent_number"] = cd.get("numer_zgloszenia") or None
        nd["filing_date"] = _date_to_iso(cd.get("data_zgloszenia"))
        nd["patent_grant_number"] = cd.get("numer_prawa_wylacznego") or None
        nd["grant_date"] = _date_to_iso(cd.get("data_decyzji"))
        nd["patent_holder"] = cd.get("uprawniony") or None
        rodzaj_prawa = cd.get("rodzaj_prawa")
        nd["rodzaj_prawa_id"] = rodzaj_prawa.pk if rodzaj_prawa else None
        nd["wdrozenie"] = cd.get("wdrozenie")
        wydzial = cd.get("wydzial")
        nd["wydzial_id"] = wydzial.pk if wydzial else None


class KlasyfikacjaView(ImporterPermissionMixin, View):
    """Formularz rodzaju rekordu, roku, charakteru, typu MNiSW i języka.

    Krok po „Danych pracy” (``verify``). Zapis idzie przez ``VerifyView.post``
    (formularz wysyła się na adres ``verify``)."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        if _is_htmx_partial(request):
            return _render_klasyfikacja_step(request, session)
        return _render_klasyfikacja_full(request, session)


class SourceView(ImporterPermissionMixin, View):
    """Dopasowanie źródła (czasopisma/wydawcy)."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        guard = _patent_guard(request, session)
        if guard is not None:
            return guard
        if _is_htmx_partial(request):
            return _render_source_step(request, session)
        from .steps import _render_source_full

        return _render_source_full(request, session)

    def post(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        guard = _patent_guard(request, session)
        if guard is not None:
            return guard
        form = SourceForm(request.POST)

        if not form.is_valid():
            return _render_source_step(request, session, form=form)

        if session.jest_wydawnictwem_zwartym:
            wydawca = form.cleaned_data.get("wydawca")
            wydawca_opis = form.cleaned_data.get("wydawca_opis", "")
            if not wydawca and not wydawca_opis.strip():
                form.add_error(
                    "wydawca",
                    _("Podaj wydawcę lub wpisz szczegóły wydawcy."),
                )
                return _render_source_step(request, session, form=form)

            # Rozdział wymaga wydawnictwa nadrzędnego
            if _is_chapter(session):
                wn = form.cleaned_data.get("wydawnictwo_nadrzedne")
                wn_pbn = form.cleaned_data.get("wydawnictwo_nadrzedne_w_pbn")
                if not wn and not wn_pbn:
                    form.add_error(
                        "wydawnictwo_nadrzedne",
                        _("Dla rozdziału wymagane jest wydawnictwo nadrzędne."),
                    )
                    return _render_source_step(request, session, form=form)
                if wn and wn_pbn:
                    form.add_error(
                        "wydawnictwo_nadrzedne",
                        _(
                            "Podaj tylko jedno: wydawnictwo"
                            " nadrzędne lub wydawnictwo"
                            " nadrzędne w PBN."
                        ),
                    )
                    return _render_source_step(request, session, form=form)
        else:
            if not form.cleaned_data.get("zrodlo"):
                form.add_error(
                    "zrodlo",
                    _("Źródło jest wymagane dla wydawnictwa ciągłego."),
                )
                return _render_source_step(request, session, form=form)

        session.zrodlo = form.cleaned_data["zrodlo"]
        session.wydawca = form.cleaned_data["wydawca"]
        session.matched_data["wydawca_opis"] = form.cleaned_data.get("wydawca_opis", "")
        session.wydawnictwo_nadrzedne = form.cleaned_data.get("wydawnictwo_nadrzedne")
        session.wydawnictwo_nadrzedne_w_pbn = form.cleaned_data.get(
            "wydawnictwo_nadrzedne_w_pbn"
        )
        session.status = ImportSession.Status.SOURCE_MATCHED
        session.modified_by = request.user
        session.save()

        return _render_authors_step(request, session)


class AuthorsView(ImporterPermissionMixin, View):
    """Lista autorów z paginacją."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        if _is_htmx_partial(request):
            return _render_authors_step(request, session)
        from .steps import _render_authors_full

        return _render_authors_full(request, session)


class AuthorCandidatesModalView(ImporterPermissionMixin, View):
    """Zwraca HTML partial z listą kandydatów dla ImportedAuthor.

    Używane w modalu edycji żeby pokazać użytkownikowi listę autorów
    BPP pasujących do importowanego — z metadanymi (pewnosc, powod,
    publikacji_count, ORCID, jednostka) i klikalnym wyborem.
    """

    def get(self, request, session_id, author_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        imported_author = get_object_or_404(
            ImportedAuthor, pk=author_id, session=session
        )
        candidates = imported_author.candidates.select_related(
            "autor", "autor__aktualna_jednostka"
        ).order_by("-pewnosc", "-publikacji_count")
        return render(
            request,
            "importer_publikacji/partials/modal_candidates.html",
            {
                "session": session,
                "author": imported_author,
                "candidates": candidates,
            },
        )


class AuthorInfoView(ImporterPermissionMixin, View):
    """Zwraca JSON z metadanymi autora BPP (pk, slug, orcid, pbn_uid_id,
    pbn_url) — używane w modalu edycji do aktualizacji linków do admina/BPP/
    PBN/ORCID po zmianie wybranego autora w select2.

    ``pbn_url`` składa BACKEND (``Autor.link_do_pbn`` z uczelnią z requestu).
    Wcześniej adres sklejał JavaScript z wpisanego na sztywno
    ``https://pbn.nauka.gov.pl/core/#/person/view/``, więc w instalacji
    multi-hosted link prowadził do cudzego (publicznego) PBN. Pusty string,
    gdy autor nie ma PBN UID albo uczelni nie da się ustalić.

    Parameter ``author_id`` to PK ``Autor`` (nie ``ImportedAuthor``).
    """

    def get(self, request, session_id, author_id):
        self.get_scoped_or_404(ImportSession, pk=session_id)
        from bpp.models import Autor, Uczelnia

        autor = get_object_or_404(Autor, pk=author_id)
        uczelnia = Uczelnia.objects.get_for_request(request)
        return JsonResponse(
            {
                "pk": autor.pk,
                "slug": autor.slug,
                "display": str(autor),
                "orcid": autor.orcid or "",
                "pbn_uid_id": autor.pbn_uid_id or "",
                "pbn_url": autor.link_do_pbn(uczelnia=uczelnia) or "",
            }
        )


class AuthorMatchView(ImporterPermissionMixin, View):
    """Aktualizacja dopasowania pojedynczego autora."""

    def _wolno_wybrac(self, request, imported_author, wybrany) -> bool:
        """FD#512: autor z innym PBN UID tylko z jawną zgodą redaktora."""
        if not inny_pbn_uid(imported_author, wybrany) or jest_zgoda(
            imported_author, wybrany
        ):
            return True
        if request.POST.get("inny_pbn_uid") != "1":
            return False
        zapisz_zgode(imported_author, wybrany, request.user)
        return True

    def _odmow(self, request, session, imported_author, wybrany):
        """Inny PBN UID to inna osoba — bez zgody nic nie zapisuj."""
        imported_author.refresh_from_db()
        return render(
            request,
            "importer_publikacji/partials/author_row.html",
            {
                "session": session,
                "author": imported_author,
                "row_error": _(
                    "Nie zapisano: %(autor)s ma w BPP inny PBN UID "
                    "(%(pbn_uid_bpp)s) niż osoba w danych pracy "
                    "(%(pbn_uid_pracy)s). Zaznacz w „Edytuj” "
                    "„Tak, wybieram osobę z innym PBN UID”."
                )
                % {
                    "autor": wybrany,
                    "pbn_uid_bpp": wybrany.pbn_uid_id,
                    "pbn_uid_pracy": imported_author.pbn_uid,
                },
            },
        )

    def _uzupelnij_jednostke_i_dyscypline(self, request, session, imported_author):
        if imported_author.matched_dyscyplina:
            imported_author.dyscyplina_source = ImportedAuthor.DyscyplinaSource.MANUAL

        if not imported_author.matched_jednostka:
            imported_author.matched_jednostka = ostatnia_jednostka(
                request,
                imported_author.matched_autor,
            )
        if not imported_author.matched_dyscyplina:
            year = session.normalized_data.get("year")
            if year:
                dyscyplina = ostatnia_dyscyplina(
                    request,
                    imported_author.matched_autor,
                    year,
                )
                imported_author.matched_dyscyplina = dyscyplina
                if dyscyplina:
                    imported_author.dyscyplina_source = (
                        ImportedAuthor.DyscyplinaSource.AUTO_JEDYNA
                    )

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        imported_author = get_object_or_404(
            ImportedAuthor,
            pk=author_id,
            session=session,
        )

        form = AuthorMatchForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                "importer_publikacji/partials/author_row.html",
                {
                    "session": session,
                    "author": imported_author,
                },
            )

        # "Zapisany jako" jest niezależne od stanu dopasowania —
        # user może chcieć ustawić zapis nawet dla niedopasowanego autora.
        zj = (form.cleaned_data.get("zapisany_jako") or "").strip()
        if zj:
            imported_author.zapisany_jako = zj

        # Typ autora (autor/redaktor) — również niezależny od dopasowania.
        typ = form.cleaned_data.get("typ")
        if typ is not None:
            imported_author.typ_ogolny = typ

        wybrany = form.cleaned_data.get("autor")
        if not self._wolno_wybrac(request, imported_author, wybrany):
            return self._odmow(request, session, imported_author, wybrany)

        if form.cleaned_data.get("autor"):
            imported_author.matched_autor = form.cleaned_data["autor"]
            imported_author.match_status = ImportedAuthor.MatchStatus.MANUAL
            imported_author.matched_jednostka = form.cleaned_data.get("jednostka")
            imported_author.matched_dyscyplina = form.cleaned_data.get("dyscyplina")

            self._uzupelnij_jednostke_i_dyscypline(request, session, imported_author)
        else:
            imported_author.match_status = ImportedAuthor.MatchStatus.UNMATCHED
            imported_author.matched_autor = None
            imported_author.matched_jednostka = None
            imported_author.matched_dyscyplina = None
            imported_author.dyscyplina_source = ""

        imported_author.save()

        return render(
            request,
            "importer_publikacji/partials/author_row.html",
            {
                "session": session,
                "author": imported_author,
            },
        )


class AuthorDeleteView(ImporterPermissionMixin, View):
    """Usuń pojedynczy wiersz importowanego autora z sesji.

    Freshdesk #332: gdy dostawca (CrossRef / DOI) zwrócił błędny lub
    pusty wpis autora, operator musi móc go usunąć, żeby import mógł
    przebiec bez niego. Usuwamy rekord ``ImportedAuthor`` — kolejne kroki
    odpytują ``session.authors``, więc usunięcie jest trwałe i wiersz nie
    trafi do tworzonego rekordu publikacji. Pozostała luka w polu
    ``order`` nie szkodzi — służy ono tylko do sortowania.
    """

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        imported_author = get_object_or_404(
            ImportedAuthor,
            pk=author_id,
            session=session,
        )
        imported_author.delete()

        # Przerysuj cały krok autorów — statystyki (liczniki dopasowań,
        # niedopasowanych) i przyciski nawigacji muszą się odświeżyć po
        # usunięciu wiersza, więc nie wystarczy zwrócić samego wiersza.
        return _render_authors_step(request, session)


class AuthorCreateNewView(ImporterPermissionMixin, View):
    """Utwórz NOWEGO autora dla pojedynczego wiersza ("Edytuj" → "Utwórz
    nowego autora").

    Pozwala rozwiązać niedopasowany wiersz bezpośrednio z modala edycji,
    bez wracania do zbiorczego żółtego przycisku na górze listy. Tworzy
    (lub dopasowuje po ORCID) rekord ``Autor`` z danych dostawcy
    i przypisuje go do obcej jednostki — reużywa ``_create_single_author``,
    czyli ten sam rdzeń co masowy ``CreateUnmatchedAuthorsView``.

    Opcjonalne pola POST ``nazwisko`` / ``imiona`` / ``zapisany_jako``
    pozwalają skorygować dane przed utworzeniem (np. literówka w danych
    dostawcy). Puste pola → użycie wartości z ``ImportedAuthor``.
    """

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        imported_author = get_object_or_404(
            ImportedAuthor,
            pk=author_id,
            session=session,
        )

        uczelnia = Uczelnia.objects.get_for_request(request)
        obca = uczelnia.obca_jednostka if uczelnia else None
        if not obca:
            return render(
                request,
                "importer_publikacji/partials/author_row.html",
                {
                    "session": session,
                    "author": imported_author,
                    "row_error": _(
                        "Brak skonfigurowanej obcej jednostki w "
                        "ustawieniach uczelni. Skontaktuj się z "
                        "administratorem."
                    ),
                },
            )

        # Korekta danych przed utworzeniem (opcjonalna).
        # Przycięte do długości pól ``ImportedAuthor`` — dłuższy tekst
        # z formularza kończył się błędem bazy (500).
        nazwisko = (request.POST.get("nazwisko") or "").strip()[:255]
        imiona = (request.POST.get("imiona") or "").strip()[:255]
        zapisany_jako = (request.POST.get("zapisany_jako") or "").strip()[:512]
        if nazwisko:
            imported_author.family_name = nazwisko
        if imiona:
            imported_author.given_name = imiona
        if zapisany_jako:
            imported_author.zapisany_jako = zapisany_jako

        dociagnij_osoby_pbn(session, [imported_author])
        utworzony = _create_single_author(imported_author, obca, request.user)

        return render(
            request,
            "importer_publikacji/partials/author_row.html",
            {
                "session": session,
                "author": imported_author,
                # ORCID zajęty przez autora z innym PBN UID — nic nie powstało.
                "row_error": "" if utworzony else imported_author.pbn_uwagi,
            },
        )


class AuthorsConfirmView(ImporterPermissionMixin, View):
    """Potwierdź wszystkie dopasowania autorów."""

    def post(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )

        unmatched = session.authors.filter(
            matched_autor=None,
        ).count()
        if unmatched:
            error = ngettext(
                "Nie można przejść dalej — pozostał %(liczba)s "
                "niedopasowany autor. Dopasuj go ręcznie "
                "lub utwórz jako nowego autora w systemie.",
                "Nie można przejść dalej — pozostało %(liczba)s "
                "niedopasowanych autorów. Dopasuj ich ręcznie "
                "lub utwórz jako nowych autorów w systemie.",
                unmatched,
            ) % {"liczba": unmatched}
            return _render_authors_step(request, session, error=error)

        problemy = wiersze_bez_zgody(session)
        if problemy:
            return _render_authors_step(
                request, session, error=komunikat_innego_pbn_uid(problemy)
            )

        # BPP-3V: ta sama osoba na kilku pozycjach z tym samym typem — rekord
        # przyjmuje ją tylko raz, więc tworzenie pracy by się wywróciło.
        from .publikacja import komunikat_zdublowanych_autorow, zdublowani_autorzy

        zdublowani = zdublowani_autorzy(session)
        if zdublowani:
            return _render_authors_step(
                request, session, error=komunikat_zdublowanych_autorow(zdublowani)
            )

        # FD#517: sesja dodająca autorów do istniejącego rekordu kończy się
        # tutaj — nie przechodzi do punktacji ani tworzenia rekordu.
        from ..wzbogacanie import dodawanie_autorow

        if dodawanie_autorow.jest_sesja_wzbogacania(session):
            return dodawanie_autorow.potwierdz(request, session, _render_authors_step)

        session.status = ImportSession.Status.AUTHORS_MATCHED
        session.modified_by = request.user
        session.save()

        return _render_punktacja_step(request, session)


class PunktacjaView(ImporterPermissionMixin, View):
    """Krok sugerowania punktacji ministerialnej."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        if _is_htmx_partial(request):
            return _render_punktacja_step(request, session)
        from .steps import _render_punktacja_full

        return _render_punktacja_full(request, session)

    def post(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        form = PunktacjaForm(request.POST)
        if not form.is_valid():
            return _render_punktacja_step(request, session, form=form)

        punkty = form.cleaned_data.get("punkty_kbn")
        session.matched_data["punkty_kbn"] = "" if punkty is None else str(punkty)
        session.status = ImportSession.Status.PUNKTACJA
        session.modified_by = request.user
        session.save()

        # Odpowiednik w PBN wybiera się w kroku 2 — stąd prosto do przeglądu.
        return _render_review_step(request, session)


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
        from .steps import _render_zrodla_full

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
    from ..zrodla import po_zmianie_odpowiednika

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
        from .pbn_search import _select_pbn_equivalent, wyluskaj_pbn_uid
        from .steps import _render_zrodla_step as _render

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
            from ..pbn_siec import pbn_uid_lub_none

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

        from .pbn_search import _clear_pbn_equivalent

        poprzedni = session.matched_data.get("pbn_mongo_id")
        _clear_pbn_equivalent(session)
        wymaga_autorow = _po_zmianie_odpowiednika(request, session, poprzedni)
        if wymaga_autorow is not None:
            return wymaga_autorow
        return _render_zrodla_step(request, session)


class CreateUnmatchedAuthorsView(ImporterPermissionMixin, View):
    """Utwórz rekordy Autor dla niedopasowanych."""

    def post(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        uczelnia = Uczelnia.objects.get_for_request(request)
        obca = uczelnia.obca_jednostka if uczelnia else None

        if not obca:
            return _render_authors_step(
                request,
                session,
                error=_(
                    "Brak skonfigurowanej obcej jednostki w "
                    "ustawieniach uczelni. Skontaktuj się z "
                    "administratorem."
                ),
            )

        dociagnij_osoby_pbn(
            session,
            session.authors.filter(match_status=ImportedAuthor.MatchStatus.UNMATCHED),
        )
        _create_unmatched_authors(session, obca, request.user)
        return _render_authors_step(request, session)


class AuthorSetOrcidView(ImporterPermissionMixin, View):
    """Ustaw ORCID pojedynczemu autorowi w BPP."""

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        imported = get_object_or_404(
            ImportedAuthor.objects.select_related("matched_autor"),
            pk=author_id,
            session=session,
        )

        if not mozna_ustawic_orcid(imported):
            return HttpResponseBadRequest(
                _("Warunki ustawienia ORCID nie są spełnione.")
            )

        _ustaw_orcid_autora(imported, request.user)

        return render(
            request,
            "importer_publikacji/partials/author_row.html",
            {"session": session, "author": imported},
        )


class AuthorSetPbnUidView(ImporterPermissionMixin, View):
    """Ustaw autorowi BPP odpowiednik w PBN z wiersza importu (FD#512)."""

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        imported = get_object_or_404(
            ImportedAuthor.objects.select_related("matched_autor"),
            pk=author_id,
            session=session,
        )
        if (
            not imported.pbn_uid
            or not imported.matched_autor
            or imported.matched_autor.pbn_uid_id
        ):
            return HttpResponseBadRequest(
                _("Warunki ustawienia PBN UID nie są spełnione.")
            )

        dociagnij_osoby_pbn(session, [imported])
        kontekst = {"session": session, "author": imported}
        blad = _ustaw_pbn_uid_autora(imported, request.user)
        if blad:
            kontekst["row_error"] = blad
        return render(request, "importer_publikacji/partials/author_row.html", kontekst)


class AuthorUsePbnPersonView(ImporterPermissionMixin, View):
    """Przyjmij podpowiedzianą osobę z PBN jako autora z wiersza (FD#512)."""

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        with transaction.atomic():
            # Blokada wiersza: dwa kliknięcia naraz nie zgubią pierwotnego zapisu.
            imported = get_object_or_404(
                ImportedAuthor.objects.select_for_update(),
                pk=author_id,
                session=session,
            )
            przyjeto = przyjmij_osobe_z_pbn(
                session, imported, request.POST.get("pbn_uid")
            )
        kontekst = {"session": session, "author": imported}
        if not przyjeto:
            kontekst["row_error"] = _(
                "Ta podpowiedź jest już nieaktualna — odśwież listę autorów."
            )
        return render(request, "importer_publikacji/partials/author_row.html", kontekst)


class AuthorsSetOrcidsView(ImporterPermissionMixin, View):
    """Ustaw ORCIDy grupowo autorom w BPP."""

    def post(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        settable = _orcid_settable_qs(session)
        for imported in settable.select_related("matched_autor", "session"):
            _ustaw_orcid_autora(imported, request.user)

        return _render_authors_step(request, session)


class ReviewView(ImporterPermissionMixin, View):
    """Przegląd końcowy przed utworzeniem rekordu."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        if _is_htmx_partial(request):
            return _render_review_step(request, session)
        from .steps import _render_review_full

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

        from ..dyscypliny import (
            autorzy_z_niezgodna_dyscyplina,
            waliduj_dopisywanie_dyscyplin,
            waliduj_dyscypliny_autorow_spoza_uczelni,
        )
        from .publikacja import (
            waliduj_afiliacje_sesji,
            waliduj_zdublowanych_autorow_sesji,
        )
        from .steps import _render_review_full, _render_review_step

        try:
            # BPP-3V: lista mogła się zmienić po kroku „Autorzy”.
            waliduj_zdublowanych_autorow_sesji(session)
            waliduj_afiliacje_sesji(session)
            waliduj_pbn_uid_sesji(session)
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

        from .steps import pokazac_utworz_i_pbn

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
        from ..zgloszenia import url_powrotu_do_zgloszen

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
