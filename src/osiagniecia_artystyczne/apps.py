from django.apps import AppConfig


class OsiagnieciaArtystyczneConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "osiagniecia_artystyczne"
    verbose_name = "Osiągnięcia artystyczne"

    def ready(self):
        # Rejestracja w reversion (historia zmian w adminie, FD#587) — przed
        # autodiscover admina, żeby wersje obejmowały autorów, nagrody,
        # kolekcje i linki.
        from . import (
            sygnaly,  # noqa: F401
            wersjonowanie,  # noqa: F401
        )
