"""Wczytaj tokeny PBN użytkownika z JSON-a na stdin.

Druga połowa pary z `dump_pbn_token`. Czyta JSON wyprodukowany przez
`dump_pbn_token` ze stdin i zapisuje tokeny lokalnemu użytkownikowi —
każdy dla lokalnej uczelni o tym samym skrócie.

    ssh prod "uv run python src/manage.py dump_pbn_token --user=foo" \\
        | uv run python src/manage.py load_pbn_token --user=foo

Starego formatu (jeden ``pbn_token`` bez uczelni) nie wczytujemy — nie
wiadomo, dla której aplikacji PBN był wydany. Do przenoszenia z serwerów
na starszych wersjach służy ``pbn_konfiguracja_z_serwera``.
"""

import json
import sys

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils.dateparse import parse_datetime

from bpp.models import Uczelnia


class Command(BaseCommand):
    help = (
        "Wczytaj tokeny PBN ze stdin (JSON z dump_pbn_token) i przypisz je "
        "wskazanemu użytkownikowi, dla uczelni o tych samych skrótach."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--user",
            help=(
                "username lokalnego użytkownika BppUser, któremu ustawić tokeny. "
                "Jeśli nie podany, użyty zostanie username z payloadu."
            ),
        )
        parser.add_argument(
            "--uczelnia",
            help="Skrót uczelni — wczytaj tylko jej token.",
        )
        parser.add_argument(
            "--from-file",
            help="Wczytaj JSON z pliku zamiast ze stdin.",
        )

    def handle(self, *args, **options):
        payload = self._wczytaj(options)
        username = options["user"] or payload["username"]
        User = get_user_model()
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist as e:
            raise CommandError(f"Lokalny użytkownik {username!r} nie istnieje") from e

        zapisane = 0
        for wpis in payload["tokeny"]:
            if options["uczelnia"] and wpis.get("uczelnia") != options["uczelnia"]:
                continue
            zapisane += self._zapisz(user, wpis)

        if not zapisane:
            raise CommandError("Nie zapisano żadnego tokenu PBN.")

    def _wczytaj(self, options):
        if options["from_file"]:
            with open(options["from_file"]) as f:
                raw = f.read()
        else:
            raw = sys.stdin.read()

        if not raw.strip():
            raise CommandError("Brak danych na wejściu (pusty stdin / plik).")

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as e:
            raise CommandError(f"Nieprawidłowy JSON na wejściu: {e}") from e

        if "tokeny" not in payload and "pbn_token" in payload:
            raise CommandError(
                "To zrzut w starym formacie (jeden token bez uczelni) — nie "
                "wiadomo, dla której aplikacji PBN go wydano. Użyj "
                "pbn_konfiguracja_z_serwera albo zaloguj się do PBN lokalnie."
            )
        for key in ("username", "tokeny"):
            if key not in payload:
                raise CommandError(
                    f"Brakujące pole {key!r} w payloadzie. Czy źródłem był "
                    "dump_pbn_token?"
                )
        return payload

    def _zapisz(self, user, wpis) -> int:
        skrot = wpis.get("uczelnia")
        uczelnia = Uczelnia.objects.filter(skrot=skrot).first()
        if uczelnia is None:
            self.stderr.write(
                f"Pomijam token dla uczelni {skrot!r} — nie ma jej w lokalnej bazie."
            )
            return 0
        updated_raw = wpis.get("pbn_token_updated")
        updated = parse_datetime(updated_raw) if updated_raw else None
        if updated_raw and updated is None:
            raise CommandError(
                f"Nie udało się sparsować pbn_token_updated={updated_raw!r}"
            )
        # Przeniesienie tokenu to nie „zalogowanie” — bez
        # autoryzacja.zapisz_token, czyli bez ruszania kolejki eksportu.
        user.zapisz_pbn_token(uczelnia, wpis.get("pbn_token") or "", updated)
        self.stdout.write(
            self.style.SUCCESS(
                f"Ustawiono token PBN dla {user.username}, uczelnia {skrot} "
                f"(updated={updated.isoformat() if updated else 'None'})"
            )
        )
        return 1
