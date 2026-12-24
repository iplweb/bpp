from braces.views import GroupRequiredMixin
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponseRedirect, QueryDict
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.functional import cached_property
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import DetailView, ListView, View
from liveops.views import CreateLiveOperationView, RestartView

from bpp.views.mixins import PrzekierujGdyPustaListaMixin
from import_polon.forms import NowyImportForm, WierszImportuPlikuPolonFilterForm
from import_polon.models import (
    DecyzjaSpozaPolon,
    ImportPlikuPolon,
    WierszImportuPlikuPolon,
)
from import_polon.zapis import zapisz_wybrane


class ZapiszDoBazyMixin(LoginRequiredMixin, DetailView):
    """Domknięcie dry-runa zapisem do bazy.

    Gdy import uruchomiono bez zapisu (``zapisz_zmiany_do_bazy=False``), ta akcja
    przestawia flagę na ``True`` i resetuje obiekt do ponownego uruchomienia —
    „taki reset, ALE tym razem modyfikuj bazę". GET pokazuje stronę
    potwierdzenia; dopiero POST modyfikuje bazę (prefetch/robot nie wywoła
    zapisu). ``on_restart()`` kasuje wiersze-dzieci, ``reset_liveops_state()``
    czyści stan operacji; ponowny ``enqueue()`` — tym razem z zapisem.

    Owner-scope własnym ``get_queryset`` (bez ``long_running`` — Faza 4 wymaga
    braku importów z tamtego pakietu). Bramka grupy dochodzi w podklasach
    (``GroupRequiredMixin`` przez ``BaseImportPlikuPolonMixin``).
    """

    template_name = "import_polon/potwierdz_zapis_do_bazy.html"

    def get_queryset(self):
        return self.model.objects.filter(owner=self.request.user)

    @transaction.atomic
    def post(self, *args, **kwargs):
        # select_for_update: blokuje wiersz na czas transakcji, więc dwa
        # równoległe POST-y nie przejdą obu przez guard i nie odpalą podwójnego
        # zapisu — drugi czeka, po commicie widzi już zapisz_zmiany_do_bazy=True.
        self.object = self.get_object(self.get_queryset().select_for_update())
        if self.object.blokada_ponownego_przebiegu:
            # Plik był zabezpieczony hasłem i został usunięty — ponowny przebieg
            # z zapisem nie ma czego czytać. Komunikat zamiast błędu.
            messages.error(self.request, self.object.komunikat_braku_pliku)
            return HttpResponseRedirect(self.object.get_absolute_url())
        # Guard: domknąć zapisem można tylko dry-run zakończony POMYŚLNIE —
        # użytkownik musiał zobaczyć podgląd. Odsiewa import w trakcie, zakończony
        # błędem oraz już zapisany do bazy (ochrona przed podwójnym zapisem).
        if self.object.finished_successfully and not self.object.zapisz_zmiany_do_bazy:
            self.object.zapisz_zmiany_do_bazy = True
            self.object.on_restart()  # kasuje wiersze-dzieci poprzedniego runu
            pola = self.object.reset_liveops_state()
            self.object.save(update_fields=["zapisz_zmiany_do_bazy", *pola])
            # ``enqueue()`` przy RUNNER="celery" woła .delay() BEZ on_commit —
            # w bloku atomic worker mógłby czytać stan sprzed commitu. Odraczamy
            # do on_commit, żeby ponowny przebieg widział flagę + wyczyszczony
            # stan już utrwalone w bazie.
            transaction.on_commit(self.object.enqueue)
        # Stary „.." (router URL) kasowany w tej fazie → 404. Kierujemy na
        # centralną stronę live liveops.
        return HttpResponseRedirect(self.object.get_absolute_url())


class BaseImportPlikuPolonMixin(GroupRequiredMixin):
    group_required = "wprowadzanie danych"
    model = ImportPlikuPolon


