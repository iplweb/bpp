"""Odśwież słowniki osiągnięć artystycznych z publicznego API POL-on."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from osiagniecia_artystyczne.slowniki import (
    BladPobieraniaSlownikow,
    modele_biezace,
    pobierz_z_polon,
    wczytaj_kopie,
    zastosuj,
)


class Command(BaseCommand):
    help = (
        "Pobiera z POL-on (publiczne słowniki modułu osiągnięć artystycznych, "
        "bez logowania) rodzaje i typy osiągnięć, zasięgi oraz kraje i "
        "aktualizuje je w BPP."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--z-kopii",
            action="store_true",
            help="Nie łącz się z POL-on — wczytaj kopię dołączoną do BPP.",
        )

    def handle(self, *args, z_kopii=False, **options):
        if z_kopii:
            dane = wczytaj_kopie()
        else:
            try:
                dane = pobierz_z_polon()
            except BladPobieraniaSlownikow as e:
                raise CommandError(str(e)) from e
        with transaction.atomic():
            wynik = zastosuj(dane, modele_biezace())
        self.stdout.write(str(wynik))
