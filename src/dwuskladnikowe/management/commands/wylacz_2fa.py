from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from dwuskladnikowe.logika import wylacz


class Command(BaseCommand):
    help = (
        "Wyłącza logowanie dwuskładnikowe konta — gdy użytkownik stracił "
        "telefon, klucz i kody zapasowe, a nie ma innego administratora."
    )

    def add_arguments(self, parser):
        parser.add_argument("login")

    def handle(self, *args, login, **options):
        User = get_user_model()
        try:
            user = User.objects.get_by_natural_key(login)
        except User.DoesNotExist as e:
            raise CommandError(f"Nie ma użytkownika „{login}”.") from e
        if wylacz(user):
            self.stdout.write(f"Wyłączono logowanie dwuskładnikowe konta „{login}”.")
        else:
            self.stdout.write(f"Konto „{login}” nie miało włączonego 2FA.")
