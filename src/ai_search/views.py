import logging
import uuid
from decimal import Decimal
from functools import partial
from urllib.parse import urlencode

import rollbar
from django.contrib import messages
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.generic import FormView

from ai_search import (
    backends,
    budget,
    config,
    dokumentacja,
    funkcje,
    fx,
    pricing,
    translator,
    ustawienia,
    wskazowki,
    zglaszanie,
)
from ai_search.forms import MAKS_PYTANIE, PRZYKLADY, AISearchForm
from ai_search.informacja import informacja
from ai_search.models import AISearchQuery
from ai_search.postep import Postep, nazwa_kanalu
from bpp.models import Uczelnia
from bpp.views.zapytanie import (
    SESJA_ZAPYTANIE_AI,
    WprowadzanieDanychOrSuperuserMixin,
    user_can_use_query_editor,
)

logger = logging.getLogger(__name__)

#: ``AISearchQuery.funkcja`` odpowiedzi, która jest wskazówką, a nie stroną BPP.
WSKAZOWKA = "wskazowka"


class AIView(WprowadzanieDanychOrSuperuserMixin, FormView):
    """Wspólne dla formularza i czatu: dostęp, ustawienia AI uczelni,
    instrukcja włączenia i dziennik kosztów."""

    raise_exception = False  # niezalogowany -> formularz logowania
    #: Pole ``Ustawienia``, którym uczelnia wyłącza tę stronę.
    funkcja = "wyszukiwanie"

    def dispatch(self, request, *args, **kwargs):
        with ustawienia.dla_uczelni(Uczelnia.objects.get_for_request(request)):
            if user_can_use_query_editor(request.user) and not getattr(
                ustawienia.biezace(), self.funkcja
            ):
                raise Http404("Uczelnia wyłączyła tę funkcję.")
            return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        if not config.is_configured():
            return self._render_instrukcje()
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        if not config.is_configured():
            return self._render_instrukcje()
        return super().post(request, *args, **kwargs)

    def _render_instrukcje(self):
        """Ekran instrukcji konfiguracji zamiast formularza, gdy AI nie jest
        skonfigurowane. Dostęp (login + staff/superuser) jest już wymuszony
        przez ``WprowadzanieDanychOrSuperuserMixin`` w ``dispatch()``, więc
        użytkownicy niezalogowani i bez uprawnień tu nie trafiają (dostają
        odpowiednio redirect na logowanie / 403) — instrukcję widzi tylko
        personel mogący korzystać z edytora zapytań."""
        return render(
            self.request,
            "ai_search/nieskonfigurowane.html",
            {"state": config.configuration_state()},
        )

    def _log(self, result, pytanie):
        rate = cost_usd = Decimal("0")
        if not pricing.is_free():
            rate = fx.usd_to_pln_rate()
            cost_usd = pricing.cost_usd_from_usage(
                result.usage, pricing.active_prices(), timezone.localdate()
            )
        biezace = ustawienia.biezace()
        return AISearchQuery.objects.create(
            uczelnia_id=biezace.uczelnia_id,
            dostawca=backends.active_backend_name(),
            wlasny_klucz=biezace.wlasny_klucz,
            odpowiedzi=result.odpowiedzi,
            user=self.request.user if self.request.user.is_authenticated else None,
            model=backends.active_model(),
            pytanie=pytanie,
            wygenerowany_query=result.query or "",
            funkcja=(
                result.funkcja.nazwa
                if result.funkcja
                else WSKAZOWKA
                if result.wskazowka
                else ""
            ),
            parametry_funkcji=(
                result.funkcja.model_dump(exclude={"nazwa"})
                if result.funkcja
                else result.wskazowka.jako_dane()
                if result.wskazowka
                else {}
            ),
            wybrany_model_danych=result.model,
            input_tokens=result.usage.get("input_tokens", 0),
            output_tokens=result.usage.get("output_tokens", 0),
            cache_read_tokens=result.usage.get("cache_read_tokens", 0),
            cache_write_tokens=result.usage.get("cache_write_tokens", 0),
            cost_usd=cost_usd,
            fx_rate=rate,
            cost_pln=(cost_usd * rate).quantize(Decimal("0.0001")),
            success=bool(result.query or result.wskazowka),
            error=result.error,
            retried=result.retried,
        )


