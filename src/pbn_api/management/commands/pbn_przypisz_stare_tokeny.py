"""Przypisz stare (jeden-na-konto) tokeny PBN do uczelni, po sprawdzeniu w PBN.

Do czasu wprowadzenia tokenów osobnych dla każdej uczelni konto miało jeden
token PBN. W instalacji z kilkoma uczelniami migracja nie wie, którą
aplikację PBN go wydała (drugie logowanie nadpisywało pierwsze), więc nie
przypisuje go nikomu. Ta komenda rozstrzyga to bez zgadywania: dla każdej
uczelni z konfiguracją PBN wysyła jedno zapytanie tylko-odczytowe ze starym
tokenem i przypisuje go tam, gdzie PBN go przyjmie.

Domyślnie tylko podgląd. Zapis dopiero z ``--zapisz``. Wartości tokenów nie
są nigdzie wypisywane. Konto, które ma już token dla danej uczelni, jest dla
niej pomijane (nowszy token z logowania wygrywa), także gdy zapisał go login
do PBN w trakcie działania komendy.

    uv run python src/manage.py pbn_przypisz_stare_tokeny            # podgląd
    uv run python src/manage.py pbn_przypisz_stare_tokeny --zapisz
"""

from django.core.management import BaseCommand, CommandError
from django.utils import timezone

from bpp.models import BppUser, PBNTokenUzytkownika, Uczelnia
from pbn_api.autoryzacja import sprawdz_token_w_uczelniach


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
        # Uczelnie, dla których konto ma JAKIKOLWIEK wiersz tokenu — także
        # nieczytelny tym kluczem — pomijamy: nowszy token wygrywa.
        zajete = set(konto.tokeny_pbn.values_list("uczelnia_id", flat=True))
        bez_tokenu = [u for u in uczelnie if u.pk not in zajete]
        if not bez_tokenu:
            return 0
        przyjmujace, niesprawdzone = sprawdz_token_w_uczelniach(bez_tokenu, token)
        for uczelnia in niesprawdzone:
            self.stdout.write(
                f"{konto.username}: nie udało się sprawdzić tokenu w PBN dla "
                f"uczelni {uczelnia.skrot} (brak odpowiedzi PBN) — spróbuj później."
            )
        if not przyjmujace:
            if not niesprawdzone:
                self.stdout.write(
                    f"{konto.username}: PBN nie przyjmuje starego tokenu dla "
                    "żadnej uczelni (wygasł albo unieważniony) — pomijam."
                )
            return 0
        przypisane = 0
        for uczelnia in przyjmujace:
            if not zapisz:
                self.stdout.write(
                    f"{konto.username}: stary token działa dla uczelni "
                    f"{uczelnia.skrot}."
                )
                przypisane += 1
                continue
            # get_or_create: login do PBN w trakcie działania komendy zapisał
            # już nowszy token — tego nie nadpisujemy. Data = teraz: PBN
            # właśnie potwierdził, że token działa (z datą starego tokenu
            # heurystyka PBN_TOKEN_HOURS_GRACE_TIME od razu uznałaby go za
            # wygasły i widoki PBN odmówiłyby pracy).
            _, utworzono = PBNTokenUzytkownika.objects.get_or_create(
                user=konto,
                uczelnia=uczelnia,
                defaults={
                    "token": token,
                    "updated": timezone.now(),
                },
            )
            self.stdout.write(
                f"{konto.username}: stary token działa dla uczelni "
                f"{uczelnia.skrot}"
                + (" — zapisuję." if utworzono else " — ma już nowszy, pomijam.")
            )
            przypisane += int(utworzono)
        konto.odswiez_tokeny_pbn()
        return przypisane
