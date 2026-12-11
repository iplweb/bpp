"""Panel POL-on API: połączenie użytkownika z POL-on (logowanie z OTP,
wybór instytucji), uruchamianie pobierania jego tokenem, importy
i podgląd pobranych surowych rekordów (z historią zmian).

Modele nie są przypisane do żadnej grupy z ``bpp.system`` — widzi je
superużytkownik oraz osoba, której jawnie nadano uprawnienia do modeli
``polon_api`` (do logowania i pobierania: „add” na połączeniu użytkownika
z POL-on).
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
    PolonInstytucja,
    PolonPobranie,
    PolonRekord,
    PolonToken,
    RodzajDanych,
    WierszImportuAutorowPolon,
)

KOMUNIKAT_POBIERANIE_TRWA = (
    "Pobieranie danych z POL-on dla tej uczelni już trwa — poczekaj na "
    "jego koniec (postęp w „Pobrania z POL-on”)."
)


def _url(nazwa, *args):
    return reverse(f"admin:polon_api_polontoken_{nazwa}", args=args)


def token_uzytkownika(user) -> PolonToken | None:
    return (
        PolonToken.objects.select_related("uczelnia")
        .filter(uzytkownik_id=user.pk)
        .first()
    )


@admin.register(PolonToken)
class PolonTokenAdmin(admin.ModelAdmin):
    """Połączenia użytkowników z POL-on.

    Każdy użytkownik zarządza wyłącznie SWOIM połączeniem (strona „Moje
    połączenie z POL-on”); superużytkownik widzi listę wszystkich połączeń
    (bez tokenów) i może je usuwać.
    """

    list_display = [
        "uzytkownik",
        "srodowisko",
        "instytucja_nazwa",
        "uczelnia",
        "status",
        "refresh_wygasa",
        "zalogowano",
    ]
    fields = [
        "uzytkownik",
        "uczelnia",
        "srodowisko",
        "status",
        "instytucja_nazwa",
        "instytucja_uuid",
        "login",
        "zalogowano",
        "refresh_wygasa",
        "ostatni_blad",
    ]
    readonly_fields = fields

    @admin.display(description="Status")
    def status(self, obj):
        return obj.status()

    def get_queryset(self, request):
        qs = super().get_queryset(request).select_related("uzytkownik", "uczelnia")
        if request.user.is_superuser:
            return qs
        return qs.filter(uzytkownik_id=request.user.pk)

    def has_change_permission(self, request, obj=None):
        return False

    def get_urls(self):
        widok = self.admin_site.admin_view
        return [
            path("moje/", widok(self.moje_view), name="polon_api_polontoken_moje"),
            path(
                "zaloguj/",
                widok(self.zaloguj_view),
                name="polon_api_polontoken_zaloguj",
            ),
            path(
                "instytucja/",
                widok(self.instytucja_view),
                name="polon_api_polontoken_instytucja",
            ),
            path(
                "pobierz/",
                widok(self.pobierz_view),
                name="polon_api_polontoken_pobierz",
            ),
            path(
                "wyloguj/",
                widok(self.wyloguj_view),
                name="polon_api_polontoken_wyloguj",
            ),
            path(
                "import-dyscyplin/",
                widok(self.import_dyscyplin_view),
                name="polon_api_polontoken_import_dyscyplin",
            ),
            path(
                "import-autorow/",
                widok(self.import_autorow_view),
                name="polon_api_polontoken_import_autorow",
            ),
        ] + super().get_urls()

    def _sprawdz_uprawnienia(self, request):
        """Logowanie do POL-on, pobieranie i importy: uprawnienie „add”
        do połączeń z POL-on (superużytkownik ma je zawsze)."""
        if not self.has_add_permission(request):
            raise PermissionDenied

    def _kontekst(self, request, tytul, **kw):
        return {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": tytul,
            **kw,
        }

    def add_view(self, request, form_url="", extra_context=None):
        # „Dodaj” = formularz logowania do POL-on (połączenie powstaje
        # dopiero po udanym logowaniu i zawsze dla zalogowanego użytkownika).
        return HttpResponseRedirect(_url("zaloguj"))

    def changelist_view(self, request, extra_context=None):
        if not request.user.is_superuser and self.has_add_permission(request):
            return HttpResponseRedirect(_url("moje"))
        extra_context = {**(extra_context or {}), "moje_url": _url("moje")}
        return super().changelist_view(request, extra_context=extra_context)

    def moje_view(self, request):
        self._sprawdz_uprawnienia(request)
        token = token_uzytkownika(request.user)
        powiazanie = token.powiazanie() if token is not None else None
        ostatnie = None
        uczelnia = _uczelnia_do_importu(token)
        if uczelnia is not None:
            ostatnie = (
                PolonPobranie.objects.filter(uczelnia=uczelnia)
                .select_related("uzytkownik")
                .first()
            )
        return TemplateResponse(
            request,
            "admin/polon_api/polontoken/moje.html",
            self._kontekst(
                request,
                "Moje połączenie z POL-on",
                token=token,
                powiazanie=powiazanie,
                ostatnie_pobranie=ostatnie,
                uczelnia_importu=uczelnia,
            ),
        )

    def zaloguj_view(self, request):
        self._sprawdz_uprawnienia(request)
        token = token_uzytkownika(request.user)
        initial = {}
        if token is not None:
            initial = {
                "uczelnia": token.uczelnia,
                "srodowisko": token.srodowisko,
                "login": token.login,
            }
        form = PolaczForm(request.POST or None, initial=initial)
        if request.method == "POST" and form.is_valid():
            dane = form.cleaned_data
            obj, _ = PolonToken.objects.get_or_create(uzytkownik=request.user)
            if (
                obj.srodowisko != dane["srodowisko"]
                or obj.uczelnia_id != dane["uczelnia"].pk
            ):
                obj.instytucja_uuid = None
                obj.instytucja_nazwa = ""
            obj.uczelnia = dane["uczelnia"]
            obj.srodowisko = dane["srodowisko"]
            obj.login = dane["login"]
            obj.refresh_token = form.token.refresh_token
            obj.refresh_wygasa = form.token.refresh_expires_at
            obj.zalogowano = timezone.now()
            obj.wymaga_ponownego_logowania = False
            obj.ostatni_blad = ""
            obj.save()
            messages.success(request, "Zalogowano do POL-on. Token zapisano.")
            return HttpResponseRedirect(_url("instytucja"))

        return TemplateResponse(
            request,
            "admin/polon_api/polontoken/zaloguj.html",
            self._kontekst(request, "Zaloguj do POL-on", form=form, token=token),
        )

    def instytucja_view(self, request):
        self._sprawdz_uprawnienia(request)
        token = token_uzytkownika(request.user)
        moje = _url("moje")
        if token is None or not token.refresh_token:
            messages.error(request, "Najpierw zaloguj się do POL-on.")
            return HttpResponseRedirect(_url("zaloguj"))
        try:
            instytucje = token.klient().institutions()
        except PolonReloginRequired as e:
            token.oznacz_wymaga_logowania(e)
            messages.error(request, KOMUNIKAT_PONOWNE_LOGOWANIE)
            return HttpResponseRedirect(_url("zaloguj"))
        except PolonError as e:
            messages.error(request, f"Nie udało się pobrać listy instytucji: {e}")
            return HttpResponseRedirect(moje)

        if not instytucje:
            messages.error(
                request,
                "Konto nie ma aktywnych ról w żadnej instytucji POL-on — "
                "poproś administratora instytucji o nadanie ról *_PODGLAD.",
            )
            return HttpResponseRedirect(moje)

        form = WybierzInstytucjeForm(
            request.POST or None,
            instytucje=instytucje,
            initial={"instytucja": str(token.instytucja_uuid or "")},
        )
        if len(instytucje) == 1 and request.method != "POST":
            form = WybierzInstytucjeForm(
                {"instytucja": instytucje[0].id}, instytucje=instytucje
            )
        if form.is_valid():
            uuid = form.cleaned_data["instytucja"]
            komunikaty = token.wybierz_instytucje(uuid, form.instytucje[uuid])
            messages.success(request, f"Wybrano instytucję: {token.instytucja_nazwa}.")
            for poziom, tekst in komunikaty:
                getattr(messages, poziom)(request, tekst)
            return HttpResponseRedirect(moje)

        return TemplateResponse(
            request,
            "admin/polon_api/polontoken/instytucja.html",
            self._kontekst(
                request, "Wybierz instytucję w POL-on", form=form, token=token
            ),
        )

    def pobierz_view(self, request):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        self._sprawdz_uprawnienia(request)
        token = token_uzytkownika(request.user)
        powiazanie = token.powiazanie() if token is not None else None
        if token is None or not token.gotowe:
            messages.error(
                request,
                token.status() if token else "Najpierw zaloguj się do POL-on.",
            )
        elif powiazanie.pobieranie_trwa:
            messages.warning(request, KOMUNIKAT_POBIERANIE_TRWA)
        else:
            from .tasks import pobierz_dane_polon

            uzytkownik_id = request.user.pk
            transaction.on_commit(lambda: pobierz_dane_polon.delay(uzytkownik_id))
            messages.info(
                request,
                f"Zlecono pobieranie danych uczelni {token.uczelnia} z POL-on "
                "Twoim tokenem w tle — postęp w „Pobrania z POL-on”.",
            )
        return HttpResponseRedirect(_url("moje"))

    def wyloguj_view(self, request):
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        self._sprawdz_uprawnienia(request)
        usuniete, _ = PolonToken.objects.filter(uzytkownik_id=request.user.pk).delete()
        if usuniete:
            messages.success(
                request,
                "Wylogowano z POL-on — token usunięto z BPP. Pobrane dane zostają.",
            )
        return HttpResponseRedirect(_url("moje"))

    def _uczelnia_albo_przekierowanie(self, request):
        self._sprawdz_uprawnienia(request)
        uczelnia = _uczelnia_do_importu(token_uzytkownika(request.user))
        if uczelnia is None:
            messages.error(
                request,
                "Nie wiadomo, której uczelni dotyczy import — zaloguj się do "
                "POL-on i wybierz instytucję.",
            )
        return uczelnia

    def _formularz_importu(self, request, uczelnia, form, tytul, opis):
        return TemplateResponse(
            request,
            "admin/polon_api/polontoken/import.html",
            self._kontekst(
                request,
                tytul,
                opis=opis,
                form=form,
                uczelnia=uczelnia,
                bez_szczegolow=not PolonRekord.objects.filter(
                    uczelnia=uczelnia,
                    rodzaj=RodzajDanych.PRACOWNIK,
                    szczegoly_pobrano__isnull=False,
                ).exists(),
            ),
        )

    def import_dyscyplin_view(self, request):
        """Import dyscyplin = import POLON (aplikacja ``import_polon``) ze
        źródłem „API POL-on”: ten sam podgląd, wyniki i „Zapisz do bazy”."""
        from import_polon.models import ImportPlikuPolon

        uczelnia = self._uczelnia_albo_przekierowanie(request)
        if uczelnia is None:
            return HttpResponseRedirect(_url("moje"))
        form = ImportDyscyplinForm(
            request.POST if request.method == "POST" else None,
            initial={"rok": timezone.localdate().year},
        )
        if request.method == "POST" and form.is_valid():
            imp = ImportPlikuPolon.objects.create(
                owner=request.user,
                uczelnia=uczelnia,
                zrodlo=ImportPlikuPolon.Zrodlo.API,
                rok=form.cleaned_data["rok"],
                ukryj_niezmatchowanych_autorow=form.cleaned_data[
                    "ukryj_niezmatchowanych_autorow"
                ],
                # Wszyscy pracownicy z API są z instytucji uczelni.
                ignoruj_miejsce_pracy=True,
                zapisz_zmiany_do_bazy=False,
            )
            transaction.on_commit(imp.enqueue)
            return HttpResponseRedirect(imp.get_absolute_url())
        return self._formularz_importu(
            request,
            uczelnia,
            form,
            "Import dyscyplin autorów z POL-on",
            "Oświadczenia o dyscyplinach i o zaliczeniu do liczby N, udziały "
            "procentowe, wymiar etatu i grupa stanowisk z pobranych danych "
            "POL-on → dyscypliny autorów w BPP dla wybranego roku. Najpierw "
            "powstaje podgląd zmian; zapis do bazy to osobny krok.",
        )

    def import_autorow_view(self, request):
        uczelnia = self._uczelnia_albo_przekierowanie(request)
        if uczelnia is None:
            return HttpResponseRedirect(_url("moje"))
        form = ImportAutorowForm(request.POST if request.method == "POST" else None)
        if request.method == "POST" and form.is_valid():
            imp = ImportAutorowPolon.objects.create(
                owner=request.user,
                uczelnia=uczelnia,
                aktualizuj_tytuly=form.cleaned_data["aktualizuj_tytuly"],
            )
            transaction.on_commit(imp.enqueue)
            return HttpResponseRedirect(imp.get_absolute_url())
        return self._formularz_importu(
            request,
            uczelnia,
            form,
            "Import autorów z POL-on",
            "Dopasowanie pracowników POL-on do autorów BPP i uzupełnienie "
            "pustych pól: identyfikator POL-on, ORCID, tytuł, a w bieżącym "
            "zatrudnieniu — grupa pracownicza, wymiar etatu, stanowisko, "
            "funkcja. Najpierw powstaje podgląd zmian; zapis to osobny krok. "
            "Nowych autorów nie tworzymy.",
        )


def _uczelnia_do_importu(token):
    """Uczelnia, której dotyczą importy użytkownika: z jego połączenia z
    POL-on, a bez połączenia — jedyna uczelnia powiązana z POL-on.
    Importy nie łączą się z API (korzystają z pobranych rekordów)."""
    if token is not None and token.uczelnia_id:
        return token.uczelnia
    powiazania = list(PolonInstytucja.objects.select_related("uczelnia")[:2])
    if len(powiazania) == 1:
        return powiazania[0].uczelnia
    return None


@admin.register(PolonInstytucja)
class PolonInstytucjaAdmin(admin.ModelAdmin):
    """Powiązania uczelni z instytucjami POL-on — tylko podgląd i usunięcie
    (zmiana powiązania: usuń je, a następny użytkownik, który wybierze
    instytucję, powiąże uczelnię na nowo)."""

    list_display = [
        "uczelnia",
        "instytucja_nazwa",
        "instytucja_uuid",
        "srodowisko",
        "powiazano",
        "powiazal",
        "pobieranie_od",
    ]
    fields = list_display
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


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
        "liczba_zmienionych",
        "pominieto",
        "liczba_szczegolow",
        "zakonczono",
        "uzytkownik",
    ]
    list_filter = ["rodzaj", "status", "uczelnia", "uzytkownik"]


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
        extra_context["polon_token"] = token_uzytkownika(request.user)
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
