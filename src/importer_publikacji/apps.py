from django.apps import AppConfig


class ImporterPublikacjiConfig(AppConfig):
    name = "importer_publikacji"
    verbose_name = "Importer publikacji"
    default_auto_field = "django.db.models.AutoField"

    def ready(self):
        from .providers import (  # noqa: F401
            bibtex,
            crossref,
            dspace,
            pbn,
            pdf,
            pubmed,
            www,
        )
