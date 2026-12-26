import json

from django.contrib import admin
from django.db.models import Sum
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.formats import number_format
from django.utils.html import format_html
from django.utils.text import Truncator

from ai_search import czat
from ai_search.models import AISearchQuery, Rozmowa
from bpp.models import Uczelnia


class TylkoDoOdczytuAdmin(admin.ModelAdmin):
    """Dane AI: bez dodawania i zmian, koszt tylko dla superużytkownika."""

    #: Pola i kolumny ukryte przed pozostałymi administratorami.
    KOSZT = ()

    class Media:
        css = {"all": ("ai_search/css/admin-rozmowa.css",)}

    def get_queryset(self, request):
        """Kilka uczelni na jednym serwerze: redaktor widzi dane swojej."""
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.filter(uczelnia=Uczelnia.objects.get_for_request(request))

    def _bez_kosztu(self, request, nazwy):
        if request.user.is_superuser:
            return nazwy
        return [n for n in nazwy if n not in self.KOSZT]

    def get_list_display(self, request):
        return self._bez_kosztu(request, super().get_list_display(request))

    def get_fields(self, request, obj=None):
        return self._bez_kosztu(request, super().get_fields(request, obj))

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(AISearchQuery)
class AISearchQueryAdmin(TylkoDoOdczytuAdmin):
    """Log zapytań AI (NL->DjangoQL) wraz z kosztem — wyłącznie do odczytu.

    Brak dodawania/edycji: wpisy tworzy tylko ``AIView._log``
    (ślad audytowy kosztów i skuteczności tłumaczenia, nie dane do ręcznej
    edycji)."""

    KOSZT = ("cost_usd", "cost_pln", "fx_rate")
    list_display = (
        "created",
        "uczelnia",
        "user",
        "pytanie",
        "wygenerowany_query",
        "funkcja",
        "model",
        "success",
        "cost_pln",
        "cost_usd",
        "retried",
        "zla_ocena",
        "naduzycie",
    )
    list_select_related = ("uczelnia", "user")
    list_filter = (
        "uczelnia",
        "wlasny_klucz",
        "success",
        "wybrany_model_danych",
        "funkcja",
        "retried",
        "zla_ocena",
        "naduzycie",
        "created",
    )
    search_fields = ("pytanie", "wygenerowany_query")
    fields = [
        {"odpowiedzi": "odpowiedzi_modelu", "rozmowa": "transkrypt"}.get(f.name, f.name)
        for f in AISearchQuery._meta.fields
    ]
    readonly_fields = fields
    date_hierarchy = "created"

    @admin.display(description="rozmowa")
    def transkrypt(self, obj):
        if obj.rozmowa is None:
            return "—"
        adres = reverse("admin:ai_search_rozmowa_change", args=[obj.rozmowa_id])
        return format_html('<a href="{}">Zobacz całą rozmowę</a>', adres)

    @staticmethod
    def _czytelne(odpowiedzi):
        """Odpowiedź modelu to JSON zapisany tekstem: bez tego widać same \\n i \\"."""
        wynik = []
        for o in odpowiedzi:
            try:
                wynik.append(o | {"odpowiedz": json.loads(o.get("odpowiedz") or "")})
            except json.JSONDecodeError:
                wynik.append(o)  # urwana albo błędna odpowiedź: pokaż jak jest
        return wynik

    @admin.display(description="odpowiedzi modelu")
    def odpowiedzi_modelu(self, obj):
        return format_html(
            '<pre class="ai-odpowiedzi-modelu">{}</pre>',
            json.dumps(self._czytelne(obj.odpowiedzi), ensure_ascii=False, indent=2),
        )


class OcenaFilter(admin.SimpleListFilter):
    title = "co poszło źle"
    parameter_name = "zle"

    def lookups(self, request, model_admin):
        return [
            ("ocena", "użytkownik ocenił: zła odpowiedź"),
            ("bez-odpowiedzi", "AI nie odpowiedziało"),
            ("poprawki", "AI musiało poprawiać zapytanie"),
        ]

    def queryset(self, request, queryset):
        warunek = {
            "ocena": {"zla_ocena": True},
            "bez-odpowiedzi": {"success": False},
            "poprawki": {"retried": True},
        }.get(self.value())
        if warunek is None:
            return queryset
        wpisy = AISearchQuery.objects.filter(**warunek, rozmowa__isnull=False)
        return queryset.filter(pk__in=wpisy.values("rozmowa"))


@admin.register(Rozmowa)
class RozmowaAdmin(TylkoDoOdczytuAdmin):
    """Wszystkie rozmowy z czatu; użytkownicy wiedzą o tym z ``_informacja.html``."""

    KOSZT = ("koszt",)
    list_display = (
        "zmieniona",
        "poczatek",
        "ile",
        "user",
        "uczelnia",
        "oznaczona",
        "zgloszona",
        "koszt",
    )
    list_select_related = ("uczelnia", "user")
    list_filter = (OcenaFilter, "oznaczona", "zgloszona", "uczelnia", "zmieniona")
    # Treść całej rozmowy, a nie tylko pierwsza wiadomość.
    search_fields = ("tury__icontains", "user__username", "user__last_name")
    search_help_text = "Szuka w treści rozmów, loginie i nazwisku."
    date_hierarchy = "zmieniona"
    actions = ("pobierz_json",)
    fields = readonly_fields = (
        "user",
        "uczelnia",
        "created",
        "zmieniona",
        "oznaczona",
        "zgloszona",
        "koszt",
        "przebieg",
    )

    @admin.display(description="pierwsza wiadomość")
    def poczatek(self, obj):
        return Truncator(obj.tury[0]["pytanie"]).chars(100) if obj.tury else ""

    @admin.display(description="wiadomości")
    def ile(self, obj):
        return len(obj.tury)

    @admin.display(description="koszt (zł)", ordering="suma_kosztu")
    def koszt(self, obj):
        return number_format(obj.suma_kosztu or 0, 4)

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(suma_kosztu=Sum("aisearchquery__cost_pln"))
        )

    @admin.display(description="przebieg rozmowy")
    def przebieg(self, obj):
        tury = [czat.do_pokazania(t, obj.uczelnia, n) for n, t in enumerate(obj.tury)]
        return render_to_string(
            "ai_search/admin_transkrypt.html", {"rozmowa": obj, "tury": tury}
        )

    @admin.action(description="Pobierz zaznaczone rozmowy (JSON, do analizy)")
    def pobierz_json(self, request, queryset):
        rozmowy = [
            {
                "id": r.pk,
                "uzytkownik": str(r.user),
                "uczelnia": str(r.uczelnia or ""),
                "rozpoczeta": r.created,
                "oznaczona": r.oznaczona,
                "zgloszona": r.zgloszona,
                "tury": [self._tura(request, t) for t in r.tury],
            }
            for r in queryset
        ]
        odpowiedz = JsonResponse(
            rozmowy, safe=False, json_dumps_params={"ensure_ascii": False, "indent": 2}
        )
        odpowiedz["Content-Disposition"] = 'attachment; filename="rozmowy-z-ai.json"'
        return odpowiedz

    @staticmethod
    def _tura(request, tura) -> dict:
        if request.user.is_superuser or "zuzycie" not in tura:
            return tura
        zuzycie = {k: v for k, v in tura["zuzycie"].items() if k != "koszt"}
        return tura | {"zuzycie": zuzycie}