class PokazImporty(PrzekierujGdyPustaListaMixin, BaseImportPlikuPolonMixin, ListView):
    """Lista importów bieżącego użytkownika (owner-scoped, zawężona do uczelni).

    Dawniej ``long_running.LongRunningOperationsView``; teraz zwykły ListView.
    Strona live (postęp/wynik) jest osobno, pod centralnym ``liveops:live``
    (link przez ``object.get_absolute_url``).
    """

    url_gdy_pusta = "import_polon:utworz-import"

    max_previous_ops = 10

    def get_queryset(self):
        # Multi-hosted: importy pokazuj tylko na stronie uczelni, z której
        # zostały zaczęte (uczelnia z requestu: domena→Site→Uczelnia). Stare
        # importy (uczelnia=None, sprzed pola) pokazuj wszędzie — wstecz-kompat.
        # Gdy uczelni nie da się rozstrzygnąć (single-host bez domeny / pusta
        # baza) → brak zawężenia (zachowanie wsteczne).
        #
        # Kasowanie starych operacji (max_previous_ops) robimy PO zawężeniu,
        # per-uczelnia — inaczej wejście na stronę uczelni X kasowałoby stare
        # importy uczelni Y właściciela.
        from bpp.models import Uczelnia

        # select_related: szablon pokazuje badge uczelni przy KAŻDYM wierszu
        # tabeli, więc bez tego wychodzi N+1 (do max_previous_ops zapytań).
        qset = (
            self.model.objects.filter(owner=self.request.user)
            .select_related("uczelnia")
            .order_by("-created_on")
        )

        uczelnia = Uczelnia.objects.get_for_request(self.request)
        if uczelnia is not None:
            qset = qset.filter(Q(uczelnia=uczelnia) | Q(uczelnia__isnull=True))

        for elem in qset[self.max_previous_ops :]:
            # Z importem przepadłaby możliwość cofnięcia jego zmian.
            if not elem.ma_zmiany_do_cofniecia:
                elem.delete()

        return qset


class UtworzImportZHaslemMixin:
    """Wspólne dla formularzy importu z polem „Hasło do pliku”.

    * ``sensitive_post_parameters`` — hasło nie trafi do raportu błędu Django
      (e-mail do ADMINS, strona debug), gdyby żądanie skończyło się 500.
    * Gdy po zapisaniu odszyfrowanego pliku coś pójdzie nie tak (np.
      ``enqueue()`` przy niedostępnym brokerze), plik nie może zostać na
      serwerze — przebieg, który by go skasował, nigdy nie ruszy.
    """

    @method_decorator(sensitive_post_parameters("haslo_do_pliku"))
    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except Exception:
            # Sprzątamy i przekazujemy wyjątek dalej (zgłosi go Django).
            if form.instance.pk:
                form.instance.usun_plik_jesli_byl_zaszyfrowany()
            raise


class UtworzImportPlikuPolon(
    UtworzImportZHaslemMixin, BaseImportPlikuPolonMixin, CreateLiveOperationView
):
    form_class = NowyImportForm

    def form_valid(self, form):
        # Multi-hosted: przypnij import do uczelni z requestu (domena→Site→
        # Uczelnia). Zawęża późniejszą walidację ZATRUDNIENIE, dopasowanie
        # autora i raport niezmatchowanych do tej jednej uczelni. Gdy nie da
        # się rozstrzygnąć (single-host bez domeny / pusta baza) → None →
        # zachowanie wsteczne bez zawężenia. Owner + save + enqueue + redirect
        # na get_absolute_url robi bazowe CreateLiveOperationView.form_valid.
        from bpp.models import Uczelnia

        form.instance.uczelnia = Uczelnia.objects.get_for_request(self.request)
        return super().form_valid(form)


