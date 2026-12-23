from django.apps import AppConfig


class DwuskladnikoweConfig(AppConfig):
    name = "dwuskladnikowe"
    verbose_name = "Logowanie dwuskładnikowe"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.contrib.auth.signals import user_logged_in

        from dwuskladnikowe.logowanie import po_zalogowaniu

        user_logged_in.connect(
            po_zalogowaniu, dispatch_uid="dwuskladnikowe.po_zalogowaniu"
        )
