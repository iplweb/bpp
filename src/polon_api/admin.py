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

from .forms import PolaczForm, WybierzInstytucjeForm
from .models import (
    KOMUNIKAT_PONOWNE_LOGOWANIE,
    PolonPobranie,
    PolonPolaczenie,
    PolonRekord,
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
        else:
            _zakolejkuj_pobieranie(polaczenie, request.user)
            messages.info(
                request,
                "Zlecono pobieranie danych z POL-on w tle — postęp w „Pobrania "
                "z POL-on”.",
            )
        return HttpResponseRedirect(_url("change", pk))

    @admin.action(description="Pobierz teraz dane z POL-on")
    def pobierz_teraz(self, request, queryset):
        for polaczenie in queryset:
            if not polaczenie.gotowe:
                messages.error(request, f"{polaczenie}: {polaczenie.status()}")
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

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context["polaczenia"] = PolonPolaczenie.objects.select_related("uczelnia")
        return super().changelist_view(request, extra_context=extra_context)