class _PkOwnerRestartMixin(GroupRequiredMixin, RestartView):
    """Gejtowany restart importu (POLON/absencji).

    URL restartu ma tylko ``pk`` (bez ``op_type``), więc nadpisujemy
    ``OpTypeObjectMixin.get_object`` i rozwiązujemy konkretny model wprost,
    owner-scoped.

    Bramka grupy (precedens #508 F4): liveops ``BaseLiveOperationMixin`` gejtuje
    tylko gdy ``LIVEOPS["REQUIRED_GROUP"]`` ustawione — w BPP NIE jest, więc
    tamta bramka to no-op. Dokładamy braces ``GroupRequiredMixin`` (konwencja
    projektu, jak reszta widoków importu). Restart z ``zapisz_zmiany_do_bazy=
    True`` PONOWNIE zapisuje do bazy (akcja destrukcyjna) — nie zostawiamy go
    owner-only.
    """

    model = ImportPlikuPolon
    group_required = "wprowadzanie danych"

    def get_object(self, queryset=None):
        return get_object_or_404(
            self.model, pk=self.kwargs["pk"], owner=self.request.user
        )

    def post(self, request, *args, **kwargs):
        operation = self.get_object()
        if operation.blokada_ponownego_przebiegu:
            # Bez pliku restart nie ma czego czytać — komunikat, nie wyjątek
            # (i nie kasujemy wyników poprzedniego przebiegu).
            messages.error(request, operation.komunikat_braku_pliku)
            return HttpResponseRedirect(operation.get_absolute_url())
        return super().post(request, *args, **kwargs)


class RestartImportView(_PkOwnerRestartMixin):
    model = ImportPlikuPolon


def _url_wynikow(imp, parametry=""):
    url = reverse("import_polon:importplikupolon-results", args=[imp.pk])
    # Przez ``QueryDict`` — parametry przychodzą z formularza.
    parametry = QueryDict(parametry).urlencode()
    return url + (f"?{parametry}" if parametry else "")


class ZapiszDoBazyImportView(BaseImportPlikuPolonMixin, ZapiszDoBazyMixin):
    def dispatch(self, request, *args, **kwargs):
        # Import z API zapisuje się przez zaznaczenie osób na liście wyników.
        imp = ImportPlikuPolon.objects.filter(
            pk=kwargs["pk"],
            owner_id=request.user.pk,
            zrodlo=ImportPlikuPolon.Zrodlo.API,
        ).first()
        if imp is not None:
            messages.info(request, "Zaznacz na liście osoby, które chcesz zapisać.")
            return HttpResponseRedirect(_url_wynikow(imp))
        return super().dispatch(request, *args, **kwargs)


class ZapiszWybraneView(BaseImportPlikuPolonMixin, View):
    """Zapis zaznaczonych osób z podglądu importu z API: pierwszy POST pokazuje
    potwierdzenie z listą osób i zmian, drugi (``potwierdzam``) zapisuje."""

    def _importu(self):
        return get_object_or_404(
            ImportPlikuPolon, pk=self.kwargs["pk"], owner=self.request.user
        )

    def get(self, request, *args, **kwargs):
        return HttpResponseRedirect(_url_wynikow(self._importu()))

    def post(self, request, *args, **kwargs):
        imp = self._importu()
        powrot = request.POST.get("powrot", "")
        wyniki = HttpResponseRedirect(_url_wynikow(imp, powrot))
        if not imp.zapis_przez_zaznaczanie:
            messages.error(request, "Tego importu nie można zapisać w ten sposób.")
            return wyniki
        pks = {int(pk) for pk in request.POST.getlist("wiersz") if pk.isdecimal()}
        wiersze = [
            w
            for w in imp.get_details_set()
            .filter(pk__in=pks)
            .select_related("autor", "autor__tytul")
            if w.mozna_zapisac
        ]
        if not wiersze:
            messages.warning(request, "Nie zaznaczono żadnej osoby do zapisania.")
            return wyniki
        if "potwierdzam" not in request.POST:
            return TemplateResponse(
                request,
                "import_polon/potwierdz_zapis_wybranych.html",
                {
                    "object": imp,
                    "wiersze": wiersze,
                    "powrot": powrot,
                    "url_wynikow": wyniki.url,
                },
            )

        zapis, pominiete = zapisz_wybrane(imp, request.user, [w.pk for w in wiersze])
        if zapis is not None:
            messages.success(request, f"Zapisano osób: {zapis.liczba_osob}.")
        elif not pominiete:
            messages.info(request, "Nic nie zapisano: te osoby są już zapisane.")
        if pominiete:
            messages.warning(
                request,
                f"Pominięto osób: {len(pominiete)}. Powód jest przy każdej "
                "z nich w kolumnie „Rezultat importu”.",
            )
        return wyniki


