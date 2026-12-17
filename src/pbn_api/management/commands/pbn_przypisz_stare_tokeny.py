"""Przypisz stare (jeden-na-konto) tokeny PBN do uczelni, po sprawdzeniu w PBN.

Do czasu wprowadzenia tokenów osobnych dla każdej uczelni konto miało jeden
token PBN. W instalacji z kilkoma uczelniami migracja nie wie, którą
aplikację PBN go wydała (drugie logowanie nadpisywało pierwsze), więc nie
przypisuje go nikomu. Ta komenda rozstrzyga to bez zgadywania: dla każdej
uczelni z konfiguracją PBN wysyła jedno zapytanie tylko-odczytowe ze starym
tokenem i przypisuje go tam, gdzie PBN go przyjmie.

Domyślnie tylko podgląd. Zapis dopiero z ``--zapisz``. Wartości tokenów nie
są nigdzie wypisywane. Konto, które ma już token dla danej uczelni, jest dla
niej pomijane (nowszy token z logowania wygrywa).

    uv run python src/manage.py pbn_przypisz_stare_tokeny            # podgląd
    uv run python src/manage.py pbn_przypisz_stare_tokeny --zapisz
"""

from django.core.management import BaseCommand, CommandError

from bpp.models import BppUser, Uczelnia
from pbn_api.autoryzacja import uczelnie_przyjmujace_token


class Command(BaseCommand):
    help = (
        "Przypisuje stare tokeny PBN użytkowników (sprzed tokenów osobnych dla "
        "każdej uczelni) do uczelni, których aplikacja PBN je przyjmuje. "
        "Domyślnie podgląd; zapis z --zapisz."
    )

    def add_arguments(self, parser):
        parser.add_argument("--user", default=None, help="Tylko to konto (login).")
        parser.add_argument(
            "--uczelnia", default=None, help="Tylko ta uczelnia (skrót)."
        )
        parser.add_argument(
            "--zapisz",
            action="store_true",
            help="Zapisz przypisania (bez tej flagi: tylko podgląd).",
        )

    def handle(self, *args, **o):
        uczelnie = Uczelnia.objects.exclude(pbn_app_name="").order_by("pk")
        if o["uczelnia"]:
            uczelnie = uczelnie.filter(skrot=o["uczelnia"])
        uczelnie = [u for u in uczelnie if u.pbn_app_token]
        if not uczelnie:
            raise CommandError("Brak uczelni ze skonfigurowaną aplikacją PBN.")

        konta = BppUser.objects.exclude(stary_pbn_token="").order_by("username")
        if o["user"]:
            konta = konta.filter(username=o["user"])

        przypisane = 0
        for konto in konta:
            przypisane += self._konto(konto, uczelnie, o["zapisz"])

        tryb = "Zapisano" if o["zapisz"] else "Do zapisania (podgląd, bez --zapisz)"
        self.stdout.write(self.style.SUCCESS(f"{tryb}: {przypisane} przypisań."))

    def _konto(self, konto, uczelnie, zapisz) -> int:
        token = konto.stary_pbn_token
        if not token:
            # Niepusty w bazie, ale nie do odszyfrowania tym kluczem.
            self.stdout.write(
                f"{konto.username}: stary token zaszyfrowany innym kluczem — pomijam."
            )
            return 0
        bez_tokenu = [u for u in uczelnie if not konto.pbn_token_dla(u)]
        if not bez_tokenu:
            return 0
        przyjmujace = uczelnie_przyjmujace_token(bez_tokenu, token)
        if not przyjmujace:
            self.stdout.write(
                f"{konto.username}: PBN nie przyjmuje starego tokenu dla żadnej "
                "uczelni (wygasł albo unieważniony) — pomijam."
            )
            return 0
        for uczelnia in przyjmujace:
            self.stdout.write(
                f"{konto.username}: stary token działa dla uczelni "
                f"{uczelnia.skrot}" + (" — zapisuję." if zapisz else ".")
            )
            if zapisz:
                # Data = teraz: PBN właśnie potwierdził, że token działa.
                konto.zapisz_pbn_token(uczelnia, token)
        return len(przyjmujace)
