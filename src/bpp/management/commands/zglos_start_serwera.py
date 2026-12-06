from django.core.management import BaseCommand

from bpp.zdarzenia_serwera import STARTUJE, zglos


class Command(BaseCommand):
    help = "Zgłasza do GlitchTipa/Rollbara (INFO), że kontener serwera startuje."

    # Wołane przed migracjami: baza może być jeszcze w starym kształcie.
    requires_system_checks = []

    def handle(self, *args, **options):
        zglos(STARTUJE)
        self.stdout.write(STARTUJE)
