from django.apps import AppConfig


class PolonApiConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "polon_api"
    verbose_name = "POL-on API"

    def ready(self):
        # Historia zmian rekordów POL-on (nowa wersja tylko przy faktycznej
        # zmianie danych — patrz ``polon_api.pobieranie``). Jawnie, zanim
        # admin zarejestruje model automatycznie (``MODELE_Z_HISTORIA``):
        # hurtowy zapis wersji potrzebuje wpisu w ``POLA_POZA_WERSJA``.
        from bpp.wersjonowanie import zarejestruj_wersjonowanie

        zarejestruj_wersjonowanie(self.get_model("PolonRekord"))
