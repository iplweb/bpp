"""Dawne slugi (adresy stron) — podgląd z licznikiem wejść.

Wpisy zakłada i liczy ``bpp.stary_slug``; w adminie tylko je oglądamy,
żeby było widać, czy stare linki (z wyszukiwarek, repozytoriów, zakładek)
są jeszcze używane."""

from django.apps import apps
from django.contrib import admin
from django.contrib.contenttypes.models import ContentType
from django.urls import NoReverseMatch
from django.utils.html import format_html

from bpp.models import StarySlug
from bpp.stary_slug import MODELE_Z_HISTORIA_SLUGOW


class UzywanyFilter(admin.SimpleListFilter):
    title = "wejścia na dawny adres"
    parameter_name = "uzywany"

    def lookups(self, request, model_admin):
        return (
            ("tak", "były wejścia"),
            ("nie", "bez wejść"),
        )

    def queryset(self, request, queryset):
        if self.value() == "tak":
            return queryset.filter(licznik_trafien__gt=0)
        if self.value() == "nie":
            return queryset.filter(licznik_trafien=0)
        return queryset


class TypObiektuFilter(admin.RelatedFieldListFilter):
    """Tylko typy obiektów, które mają historię slugów (nie wszystkie
    ``ContentType`` w bazie)."""

    def field_choices(self, field, request, model_admin):
        typy = ContentType.objects.get_for_models(
            *(apps.get_model(app, model) for app, model in MODELE_Z_HISTORIA_SLUGOW)
        )
        return sorted(((typ.pk, typ.name) for typ in typy.values()), key=lambda x: x[1])


@admin.register(StarySlug)
class StarySlugAdmin(admin.ModelAdmin):
    list_display = (
        "slug",
        "content_type",
        "obiekt",
        "utworzono",
        "licznik_trafien",
        "ostatnie_trafienie",
    )
    list_filter = (
        UzywanyFilter,
        ("content_type", TypObiektuFilter),
        "ostatnie_trafienie",
        "utworzono",
    )
    search_fields = ("slug",)
    ordering = ("-licznik_trafien", "-ostatnie_trafienie")
    list_select_related = ("content_type",)
    readonly_fields = (
        "content_type",
        "object_id",
        "slug",
        "utworzono",
        "licznik_trafien",
        "ostatnie_trafienie",
    )
    fields = readonly_fields
    show_full_result_count = False

    def get_queryset(self, request):
        # Obiekty do kolumny „Obecny adres” — jedno zapytanie na typ obiektu.
        return super().get_queryset(request).prefetch_related("content_object")

    @admin.display(description="Obecny adres")
    def obiekt(self, wpis):
        """Link do bieżącej strony obiektu, na którą prowadzi dawny adres."""
        obiekt = wpis.content_object
        if obiekt is None:
            return "—"
        try:
            url = obiekt.get_absolute_url()
        except (AttributeError, NoReverseMatch):
            return str(obiekt)
        return format_html('<a href="{}" target="_blank">{}</a>', url, url)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        # Usunięcie wpisu psuje dawny link autora/jednostki/źródła (404).
        return False
