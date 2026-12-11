"""Panel POL-on API: połączenie (logowanie z OTP, wybór instytucji),
uruchamianie pobierania i podgląd pobranych surowych rekordów.

Modele nie są przypisane do żadnej grupy z ``bpp.system`` — widzi je
superużytkownik oraz osoba, której jawnie nadano uprawnienia do modeli
``polon_api``.
"""

import json

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponseNotAllowed, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from polon2_client import PolonError, PolonReloginRequired

from .forms import (
    ImportAutorowForm,
    ImportDyscyplinForm,
    PolaczForm,
    WybierzInstytucjeForm,
)
from .models import (
    KOMUNIKAT_PONOWNE_LOGOWANIE,
    ImportAutorowPolon,
    PolonPobranie,
    PolonPolaczenie,
    PolonRekord,
    RodzajDanych,
    WierszImportuAutorowPolon,
)

KOMUNIKAT_POBIERANIE_TRWA = (
    "Pobieranie danych z POL-on dla tego połączenia już trwa — poczekaj na "
    "jego koniec (postęp w „Pobrania z POL-on”)."
)


def _url(nazwa, *args):
    return reverse(f"admin:polon_api_polonpolaczenie_{nazwa}", args=args)


def _zakolejkuj_pobieranie(polaczenie, uzytkownik):
    from .tasks import pobierz_dane_polon

    transaction.on_commit(
        lambda: pobierz_dane_polon.delay(polaczenie.pk, None, uzytkownik.pk)
    )


@admin.register(PolonPolaczenie)
class PolonPolaczenieAdmin(admin.ModelAdmin):
    list_display = [
        "uczelnia",
        "srodowisko",
        "instytucja_nazwa",
        "status",
        "refresh_wygasa",
        "polaczono",
    ]
    fields = [
        "uczelnia",
        "srodowisko",
        "status",
        "instytucja_nazwa",
        "instytucja_uuid",
        "login",
        "polaczono",
        "polaczyl",
        "refresh_wygasa",
        "ostatni_blad",
    ]
    readonly_fields = fields
    actions = ["pobierz_teraz"]

    @admin.display(description="Status")
    def status(self, obj):
        return obj.status()

    def get_urls(self):
        widok = self.admin_site.admin_view
        return [
            path(
                "polacz/",
                widok(self.polacz_view),
                name="polon_api_polonpolaczenie_polacz",
            ),
            path(
                "<int:pk>/polacz/",
                widok(self.polacz_view),
                name="polon_api_polonpolaczenie_polacz_ponownie",
            ),
            path(
                "<int:pk>/instytucja/",
                widok(self.instytucja_view),
                name="polon_api_polonpolaczenie_instytucja",
            ),
            path(
                "<int:pk>/pobierz/",
                widok(self.pobierz_view),
                name="polon_api_polonpolaczenie_pobierz",
            ),
            path(
                "<int:pk>/import-dyscyplin/",
                widok(self.import_dyscyplin_view),
                name="polon_api_polonpolaczenie_import_dyscyplin",
            ),
            path(
                "<int:pk>/import-autorow/",
                widok(self.import_autorow_view),
                name="polon_api_polonpolaczenie_import_autorow",
            ),
        ] + super().get_urls()

    def add_view(self, request, form_url="", extra_context=None):
        # „Dodaj” = formularz logowania do POL-on (połączenie powstaje
        # dopiero po udanym logowaniu).
        return self.polacz_view(request)

    def _sprawdz_uprawnienia(self, request, obj=None):
        if not self.has_change_permission(request, obj) and not (
            obj is None and self.has_add_permission(request)
        ):
            raise PermissionDenied

    def polacz_view(self, request, pk=None):
        polaczenie = get_object_or_404(PolonPolaczenie, pk=pk) if pk else None
        self._sprawdz_uprawnienia(request, polaczenie)
        initial = {}
        if polaczenie is not None:
            initial = {
                "uczelnia": polaczenie.uczelnia,
                "srodowisko": polaczenie.srodowisko,
                "login": polaczenie.login,
            }
        form = PolaczForm(request.POST or None, initial=initial)
        if request.method == "POST" and form.is_valid():
            dane = form.cleaned_data
            obj, _ = PolonPolaczenie.objects.get_or_create(uczelnia=dane["uczelnia"])
            if obj.srodowisko != dane["srodowisko"]:
                obj.instytucja_uuid = None
                obj.instytucja_nazwa = ""
            obj.srodowisko = dane["srodowisko"]
            obj.login = dane["login"]
            obj.refresh_token = form.token.refresh_token
            obj.refresh_wygasa = form.token.refresh_expires_at
            obj.polaczono = timezone.now()
            obj.polaczyl = request.user
            obj.wymaga_ponownego_logowania = False
            obj.ostatni_blad = ""
            obj.save()
            messages.success(request, "Zalogowano do POL-on. Token zapisano.")
            return HttpResponseRedirect(_url("instytucja", obj.pk))

        return TemplateResponse(
            request,
            "admin/polon_api/polonpolaczenie/polacz.html",
            {
                **self.admin_site.each_context(request),
                "opts": self.model._meta,
                "title": "Połącz z POL-on",
                "form": form,
                "polaczenie": polaczenie,
            },
        )

    def instytucja_view(self, request, pk):
        polaczenie = get_object_or_404(PolonPolaczenie, pk=pk)
        self._sprawdz_uprawnienia(request, polaczenie)
        zmiana = _url("change", pk)
        try:
            instytucje = polaczenie.klient().institutions()
        except PolonReloginRequired as e:
            polaczenie.oznacz_wymaga_logowania(e)
            messages.error(request, KOMUNIKAT_PONOWNE_LOGOWANIE)
            return HttpResponseRedirect(_url("polacz_ponownie", pk))
        except PolonError as e:
            messages.error(request, f"Nie udało się pobrać listy instytucji: {e}")
            return HttpResponseRedirect(zmiana)

        if not instytucje:
            messages.error(
                request,
                "Konto nie ma aktywnych ról w żadnej instytucji POL-on — "
                "poproś administratora instytucji o nadanie ról *_PODGLAD.",
            )
            return HttpResponseRedirect(zmiana)

        form = WybierzInstytucjeForm(
            request.POST or None,
            instytucje=instytucje,
            initial={"instytucja": str(polaczenie.instytucja_uuid or "")},
        )
        if len(instytucje) == 1 and request.method != "POST":
            form = WybierzInstytucjeForm(
                {"instytucja": instytucje[0].id}, instytucje=instytucje
            )
        if form.is_valid():
            uuid = form.cleaned_data["instytucja"]
            polaczenie.instytucja_uuid = uuid
            polaczenie.instytucja_nazwa = form.instytucje[uuid]
            polaczenie.save(update_fields=["instytucja_uuid", "instytucja_nazwa"])
            messages.success(
                request, f"Wybrano instytucję: {polaczenie.instytucja_nazwa}."
            )
            return HttpResponseRedirect(zmiana)

        return TemplateResponse(
            request,
            "admin/polon_api/polonpolaczenie/instytucja.html",
            {
                **self.admin_site.each_context(request),
                "opts": self.model._meta,
                "title": "Wybierz instytucję w POL-on",
                "form": form,
                "polaczenie": polaczenie,
            },
        )

    def pobierz_view(self, request, pk):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        polaczenie = get_object_or_404(PolonPolaczenie, pk=pk)
        self._sprawdz_uprawnienia(request, polaczenie)
        if not polaczenie.gotowe:
            messages.error(request, polaczenie.status())
        elif polaczenie.pobieranie_trwa:
            messages.warning(request, KOMUNIKAT_POBIERANIE_TRWA)
        else:
            _zakolejkuj_pobieranie(polaczenie, request.user)
            messages.info(
                request,
                "Zlecono pobieranie danych z POL-on w tle — postęp w „Pobrania "
                "z POL-on”.",
            )
        return HttpResponseRedirect(_url("change", pk))

    def _formularz_importu(self, request, polaczenie, form, tytul, opis):
        return TemplateResponse(
            request,
            "admin/polon_api/polonpolaczenie/import.html",
            {
                **self.admin_site.each_context(request),
                "opts": self.model._meta,
                "title": tytul,
                "opis": opis,
                "form": form,
                "polaczenie": polaczenie,
                "bez_szczegolow": not PolonRekord.objects.filter(
                    uczelnia=polaczenie.uczelnia,
                    rodzaj=RodzajDanych.PRACOWNIK,
                    szczegoly_pobrano__isnull=False,
                ).exists(),
            },
        )

    def import_dyscyplin_view(self, request, pk):
        """Import dyscyplin = import POLON (aplikacja ``import_polon``) ze
        źródłem „API POL-on”: ten sam podgląd, wyniki i „Zapisz do bazy”."""
        from import_polon.models import ImportPlikuPolon

        polaczenie = get_object_or_404(PolonPolaczenie, pk=pk)
        self._sprawdz_uprawnienia(request, polaczenie)
        form = ImportDyscyplinForm(
            request.POST if request.method == "POST" else None,
            initial={"rok": timezone.localdate().year},
        )
        if request.method == "POST" and form.is_valid():
            imp = ImportPlikuPolon.objects.create(
                owner=request.user,
                uczelnia=polaczenie.uczelnia,
                zrodlo=ImportPlikuPolon.Zrodlo.API,
                rok=form.cleaned_data["rok"],
                ukryj_niezmatchowanych_autorow=form.cleaned_data[
                    "ukryj_niezmatchowanych_autorow"
                ],
                # Wszyscy pracownicy z API są z instytucji połączenia.
                ignoruj_miejsce_pracy=True,
                zapisz_zmiany_do_bazy=False,
            )
            transaction.on_commit(imp.enqueue)
            return HttpResponseRedirect(imp.get_absolute_url())
        return self._formularz_importu(
            request,
            polaczenie,
            form,
            "Import dyscyplin autorów z POL-on",
            "Oświadczenia o dyscyplinach i o zaliczeniu do liczby N, udziały "
            "procentowe, wymiar etatu i grupa stanowisk z pobranych danych "
            "POL-on → dyscypliny autorów w BPP dla wybranego roku. Najpierw "
            "powstaje podgląd zmian; zapis do bazy to osobny krok.",
        )

    def import_autorow_view(self, request, pk):
        polaczenie = get_object_or_404(PolonPolaczenie, pk=pk)
        self._sprawdz_uprawnienia(request, polaczenie)
        form = ImportAutorowForm(request.POST if request.method == "POST" else None)
        if request.method == "POST" and form.is_valid():
            imp = ImportAutorowPolon.objects.create(
                owner=request.user,
                uczelnia=polaczenie.uczelnia,
                aktualizuj_tytuly=form.cleaned_data["aktualizuj_tytuly"],
            )
            transaction.on_commit(imp.enqueue)
            return HttpResponseRedirect(imp.get_absolute_url())
        return self._formularz_importu(
            request,
            polaczenie,
            form,
            "Import autorów z POL-on",
            "Dopasowanie pracowników POL-on do autorów BPP i uzupełnienie "
            "pustych pól: identyfikator POL-on, ORCID, tytuł, a w bieżącym "
            "zatrudnieniu — grupa pracownicza, wymiar etatu, stanowisko, "
            "funkcja. Najpierw powstaje podgląd zmian; zapis to osobny krok. "
            "Nowych autorów nie tworzymy.",
        )

    @admin.action(description="Pobierz teraz dane z POL-on")
    def pobierz_teraz(self, request, queryset):
        for polaczenie in queryset:
            if not polaczenie.gotowe:
                messages.error(request, f"{polaczenie}: {polaczenie.status()}")
                continue
            if polaczenie.pobieranie_trwa:
                messages.warning(request, f"{polaczenie}: {KOMUNIKAT_POBIERANIE_TRWA}")
                continue
            _zakolejkuj_pobieranie(polaczenie, request.user)
            messages.info(request, f"{polaczenie}: zlecono pobieranie w tle.")