class ZapytanieAIView(AIView):
    """Formularz „zapytaj po polsku" — tłumaczy pytanie na DjangoQL przez
    LLM i przekierowuje do istniejącego edytora zapytań z gotowym DSL-em albo
    otwiera gotową stronę BPP (``ai_search.funkcje``), np. ranking autorów."""

    template_name = "ai_search/zapytanie_ai.html"
    form_class = AISearchForm

    def get_context_data(self, **kwargs):
        strona = uuid.uuid4()
        return super().get_context_data(
            strona=strona,
            extraChannels=[nazwa_kanalu(self.request.user, strona)],
            informacja=informacja(),
            przyklady=PRZYKLADY,
            pytania_do_oceny=zglaszanie.wlaczone(),
            **kwargs,
        )

    def get_initial(self):
        """Kliknięty przykład (``?pytanie=…``) wypełnia formularz.
        Nie wysyła go: zapytanie do modelu kosztuje."""
        initial = super().get_initial()
        if pytanie := self.request.GET.get("pytanie", "")[:MAKS_PYTANIE]:
            initial["pytanie"] = pytanie
        return initial

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        if form.initial.get("pytanie"):
            # Przeglądarka przewinie stronę do wypełnionego pola.
            form.fields["pytanie"].widget.attrs["autofocus"] = True
        return form

    def form_valid(self, form):
        pytanie = form.cleaned_data["pytanie"].strip()
        self.postep = Postep.z_zadania(self.request)
        if pricing.is_free():
            return self._zapytaj(form, pytanie, platny=False)
        try:
            with budget.jedno_pytanie_naraz(self.request.user):
                return self._zapytaj(form, pytanie, platny=True)
        except budget.InnePytanieTrwa as exc:
            return self.render_to_response(
                self.get_context_data(form=form, blad=str(exc))
            )

    def _zapytaj(self, form, pytanie, platny):
        if platny:
            status = budget.check_budget(self.request.user)
            if not status.ok:
                # Instrukcje z dokumentacji nie kosztują: zostają mimo limitu.
                return self._odmowa(form, status.reason, pytanie)

        try:
            result = translator.translate(
                pytanie,
                budget_check=(
                    partial(budget.check_budget, self.request.user) if platny else None
                ),
                postep=self.postep,
                uczelnia=Uczelnia.objects.get_for_request(self.request),
            )
        except Exception as exc:  # błędy SDK/sieci — log + generyczny komunikat
            rollbar.report_exc_info()
            logger.exception("Błąd tłumaczenia AI")
            result = getattr(exc, "result", None) or translator.TranslationResult()
            result.query = None
            # Sam rodzaj błędu: treść błędu dostawcy bywa z fragmentem klucza.
            result.error = f"Awaria usługi AI: {exc}"
            self._log(result, pytanie)
            return self.render_to_response(
                self.get_context_data(
                    form=form,
                    blad=_(
                        "Usługa AI jest chwilowo niedostępna. Spróbuj "
                        "później lub użyj „szukaj zapytaniem”."
                    ),
                )
            )

        wpis = self._log(result, pytanie)

        if result.budget_blocked:
            # Budżet wyczerpał się W TRAKCIE bounded-retry, po co najmniej
            # jednej płatnej próbie — w odróżnieniu od pre-checku wyżej
            # (tam: brak wywołania, brak logu), tu koszt już poniesiony
            # jest zalogowany przez self._log() powyżej.
            return self.render_to_response(
                self.get_context_data(form=form, blad=result.error)
            )

        if result.query:
            self.request.session[SESJA_ZAPYTANIE_AI] = {
                "model": result.model,
                "query": result.query,
            }
            params = urlencode({"model": result.model, "query": result.query})
            return self._przejdz(f"{reverse('bpp:zapytanie')}?{params}")

        if result.funkcja is not None:
            return self._otworz_funkcje(form, result.funkcja, wpis)

        if result.wskazowka is not None:
            return self.render_to_response(
                self.get_context_data(
                    form=form,
                    wskazowka=wskazowki.do_pokazania(
                        result.wskazowka.jako_dane(), self.request
                    ),
                )
            )

        zglaszanie.zglos_brak_odpowiedzi(self.request, wpis)
        return self._odmowa(
            form, result.error or _("Nie udało się przetłumaczyć pytania."), pytanie
        )

    def _odmowa(self, form, blad, pytanie):
        """Komunikat i, jeśli coś pasuje, linki do dokumentacji (bez modelu)."""
        return self.render_to_response(
            self.get_context_data(
                form=form, blad=blad, podpowiedzi=dokumentacja.podpowiedzi(pytanie)
            )
        )

    def _przejdz(self, adres):
        """Przekierowanie. Skrypt pokazujący postęp dostaje sam adres i otwiera
        go sam — inaczej strona z wynikami wczytałaby się dwa razy."""
        self.postep.etap("otwieranie")
        if self.postep.ze_skryptu:
            return JsonResponse({"adres": adres})
        return HttpResponseRedirect(adres)

    def _otworz_funkcje(self, form, parametry, wpis):
        """Wpis w dzienniku już jest (koszt poniesiony); tu dopisujemy wynik."""
        cel = funkcje.otworz(self.request, parametry)
        wpis.success = not cel.blad
        wpis.error = cel.blad or None
        wpis.save(update_fields=["success", "error"])
        if cel.adres:
            messages.info(self.request, cel.opis)
            return self._przejdz(cel.adres)
        if cel.blad:
            zglaszanie.zglos_brak_odpowiedzi(self.request, wpis)
        return self.render_to_response(
            self.get_context_data(form=form, blad=cel.blad, cel=cel)
        )
