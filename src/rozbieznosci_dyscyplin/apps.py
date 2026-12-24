from django.apps import AppConfig
from django.db.models.signals import post_migrate


class RozbieznosciDyscyplinConfig(AppConfig):
    name = "rozbieznosci_dyscyplin"
    verbose_name = "Rozbieżności dyscyplin"

    def ready(self):
        from .widoki import odtworz_widoki_po_migracji

        # Widoki raportu giną przy przebudowie tabel ``bpp`` (DROP ...
        # CASCADE) — odtwarzamy je po każdym ``migrate``. Patrz ``widoki.py``.
        post_migrate.connect(
            odtworz_widoki_po_migracji,
            sender=self,
            dispatch_uid="rozbieznosci_dyscyplin.odtworz_widoki",
        )