class TylkoOdczytMixin:
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(PolonPobranie)
class PolonPobranieAdmin(TylkoOdczytMixin, admin.ModelAdmin):
    list_display = [
        "rozpoczeto",
        "rodzaj",
        "status",
        "liczba_rekordow",
        "liczba_nowych",
        "pominieto",
        "liczba_szczegolow",
        "zakonczono",
        "uzytkownik",
    ]
    list_filter = ["rodzaj", "status", "polaczenie"]


@admin.register(PolonRekord)
class PolonRekordAdmin(TylkoOdczytMixin, admin.ModelAdmin):
    list_display = ["identyfikator", "rodzaj", "opis", "ostatnie_pobranie"]
    list_filter = ["rodzaj", "instytucja_uuid", "ostatnie_pobranie"]
    search_fields = ["identyfikator"]
    fields = [
        "rodzaj",
        "identyfikator",
        "uczelnia",
        "instytucja_uuid",
        "pierwsze_pobranie",
        "ostatnie_pobranie",
        "pobranie",
        "dane_json",
        "szczegoly_pobrano",
        "szczegoly_json",
    ]
    readonly_fields = fields
    change_list_template = "admin/polon_api/polonrekord/change_list.html"

    @admin.display(description="Opis")
    def opis(self, obj):
        d = obj.dane if isinstance(obj.dane, dict) else {}
        osoba = " ".join(
            str(d[k]) for k in ("name", "secondName", "surname") if d.get(k)
        )
        return (
            osoba
            or d.get("title")
            or d.get("productTitle")
            or (d.get("basicInformation") or {}).get("projectTitlePl")
            or ""
        )

    @admin.display(description="Dane (JSON)")
    def dane_json(self, obj):
        return format_html(
            '<pre style="white-space: pre-wrap; max-height: 60em; overflow: auto">'
            "{}</pre>",
            json.dumps(obj.dane, indent=2, ensure_ascii=False, sort_keys=True),
        )

    @admin.display(description="Szczegóły (JSON)")
    def szczegoly_json(self, obj):
        return format_html(
            '<pre style="white-space: pre-wrap; max-height: 60em; overflow: auto">'
            "{}</pre>",
            json.dumps(obj.szczegoly, indent=2, ensure_ascii=False, sort_keys=True),
        )

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context["polaczenia"] = PolonPolaczenie.objects.select_related("uczelnia")
        return super().changelist_view(request, extra_context=extra_context)


