"""Strona czatu z bazą (BETA). Logika rozmowy: ``ai_search.czat``."""

import logging
import uuid
from functools import partial

import rollbar
from django.db import transaction
from django.db.models.fields.json import KT
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.translation import gettext as _

from ai_search import (
    backends,
    budget,
    config,
    czat,
    dokumentacja,
    osoby,
    pricing,
    translator,
    zglaszanie,
)
from ai_search.forms import PRZYKLADY_CZATU, CzatForm
from ai_search.informacja import informacja
from ai_search.models import AkceptacjaCzatu, Rozmowa
from ai_search.postep import Postep, nazwa_kanalu
from ai_search.views import AIView
from bpp.models import Uczelnia
from bpp.views.zapytanie import SESJA_ZAPYTANIE_AI

logger = logging.getLogger(__name__)

#: Wartość przycisku „wszystkie te osoby”.
WSZYSCY = "wszyscy"
#: Tyle ostatnich rozmów jest na liście.
ILE_ROZMOW = 100
#: Zwiększ po istotnej zmianie ``_informacja.html``: każdy zaakceptuje ją ponownie.
WERSJA_INFORMACJI = 3


class CzatView(AIView):
    """Rozmowa pod własnym adresem, więc odświeżenie strony i powrót
    z wyników jej nie gubią. Bez JavaScriptu działa jak zwykły formularz."""

    template_name = "ai_search/czat.html"
    form_class = CzatForm
    funkcja = "czat"

    def dispatch(self, request, *args, **kwargs):
        self.uczelnia = Uczelnia.objects.get_for_request(request)
        self.rozmowa = None
        if "pk" in kwargs and request.user.is_authenticated:
            self.rozmowa = get_object_or_404(
                Rozmowa, pk=kwargs["pk"], user=request.user, uczelnia=self.uczelnia
            )
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        if config.is_configured() and (
            "informacja" in request.GET or not self._zaakceptowano()
        ):
            return self._pokaz_informacje()
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        if config.is_configured():
            if "akceptuje" in request.POST:
                AkceptacjaCzatu.objects.update_or_create(
                    user=request.user, defaults={"zakres": self._zakres()}
                )
                return HttpResponseRedirect(self._adres())
            if not self._zaakceptowano():
                # Np. administrator zmienił w tym czasie dostawcę AI.
                if Postep.z_zadania(request).ze_skryptu:
                    return JsonResponse({"przejdz": self._adres()})
                return HttpResponseRedirect(self._adres())
        return super().post(request, *args, **kwargs)

    @staticmethod
    def _zakres() -> str:
        """Co użytkownik akceptuje. Inny dostawca to inne miejsce wysyłki."""
        poza_ue = "poza-ue" if informacja().poza_ue else "ue-lub-wlasny"
        return f"{WERSJA_INFORMACJI}:{backends.active_backend_name()}:{poza_ue}"

    def _zaakceptowano(self) -> bool:
        return AkceptacjaCzatu.objects.filter(
            user=self.request.user, zakres=self._zakres()
        ).exists()

    def _pokaz_informacje(self):
        return render(
            self.request,
            "ai_search/czat_informacja.html",
            {
                "adres": self._adres(),
                "zaakceptowano": self._zaakceptowano(),
                "informacja": informacja(),
                "pytania_do_oceny": zglaszanie.wlaczone(),
            },
        )

    def _historia(self):
        """Własne rozmowy, od ostatnio używanej; tytułem jest pierwsze pytanie."""
        return (
            Rozmowa.objects.filter(user=self.request.user, uczelnia=self.uczelnia)
            .annotate(tytul=KT("tury__0__pytanie"))
            .only("pk", "zmieniona")[:ILE_ROZMOW]
        )

    def get_context_data(self, **kwargs):
        strona = uuid.uuid4()
        tury = self.rozmowa.tury if self.rozmowa else []
        return super().get_context_data(
            strona=strona,
            extraChannels=[nazwa_kanalu(self.request.user, strona)],
            tury=[
                czat.do_pokazania(t, self.uczelnia, nr, self.request)
                for nr, t in enumerate(tury)
            ],
            adres=self._adres(),
            adres_oceny=self._adres_oceny(),
            rozmowa=self.rozmowa,
            historia=self._historia(),
            przyklady=PRZYKLADY_CZATU,
            **kwargs,
        )

    def _adres(self) -> str:
        if self.rozmowa is None:
            return reverse("ai_search:czat")
        return reverse("ai_search:czat", args=[self.rozmowa.pk])

    def _adres_oceny(self) -> str:
        if self.rozmowa is None:
            return ""
        return reverse("ai_search:czat_ocena", args=[self.rozmowa.pk])

    def form_invalid(self, form):
        if Postep.z_zadania(self.request).ze_skryptu:
            bledy = [b for lista in form.errors.values() for b in lista]
            return JsonResponse({"blad": " ".join(bledy)}, status=400)
        return super().form_invalid(form)

    def form_valid(self, form):
        self.postep = Postep.z_zadania(self.request)
        if self.rozmowa is None:
            self.rozmowa = Rozmowa(user=self.request.user, uczelnia=self.uczelnia)

        tura = self._wybor_osoby(form.cleaned_data["osoba"]) or {
            "pytanie": form.cleaned_data["pytanie"],
            "tresc": form.cleaned_data["pytanie"],
        }
        if not tura["tresc"]:
            tura |= czat.blad(_("Tej osoby nie można już wybrać. Zapytaj jeszcze raz."))
        elif len(self.rozmowa.tury) >= czat.MAKS_TUR:
            tura |= czat.blad(_("Ta rozmowa jest już bardzo długa. Zacznij nową."))
        else:
            tura |= self._odpowiedz(tura["tresc"])
        self._zapisz(tura)
        return self._pokaz(tura)

    def _wybor_osoby(self, osoba: str) -> dict | None:
        """Kliknięta osoba z listy: ustala ją i wraca do wstrzymanego pytania."""
        if not osoba:
            return None
        czeka = self.rozmowa.czeka or {"kandydaci": [], "wiecej": True}
        if osoba == WSZYSCY and not czeka["wiecej"]:
            numery, opis = czeka["kandydaci"], _("Wszystkie te osoby")
        else:
            numery = [pk for pk in czeka["kandydaci"] if str(pk) == osoba]
            wybrane = osoby.do_pokazania(numery, self.uczelnia)
            opis = str(wybrane[0]) if wybrane else _("Wybrana osoba")
            numery = [a.pk for a in wybrane]
        if not numery:
            return {"pytanie": opis, "tresc": ""}
        self.rozmowa.ustalone[czeka["klucz"]] = {
            "nazwa": czeka["nazwa"],
            "numery": numery,
        }
        return {"pytanie": opis, "tresc": czeka["pytanie"]}

    def _odpowiedz(self, tresc: str) -> dict:
        """Pyta model i zamienia jego odpowiedź na turę rozmowy."""
        self.rozmowa.czeka = None
        if pricing.is_free():
            return self._zapytaj(tresc, platny=False)
        try:
            with budget.jedno_pytanie_naraz(self.request.user):
                return self._zapytaj(tresc, platny=True)
        except budget.InnePytanieTrwa as exc:
            return czat.blad(str(exc))

    def _zapytaj(self, tresc: str, platny: bool) -> dict:
        if platny:
            status = budget.check_budget(self.request.user)
            if not status.ok:
                # Instrukcje z dokumentacji nie kosztują: zostają mimo limitu.
                return czat.blad(status.reason) | {
                    "zrodla": dokumentacja.podpowiedzi(tresc)
                }

        kontekst = czat.Kontekst(self.rozmowa.tury, self.rozmowa.ustalone)
        try:
            result = translator.translate(
                kontekst.tresc(tresc),
                budget_check=(
                    partial(budget.check_budget, self.request.user) if platny else None
                ),
                postep=self.postep,
                uczelnia=self.uczelnia,
                czat=kontekst,
            )
        except Exception as exc:  # błędy SDK/sieci — log + ogólny komunikat
            rollbar.report_exc_info()
            logger.exception("Błąd czatu AI")
            result = getattr(exc, "result", None) or translator.TranslationResult()
            result.query = None
            # Sam rodzaj błędu: treść błędu dostawcy bywa z fragmentem klucza.
            result.error = f"Awaria usługi AI: {exc}"
            wpis = self._dziennik(result, tresc, udane=False)
            return czat.blad(
                _("Usługa AI jest chwilowo niedostępna. Spróbuj jeszcze raz później.")
            ) | czat.zuzycie(wpis)

        self.postep.etap("otwieranie")
        tura = czat.tura_z_wyniku(self.request, result, self.uczelnia)
        nieudana = tura["rodzaj"] in ("blad", "naduzycie")
        if nieudana:
            result.error = tura["tekst"]
        wpis = self._dziennik(result, tresc, udane=not nieudana)
        if tura["rodzaj"] == "naduzycie":
            self.rozmowa.oznaczona = True
            zglaszanie.zglos_naduzycie(self.request, self.rozmowa, wpis)
        if tura["rodzaj"] == "blad":
            tura["zrodla"] = dokumentacja.podpowiedzi(tresc)
            # Wyłączone zgłoszenia to ustawienie serwera, a nie pytanie bez
            # odpowiedzi.
            if not result.budget_blocked and not result.zgloszenie:
                zglaszanie.zglos_brak_odpowiedzi(self.request, wpis)
        if tura["rodzaj"] == "osoby":
            wybor = result.wybor_osoby
            self.rozmowa.czeka = {
                "pytanie": tresc,
                "klucz": wybor.klucz,
                "nazwa": wybor.nazwa,
                "kandydaci": wybor.kandydaci,
                "wiecej": wybor.wiecej,
            }
        if tura["rodzaj"] == "wynik":
            # Edytor zapytań zachęci do zachowania zapytania ułożonego przez AI.
            self.request.session[SESJA_ZAPYTANIE_AI] = {
                "model": tura["model"],
                "query": tura["query"],
            }
        return tura | czat.zuzycie(wpis)

    def _dziennik(self, result, tresc, udane):
        if self.rozmowa._state.adding:
            self.rozmowa.save()
        wpis = self._log(result, tresc)
        wpis.rozmowa = self.rozmowa
        # Dopytanie i wybór osoby też są udaną odpowiedzią.
        wpis.success = udane
        wpis.naduzycie = result.naduzycie
        wpis.save(update_fields=["rozmowa", "success", "naduzycie"])
        return wpis

    @transaction.atomic
    def _zapisz(self, tura):
        """Dopisuje turę. Model odpowiada długo, więc w tym czasie ta sama
        rozmowa w drugiej karcie mogła dostać swoją — nie gubimy jej."""
        if self.rozmowa._state.adding:
            self.rozmowa.save()
        self.rozmowa.tury = [
            *Rozmowa.objects.select_for_update().get(pk=self.rozmowa.pk).tury,
            tura,
        ]
        # Bez ``zgloszona``: mogła ją tymczasem ustawić ``OcenaView``.
        self.rozmowa.save(
            update_fields=["tury", "ustalone", "czeka", "oznaczona", "zmieniona"]
        )

    def _pokaz(self, tura):
        if not self.postep.ze_skryptu:
            return HttpResponseRedirect(self._adres() + "#koniec")
        html = render_to_string(
            "ai_search/_tura.html",
            {
                "tura": czat.do_pokazania(
                    tura, self.uczelnia, len(self.rozmowa.tury) - 1, self.request
                ),
                "adres": self._adres(),
                "adres_oceny": self._adres_oceny(),
                "ostatnia": True,
            },
            request=self.request,
        )
        historia = render_to_string(
            "ai_search/_historia.html",
            {"historia": self._historia(), "rozmowa": self.rozmowa},
            request=self.request,
        )
        return JsonResponse(
            {"adres": self._adres(), "html": html, "historia": historia}
        )
