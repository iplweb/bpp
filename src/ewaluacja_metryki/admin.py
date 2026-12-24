from django.contrib import admin
from django.utils.html import format_html

from bpp.admin.core import DynamicAdminFilterMixin

from .models import MetrykaAutora, StatusGenerowania


@admin.register(MetrykaAutora)
class MetrykaAutoraAdmin(DynamicAdminFilterMixin, admin.ModelAdmin):
    list_display = [
        "autor",
        "dyscyplina_naukowa",
        "uczelnia",
        "okres",
        "jednostka",
        "slot_maksymalny",
        "slot_nazbierany",
        "punkty_nazbierane",
        "srednia_za_slot_nazbierana",
        "procent_wykorzystania_slotow",
        "data_obliczenia",
    ]

    list_filter = [
        "okres",
        "uczelnia",
        "dyscyplina_naukowa",
        "jednostka",
        "procent_wykorzystania_slotow",
    ]

    search_fields = ["autor__nazwisko", "autor__imiona", "jednostka__nazwa"]

    readonly_fields = [
        "srednia_za_slot_nazbierana",
        "srednia_za_slot_wszystkie",
        "procent_wykorzystania_slotow",
        "data_obliczenia",
    ]

    fieldsets = [
        (
            "Podstawowe informacje",
            {"fields": ("autor", "dyscyplina_naukowa", "uczelnia", "jednostka")},
        ),
        (
            "Parametry ewaluacji",
            {"fields": ("okres", "rok_min", "rok_max", "slot_maksymalny")},
        ),
        (
            "Wyniki algorytmu plecakowego",
            {
                "fields": (
                    "slot_nazbierany",
                    "punkty_nazbierane",
                    "srednia_za_slot_nazbierana",
                    "prace_nazbierane",
                )
            },
        ),
        (
            "Wszystkie prace",
            {
                "fields": (
                    "slot_wszystkie",
                    "punkty_wszystkie",
                    "srednia_za_slot_wszystkie",
                    "liczba_prac_wszystkie",
                    "prace_wszystkie",
                )
            },
        ),
        (
            "Podsumowanie",
            {"fields": ("procent_wykorzystania_slotow", "data_obliczenia")},
        ),
    ]

    ordering = ["-srednia_za_slot_nazbierana"]


@admin.register(StatusGenerowania)
class StatusGenerowaniaAdmin(admin.ModelAdmin):
    list_display = [
        "status_display",
        "okres",
        "data_rozpoczecia",
        "data_zakonczenia",
        "liczba_przetworzonych",
        "liczba_bledow",
        "czas_trwania",
    ]

    readonly_fields = [
        "data_rozpoczecia",
        "data_zakonczenia",
        "w_trakcie",
        "liczba_przetworzonych",
        "liczba_bledow",
        "ostatni_komunikat",
        "task_id",
        "okres",
        "czas_trwania",
    ]

    fieldsets = [
        ("Status", {"fields": ("w_trakcie", "okres", "task_id")}),
        ("Daty", {"fields": ("data_rozpoczecia", "data_zakonczenia", "czas_trwania")}),
        ("Statystyki", {"fields": ("liczba_przetworzonych", "liczba_bledow")}),
        ("Komunikat", {"fields": ("ostatni_komunikat",)}),
    ]

    def status_display(self, obj):
        if obj.w_trakcie:
            return format_html(
                '<span class="admin-status--orange">{}</span>', "W trakcie"
            )
        elif obj.data_zakonczenia:
            return format_html(
                '<span class="admin-status--green">{}</span>', "Zakończone"
            )
        else:
            return format_html(
                '<span class="admin-status--gray">{}</span>', "Brak danych"
            )

    status_display.short_description = "Status"

    def has_add_permission(self, request):
        # Wiersze per uczelnia tworzy proces generowania (get_or_create),
        # nie ręcznie w adminie.
        return False

    def has_delete_permission(self, request, obj=None):
        # Status per uczelnia zarządzany automatycznie — bez ręcznego usuwania.
        return False
