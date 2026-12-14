from django.apps import AppConfig


class DspaceApiConfig(AppConfig):
    name = "dspace_api"
    verbose_name = "DSpace API"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django_softdelete.signals import post_restore, post_soft_delete

        from dspace_api import wycofanie

        post_soft_delete.connect(
            wycofanie.on_post_soft_delete,
            dispatch_uid="dspace_api.wycofanie.post_soft_delete",
        )
        post_restore.connect(
            wycofanie.on_post_restore,
            dispatch_uid="dspace_api.wycofanie.post_restore",
        )
