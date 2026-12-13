from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from polon2_client import PolonReloginRequired

from polon_api.models import (
    KOMUNIKAT_PONOWNE_LOGOWANIE,
    NiegotowePolaczenie,
    PolonToken,
    RodzajDanych,
)
from polon_api.pobieranie import (
    DOMYSLNY_ROZMIAR_STRONY,
    PobieranieJuzTrwa,
    pobierz_wszystko,
)


class Command(BaseCommand):
    help = (
        "Pobiera surowe dane z API POL-on 2 (pracownicy, projekty, patenty, "
        "osiągnięcia artystyczne) do tabeli rekordów POL-on — tokenem "
        "podanego użytkownika BPP. Użytkownik musi się wcześniej zalogować "
        "do POL-on w panelu (login + OTP) i wybrać instytucję."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--uzytkownik",
            required=True,
            help="Login użytkownika BPP, którego tokenem pobieramy.",
        )
        parser.add_argument(
            "--rodzaj",
            action="append",
            choices=list(RodzajDanych.values),
            help="Rodzaj danych; można podać kilka razy (domyślnie: wszystkie).",
        )
        parser.add_argument(
            "--rozmiar-strony", type=int, default=DOMYSLNY_ROZMIAR_STRONY
        )
        parser.add_argument(
            "--bez-szczegolow",
            action="store_true",
            help="Pracownicy: tylko lista, bez zapytań o szczegóły (zatrudnienia, "
            "oświadczenia o dyscyplinach i N, stopnie, funkcje).",
        )

    def handle(
        self,
        *args,
        uzytkownik=None,
        rodzaj=None,
        rozmiar_strony=None,
        bez_szczegolow=False,
        **kw,
    ):
        User = get_user_model()
        try:
            user = User.objects.get(username=uzytkownik)
        except User.DoesNotExist as e:
            raise CommandError(f"Brak użytkownika {uzytkownik!r}.") from e
        token = (
            PolonToken.objects.select_related("uczelnia")
            .filter(uzytkownik=user)
            .first()
        )
        if token is None:
            raise CommandError(
                f"Użytkownik {uzytkownik} nie jest połączony z POL-on — niech "
                "zaloguje się w panelu (POL-on API → Moje połączenie z POL-on)."
            )
        try:
            wyniki = pobierz_wszystko(
                token,
                rodzaje=rodzaj,
                rozmiar_strony=rozmiar_strony,
                szczegoly=not bez_szczegolow,
            )
        except (PobieranieJuzTrwa, NiegotowePolaczenie) as e:
            raise CommandError(str(e)) from e
        except PolonReloginRequired as e:
            raise CommandError(f"{KOMUNIKAT_PONOWNE_LOGOWANIE} ({e})") from e

        bledy = False
        for r, wynik in wyniki:
            if isinstance(wynik, Exception):
                bledy = True
                self.stderr.write(f"{r}: BŁĄD {wynik}")
            else:
                self.stdout.write(
                    f"{r}: {wynik.liczba_rekordow} rekordów "
                    f"({wynik.liczba_nowych} nowych, {wynik.liczba_zmienionych} "
                    f"zmienionych, pominięto {wynik.pominieto}, szczegóły: "
                    f"{wynik.liczba_szczegolow})"
                )
        if bledy:
            raise CommandError("Pobieranie z POL-on zakończone z błędami.")
