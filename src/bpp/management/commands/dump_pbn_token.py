"""Wypisz tokeny PBN użytkownika (osobne dla każdej uczelni) jako JSON.

Pomyślane jako jedna połowa pary z `load_pbn_token`, do przenoszenia
sesji PBN ze zdalnego (produkcyjnego) serwera na lokalny dev przez SSH:

    ssh prod "uv run python src/manage.py dump_pbn_token --user=foo" \\
        | uv run python src/manage.py load_pbn_token --user=foo

Format: ``{"username": ..., "tokeny": [{"uczelnia": <skrót>, "pbn_token":
..., "pbn_token_updated": <ISO albo null>}, ...]}`` — token PBN jest
wydawany w ramach aplikacji PBN konkretnej uczelni, więc każdy niesie
skrót swojej uczelni.
"""

import json
import sys

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Wypisz tokeny PBN wskazanego użytkownika jako JSON na stdout."

    def add_arguments(self, parser):
        parser.add_argument(
            "--user",
            required=True,
            help="username użytkownika BppUser, którego tokeny chcemy wyeksportować",
        )
        parser.add_argument(
            "--uczelnia",
            help="Skrót uczelni — wypisz tylko token dla jej aplikacji PBN.",
        )
        parser.add_argument(
            "--allow-empty",
            action="store_true",
            help=(
                "Nie traktuj braku tokenów jako błąd. Bez tej flagi komenda "
                "kończy się błędem, gdy użytkownik nie ma żadnego tokenu."
            ),
        )

    def handle(self, *args, **options):
        User = get_user_model()
        username = options["user"]

        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist as e:
            raise CommandError(f"Użytkownik {username!r} nie istnieje") from e

        wiersze = user.tokeny_pbn.select_related("uczelnia").order_by("uczelnia__pk")
        if options["uczelnia"]:
            wiersze = wiersze.filter(uczelnia__skrot=options["uczelnia"])
        tokeny = [
            {
                "uczelnia": str(w.uczelnia.skrot),
                "pbn_token": str(w.token),
                "pbn_token_updated": (
                    w.updated.isoformat() if w.updated is not None else None
                ),
            }
            for w in wiersze
            if w.token
        ]

        if not tokeny and not options["allow_empty"]:
            raise CommandError(
                f"Użytkownik {username!r} nie ma ustawionego tokenu PBN"
                + (
                    f" dla uczelni {options['uczelnia']!r}"
                    if options["uczelnia"]
                    else ""
                )
                + ". Użyj --allow-empty, jeśli chcesz wyeksportować pustą listę."
            )

        json.dump({"username": user.username, "tokeny": tokeny}, sys.stdout)
        sys.stdout.write("\n")
