from django.contrib import admin

from bpp.models import Dyscyplina_Naukowa

from .core import RestrictDeletionToAdministracjaGroupMixin
from .helpers.wersja_angielska import WersjaAngielskaAdminMixin


class Dyscyplina_NaukowaAdmin(
    WersjaAngielskaAdminMixin,
    RestrictDeletionToAdministracjaGroupMixin,
    admin.ModelAdmin,
):
    list_display = (
        "kod",
        "nazwa",
        "dziedzina",
        "widoczna",
    )
    fields = None
    search_fields = (
        "nazwa",
        "kod",
    )
    list_filter = ("widoczna",)

    fields = ["nazwa", "kod", "widoczna"]
    mptt_level_indent = 40


admin.site.register(Dyscyplina_Naukowa, Dyscyplina_NaukowaAdmin)
