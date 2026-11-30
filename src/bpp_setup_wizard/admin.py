"""Panel admina: podgląd operacji generowania danych demo z kreatora.

Read-only ``LiveOperationAdmin`` z liveops (stan, traceback, wynik) — tu
administrator znajdzie szczegóły błędu generowania.
"""

from django.contrib import admin
from liveops.admin import LiveOperationAdmin

from bpp_setup_wizard.models import GenerowanieDanychDemo


@admin.register(GenerowanieDanychDemo)
class GenerowanieDanychDemoAdmin(LiveOperationAdmin):
    def get_fields(self, request, obj=None):
        return [
            "motyw_pokaz" if pole == "motyw" else pole
            for pole in super().get_fields(request, obj)
        ]

    def get_readonly_fields(self, request, obj=None):
        return (*super().get_readonly_fields(request, obj), "motyw_pokaz")

    @admin.display(description="Motyw")
    def motyw_pokaz(self, obj):
        return obj.nazwa_motywu