class ImportPolonResultsView(BaseImportPlikuPolonMixin, ListView):
    # paginate_by OBOWIĄZKOWE: szablon renderuje stronicowanie, a bez tego
    # tysiące wierszy trafiłoby na jedną stronę (cicha utrata paginacji).
    paginate_by = 25

    #: Zaznaczanie osób do zapisu: średnia uczelnia mieści się na jednej stronie.
    na_stronie_przy_zaznaczaniu = 250

    def get_paginate_by(self, queryset):
        if self.parent_object.zapis_przez_zaznaczanie:
            return self.na_stronie_przy_zaznaczaniu
        return self.paginate_by

    @cached_property
    def parent_object(self):
        return get_object_or_404(
            ImportPlikuPolon, pk=self.kwargs["pk"], owner=self.request.user
        )

    #: Zakładki, które nie są stanem wiersza.
    WSZYSTKIE = "wszystkie"
    SPOZA = "spoza"

    @cached_property
    def liczniki_stanow(self):
        return dict(
            self.parent_object.get_details_set()
            .order_by()
            .values_list("stan")
            .annotate(ile=Count("pk"))
        )

    @cached_property
    def widok(self):
        """Wybrana zakładka. Domyślnie „Zmiany”; importy sprzed zapisywania
        stanu wierszy mają tylko „Wszystkie”."""
        Stan = WierszImportuPlikuPolon.Stan
        widok = self.request.GET.get("widok", "")
        if widok in (*Stan.values, self.WSZYSTKIE, self.SPOZA):
            return widok
        if any(self.liczniki_stanow.get(stan) for stan in Stan.values):
            return Stan.ZMIANA.value
        return self.WSZYSTKIE

    @cached_property
    def spoza_importu(self):
        # Multi-hosted: zawężone do autorów związanych z uczelnią importu —
        # patrz ImportPlikuPolon.autorzy_niezmatchowani.
        return self.parent_object.autorzy_niezmatchowani()

    @cached_property
    def decyzje(self):
        """``{pk autora: decyzja}`` — osoby spoza POL-on już załatwione."""
        if not self.parent_object.dzialania_spoza_polon:
            return {}
        return {d.autor_id: d for d in self.parent_object.decyzje_spoza_polon()}

    def get_queryset(self):
        if self.widok == self.SPOZA:
            return self.parent_object.get_details_set().none()

        queryset = self.parent_object.get_details_set().select_related(
            "autor", "autor__tytul", "zapis"
        )
        if self.widok != self.WSZYSTKIE:
            queryset = queryset.filter(stan=self.widok)

        autor_wiersz = self.request.GET.get("autor_wiersz", "").strip()
        dyscyplina = self.request.GET.get("dyscyplina", "").strip()
        grupa_stanowisk = self.request.GET.get("grupa_stanowisk", "").strip()
        rodzaje = self.request.GET.getlist("rodzaj")

        if autor_wiersz:
            try:
                queryset = queryset.filter(nr_wiersza=int(autor_wiersz))
            except ValueError:
                queryset = queryset.filter(
                    Q(dane_z_xls__NAZWISKO__icontains=autor_wiersz)
                    | Q(dane_z_xls__IMIE__icontains=autor_wiersz)
                    | Q(rezultat__icontains=autor_wiersz)
                )

        if dyscyplina:
            queryset = queryset.filter(
                Q(dane_z_xls__DYSCYPLINA_N__icontains=dyscyplina)
                | Q(dane_z_xls__DYSCYPLINA_N_KOLEJNA__icontains=dyscyplina)
                | Q(dane_z_xls__OSWIADCZONA_DYSCYPLINA_PIERWSZA__icontains=dyscyplina)
                | Q(dane_z_xls__OSWIADCZONA_DYSCYPLINA_DRUGA__icontains=dyscyplina)
            )

        if grupa_stanowisk:
            queryset = queryset.filter(
                dane_z_xls__GRUPA_STANOWISK__icontains=grupa_stanowisk
            )

        # Rodzaj zmiany mają tylko „Zmiany” — w innych zakładkach nie filtrujemy.
        if rodzaje and self.widok == WierszImportuPlikuPolon.Stan.ZMIANA:
            queryset = queryset.filter(rodzaje_zmian__overlap=rodzaje)

        return queryset

    def _zakladki(self):
        Stan = WierszImportuPlikuPolon.Stan
        ile = self.liczniki_stanow
        # Filtry przechodzą między zakładkami; strona i rodzaj zmiany nie.
        parametry = self.request.GET.copy()
        for klucz in ("page", "rodzaj", "widok"):
            parametry.pop(klucz, None)

        zakladki = []
        if any(ile.get(stan) for stan in Stan.values):
            zakladki = [
                (Stan.ZMIANA, ile.get(Stan.ZMIANA, 0)),
                (Stan.SPRAWDZ, ile.get(Stan.SPRAWDZ, 0)),
            ]
            if ile.get(Stan.POMINIETY):
                zakladki.append((Stan.POMINIETY, ile[Stan.POMINIETY]))
            zakladki.append((Stan.BEZ_ZMIAN, ile.get(Stan.BEZ_ZMIAN, 0)))
            zakladki = [(z.value, z.label, n) for z, n in zakladki]
        zakladki.append((self.WSZYSTKIE, "Wszystkie", sum(ile.values())))
        z_api = self.parent_object.zrodlo == ImportPlikuPolon.Zrodlo.API
        zakladki.append(
            (
                self.SPOZA,
                "Osoby z dyscypliną w BPP spoza " + ("POL-on" if z_api else "pliku"),
                self.spoza_importu.exclude(autor__in=self.decyzje).count(),
            )
        )
        wynik = []
        for nazwa, etykieta, liczba in zakladki:
            parametry["widok"] = nazwa
            wynik.append(
                {
                    "etykieta": etykieta,
                    "liczba": liczba,
                    "aktywna": nazwa == self.widok,
                    "adres": "?" + parametry.urlencode() + "#zakladki",
                }
            )
        return wynik

    def _osoby_spoza_importu(self):
        osoby = list(self.spoza_importu)
        imp = self.parent_object
        if imp.zrodlo == ImportPlikuPolon.Zrodlo.API and imp.uczelnia:
            from polon_api.import_dyscyplin import zatrudnienie_osob_spoza_importu

            opisy = zatrudnienie_osob_spoza_importu(
                imp.uczelnia, [ad.autor for ad in osoby]
            )
            for ad in osoby:
                ad.zatrudnienie_opis = opisy[ad.autor_id]
        return osoby

    def get_context_data(self, **kwargs):
        # object=self.parent_object OBOWIĄZKOWE: szablon woła {% url ... object.pk %}
        # (bez tego NoReverseMatch).
        context = super().get_context_data(object=self.parent_object, **kwargs)
        context["filter_form"] = WierszImportuPlikuPolonFilterForm(
            data=self.request.GET or None,
            queryset=self.parent_object.get_details_set(),
        )
        context["is_filtered"] = any(
            self.request.GET.get(pole)
            for pole in ("autor_wiersz", "dyscyplina", "grupa_stanowisk", "rodzaj")
        )
        context["widok"] = self.widok
        context["zaznaczanie"] = (
            self.parent_object.zapis_przez_zaznaczanie
            and self.widok == WierszImportuPlikuPolon.Stan.ZMIANA
        )
        context["podglad_sprzed_zaznaczania"] = (
            self.parent_object.zapis_przez_zaznaczanie and "" in self.liczniki_stanow
        )
        context["zakladki"] = self._zakladki()
        if self.widok == self.SPOZA:
            osoby = self._osoby_spoza_importu()
            for ad in osoby:
                ad.decyzja = self.decyzje.get(ad.autor_id)
            context["spoza_importu"] = [ad for ad in osoby if ad.decyzja is None]
            context["spoza_zalatwione"] = [ad for ad in osoby if ad.decyzja]
            context["powody"] = DecyzjaSpozaPolon.Powod.choices
        return context
