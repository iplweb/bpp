from django.conf import settings
from django.core.management.base import CommandError
from django.core.management.commands.sendtestemail import (
    Command as SendTestEmailCommand,
)

from bpp.poczta import wyslij_szablon


class Command(SendTestEmailCommand):
    def add_arguments(self, parser):
        super().add_arguments(parser)
        parser.add_argument(
            "--uczelnia",
            metavar="SKROT",
            help=(
                "Wyślij jako ta uczelnia: nadawca DEFAULT_FROM_EMAIL_<SKROT> "
                "i serwer EMAIL_URL_<SKROT> (FD#672)."
            ),
        )

    def _uczelnia(self, skrot):
        if not skrot:
            return None
        from bpp.models import Uczelnia

        try:
            return Uczelnia.global_objects.get(skrot__iexact=skrot)
        except Uczelnia.DoesNotExist as e:
            raise CommandError(f"Nie ma uczelni o skrócie {skrot!r}") from e

    def handle(self, *args, **kwargs):
        uczelnia = self._uczelnia(kwargs.get("uczelnia"))
        context = {"message": "If you're reading this, it was successful."}

        def wyslij(odbiorcy):
            wyslij_szablon(uczelnia, "test_email", odbiorcy, context)

        wyslij(kwargs["email"])

        if kwargs["managers"]:
            if not settings.MANAGERS:
                return
            if not all(
                isinstance(a, (list, tuple)) and len(a) == 2 for a in settings.MANAGERS
            ):
                raise ValueError("The MANAGERS setting must be a list of 2-tuples.")

            wyslij(settings.MANAGERS)

        if kwargs["admins"]:
            if not settings.ADMINS:
                return
            if not all(
                isinstance(a, (list, tuple)) and len(a) == 2 for a in settings.ADMINS
            ):
                raise ValueError("The ADMINS setting must be a list of 2-tuples.")

            wyslij(settings.ADMINS)