@admin.register(ImportAutorowPolon)
class ImportAutorowPolonAdmin(TylkoOdczytMixin, admin.ModelAdmin):
    list_display = [
        "created_on",
        "uczelnia",
        "tryb",
        "stan",
        "podsumowanie",
        "owner",
    ]
    list_filter = ["uczelnia", "zapisz_zmiany_do_bazy"]
    fields = [
        "uczelnia",
        "owner",
        "created_on",
        "finished_on",
        "zapisz_zmiany_do_bazy",
        "aktualizuj_tytuly",
        "podsumowanie",
        "linki",
    ]
    readonly_fields = fields

    @admin.display(description="Tryb")
    def tryb(self, obj):
        return "zapis do bazy" if obj.zapisz_zmiany_do_bazy else "podgląd"

    @admin.display(description="Stan")
    def stan(self, obj):
        return {
            "NOT_STARTED": "w kolejce",
            "STARTED": "w toku",
            "FINISHED_OK": "zakończony",
            "FINISHED_ERROR": "błąd",
            "CANCELLED": "anulowany",
        }[obj.get_state()]

    @admin.display(description="Podsumowanie")
    def podsumowanie(self, obj):
        s = obj.statystyki
        if not s:
            return ""
        return (
            f"pracowników: {s.get('razem', 0)}, ze zmianami: {s.get('zmiany', 0)}, "
            f"bez zmian: {s.get('bez_zmian', 0)}, niedopasowanych: "
            f"{s.get('niedopasowany', 0)}, pominiętych: {s.get('pominiety', 0)}"
        )

    @admin.display(description="Wyniki")
    def linki(self, obj):
        return format_html(
            '<a href="{}">przebieg</a> · <a href="{}">lista zmian</a>',
            obj.get_absolute_url(),
            reverse("admin:polon_api_importautorowpolon_wyniki", args=[obj.pk]),
        )

    def get_urls(self):
        widok = self.admin_site.admin_view
        return [
            path(
                "<uuid:pk>/wyniki/",
                widok(self.wyniki_view),
                name="polon_api_importautorowpolon_wyniki",
            ),
            path(
                "<uuid:pk>/zastosuj/",
                widok(self.zastosuj_view),
                name="polon_api_importautorowpolon_zastosuj",
            ),
        ] + super().get_urls()

    def _import(self, request, pk):
        if not self.has_view_permission(request):
            raise PermissionDenied
        return get_object_or_404(ImportAutorowPolon, pk=pk)

    def wyniki_view(self, request, pk):
        from django.core.paginator import Paginator

        imp = self._import(request, pk)
        wiersze = imp.wiersze.select_related("autor")
        status = request.GET.get("status", "")
        if status in WierszImportuAutorowPolon.Status.values:
            wiersze = wiersze.filter(status=status)
        szukaj = request.GET.get("q", "").strip()
        if szukaj:
            wiersze = wiersze.filter(osoba__icontains=szukaj)
        strona = Paginator(wiersze, 100).get_page(request.GET.get("strona"))
        return TemplateResponse(
            request,
            "admin/polon_api/importautorowpolon/wyniki.html",
            {
                **self.admin_site.each_context(request),
                "opts": self.model._meta,
                "title": f"{imp} — lista zmian",
                "imp": imp,
                "strona": strona,
                "statusy": WierszImportuAutorowPolon.Status.choices,
                "status": status,
                "q": szukaj,
            },
        )

    def zastosuj_view(self, request, pk):
        """Podgląd → zapis: ponowny przebieg z zapisem do bazy (jak „Zapisz
        do bazy” w imporcie POLON z pliku)."""
        imp = self._import(request, pk)
        if imp.owner_id != request.user.pk:
            raise PermissionDenied
        if request.method == "POST":
            with transaction.atomic():
                imp = ImportAutorowPolon.objects.select_for_update().get(pk=imp.pk)
                if imp.finished_successfully and not imp.zapisz_zmiany_do_bazy:
                    imp.zapisz_zmiany_do_bazy = True
                    imp.on_restart()
                    pola = imp.reset_liveops_state()
                    imp.save(update_fields=["zapisz_zmiany_do_bazy", *pola])
                    transaction.on_commit(imp.enqueue)
                else:
                    messages.error(
                        request,
                        "Zapisać można tylko zakończony podgląd, który jeszcze "
                        "nie był zapisany.",
                    )
            return HttpResponseRedirect(imp.get_absolute_url())
        return TemplateResponse(
            request,
            "admin/polon_api/importautorowpolon/zastosuj.html",
            {
                **self.admin_site.each_context(request),
                "opts": self.model._meta,
                "title": "Zapisać zmiany z POL-on do bazy?",
                "imp": imp,
            },
        )
