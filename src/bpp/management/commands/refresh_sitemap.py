"""Mapy strony wszystkich uczelni (``django_bpp.mapy_strony``).

Zastępuje komendę o tej samej nazwie z ``static_sitemaps`` — tę woła co noc
bpp-deploy. ``bpp`` musi stać w ``INSTALLED_APPS`` przed ``static_sitemaps``.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Zapisuje mapy strony (sitemap) — osobną dla każdej uczelni."

    def handle(self, *args, **options):
        if not settings.ENABLE_SITEMAPS:
            raise CommandError(
                "Mapy strony są wyłączone (DJANGO_BPP_ENABLE_SITEMAPS=False)."
            )
        # Dopiero tutaj: static_sitemaps czyta przy imporcie ustawienia,
        # których przy wyłączonych mapach nie ma.
        from django_bpp.mapy_strony import GeneratorMap

        GeneratorMap(options["verbosity"]).write()
