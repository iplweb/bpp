"""Lista sesji importu i strona startowa kreatora (kafelki dostawców)."""

from django.http import QueryDict
from django.shortcuts import render
from django.urls import reverse
from django.views import View

from ...forms import FetchForm
from ...permissions import ImporterPermissionMixin
from ...providers import get_providers_metadata
from ..helpers import (
    SESSIONS_PARTIAL,
    SESSIONS_SAVED_VIEW_KEY,
    STEP_FETCH,
    STEP_LANDING,
    _fetch_context,
    _is_htmx_partial,
    _landing_context,
    _render_full_page,
    _sessions_filters_description,
    _sessions_list_context,
    _with_breadcrumbs_oob,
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
