"""Profil autora — widok ``Autor`` zawężony do treści jego podstrony.

Model proxy: istnieje po to, żeby moduł redagowania miał osobną tabelę
„Profile autorów” (``bpp.admin.profil_autora``) z polami podstrony autora,
bez danych kadrowych. Dane i historia zmian są te same co ``Autor``.
"""

from bpp.models.autor import Autor

__all__ = ["ProfilAutora"]


class ProfilAutora(Autor):
    class Meta:
        proxy = True
        app_label = "bpp"
        verbose_name = "profil autora"
        verbose_name_plural = "profile autorów"
        ordering = ["sort"]
        # Uprawnienia są wspólne z ``Autor`` (ProfilAutoraAdmin).
        default_permissions = ()
