import json

from django.contrib import admin
from django.utils.html import format_html

from ai_search.models import AISearchQuery
from bpp.models import Uczelnia


@admin.register(AISearchQuery)
class AISearchQueryAdmin(admin.ModelAdmin):
    """Log zapytań AI (NL->DjangoQL) wraz z kosztem — wyłącznie do odczytu.

    Brak dodawania/edycji: wpisy tworzy tylko ``ZapytanieAIView._log``
    (ślad audytowy kosztów i skuteczności tłumaczenia, nie dane do ręcznej
    edycji)."""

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
    )
    list_select_related = ("uczelnia", "user")
    list_filter = (
        "uczelnia",
        "wlasny_klucz",
        "success",
        "wybrany_model_danych",
        "funkcja",
        "retried",
        "created",
    )
    search_fields = ("pytanie", "wygenerowany_query")
    fields = [
        "odpowiedzi_modelu" if f.name == "odpowiedzi" else f.name
        for f in AISearchQuery._meta.fields
    ]
    readonly_fields = fields
    date_hierarchy = "created"

    def get_queryset(self, request):
        """Kilka uczelni na jednym serwerze: redaktor widzi pytania swojej."""
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.filter(uczelnia=Uczelnia.objects.get_for_request(request))

    @admin.display(description="odpowiedzi modelu")
    def odpowiedzi_modelu(self, obj):
        return format_html(
            '<pre style="white-space: pre-wrap">{}</pre>',
            json.dumps(obj.odpowiedzi, ensure_ascii=False, indent=2),
        )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser
