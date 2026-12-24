"""Panel POL-on API w adminie: podgląd połączeń, powiązań uczelni,
pobrań, surowych rekordów (z historią zmian) i importów autorów.

Logowanie do POL-on, pobieranie i importy są na stronie, w zakładce
„POL-on” (``polon_api.views``); dawne adresy tych ekranów w adminie
przekierowują tam.

Modele nie są przypisane do żadnej grupy z ``bpp.system`` — widzi je
superużytkownik oraz osoba, której jawnie nadano uprawnienia do modeli
``polon_api`` (do logowania i pobierania: „add” na połączeniu użytkownika
z POL-on).
"""

import json

from django.contrib import admin
from django.http import HttpResponseRedirect
from django.urls import path, reverse
from django.utils.html import format_html

from bpp.admin.helpers.djangoql import BppDjangoQLSearchMixin

from .models import (
    ImportAutorowPolon,
    PolonInstytucja,
    PolonPobranie,
    PolonRekord,
    PolonToken,
)
from .views import token_uzytkownika


def _przekieruj(nazwa):
    """Widok admina, który odsyła na stronę zakładki „POL-on”."""

    def widok(request, *args, **kwargs):
        return HttpResponseRedirect(reverse(f"polon_api:{nazwa}", kwargs=kwargs))

    return widok


@admin.register(PolonToken)
class PolonTokenAdmin(admin.ModelAdmin):
    """Połączenia użytkowników z POL-on.

    Każdy użytkownik zarządza wyłącznie SWOIM połączeniem (strona „POL-on”
    poza adminem); superużytkownik widzi tu listę wszystkich połączeń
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
        # Dawne ekrany panelu (linki w dokumentacji, zakładki w przeglądarce).
        widok = self.admin_site.admin_view
        stare = [
            ("moje/", "moje", "glowna"),
            ("zaloguj/", "zaloguj", "zaloguj"),
            ("instytucja/", "instytucja", "instytucja"),
            ("import-dyscyplin/", "import_dyscyplin", "import_dyscyplin"),
            ("import-autorow/", "import_autorow", "import_autorow"),
        ]
        return [
            path(
                adres,
                widok(_przekieruj(cel)),
                name=f"polon_api_polontoken_{nazwa}",
            )
            for adres, nazwa, cel in stare
        ] + super().get_urls()

    def add_view(self, request, form_url="", extra_context=None):
        # „Dodaj” = logowanie do POL-on na stronie.
        return HttpResponseRedirect(reverse("polon_api:zaloguj"))

    def changelist_view(self, request, extra_context=None):
        if not request.user.is_superuser and self.has_add_permission(request):
            return HttpResponseRedirect(reverse("polon_api:glowna"))
        extra_context = {
            **(extra_context or {}),
            "moje_url": reverse("polon_api:glowna"),
        }
        return super().changelist_view(request, extra_context=extra_context)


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
class PolonRekordAdmin(BppDjangoQLSearchMixin, TylkoOdczytMixin, admin.ModelAdmin):
    # Zapytania DjangoQL (przełącznik obok pola wyszukiwania), jak w danych
    # z PBN; domyślnie zwykłe wyszukiwanie.
    djangoql_completion_enabled_by_default = False
    djangoql_completion = True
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
            reverse("polon_api:import_autorow_wyniki", args=[obj.pk]),
        )

    def get_urls(self):
        widok = self.admin_site.admin_view
        return [
            path(
                "<uuid:pk>/wyniki/",
                widok(_przekieruj("import_autorow_wyniki")),
                name="polon_api_importautorowpolon_wyniki",
            ),
            path(
                "<uuid:pk>/zastosuj/",
                widok(_przekieruj("import_autorow_zastosuj")),
                name="polon_api_importautorowpolon_zastosuj",
            ),
        ] + super().get_urls()


# Listy rekordów osobno dla każdego rodzaju (na końcu: korzystają
# z PolonRekordAdmin).
from . import admin_rodzaje  # noqa: E402,F401
