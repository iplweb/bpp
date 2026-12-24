"""Para uczelnia ↔ instytucja POL-on na stronie uczelni w adminie."""

from django.contrib import admin

from .models import PolonInstytucja


class PolonInstytucjaInline(admin.StackedInline):
    """Para uczelni z instytucją w POL-on — podgląd i rozparowanie.

    Parę tworzy pierwszy użytkownik, który po zalogowaniu do POL-on wybierze
    instytucję (tylko pasującą do uczelni). Żeby ją zmienić, superużytkownik
    zaznacza tu „Usuń” i zapisuje uczelnię; następny użytkownik, który
    wybierze instytucję, sparuje uczelnię na nowo.
    """

    model = PolonInstytucja
    verbose_name = "Para z instytucją w POL-on"
    verbose_name_plural = "Para z instytucją w POL-on"
    fields = [
        "instytucja_nazwa",
        "instytucja_uuid",
        "srodowisko",
        "powiazano",
        "powiazal",
        "pobieranie_od",
    ]
    readonly_fields = fields
    extra = 0
    max_num = 1
    can_delete = True

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser
