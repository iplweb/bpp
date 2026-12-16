from django.apps import AppConfig


class DeduplikatorAutorowConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "deduplikator_autorow"

    def ready(self):
        from django_softdelete.signals import post_soft_delete

        from bpp.models import Autor
        from deduplikator_autorow import receivers

        post_soft_delete.connect(
            receivers.usun_pary_autora_z_kosza,
            sender=Autor,
            dispatch_uid="deduplikator_autorow.usun_pary_autora_z_kosza",
        )
