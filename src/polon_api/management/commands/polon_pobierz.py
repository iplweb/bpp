from django.core.management.base import BaseCommand, CommandError
from polon2_client import PolonReloginRequired

from polon_api.models import (
    KOMUNIKAT_PONOWNE_LOGOWANIE,
    PolonPolaczenie,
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
        "osiągnięcia artystyczne) do tabeli rekordów POL-on. Wymaga "
        "wcześniejszego połączenia w panelu (login + OTP)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--uczelnia",
            help="Skrót uczelni (domyślnie: wszystkie połączone uczelnie).",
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
        uczelnia=None,
        rodzaj=None,
        rozmiar_strony=None,
        bez_szczegolow=False,
        **kw,
    ):
        polaczenia = PolonPolaczenie.objects.select_related("uczelnia")
        if uczelnia:
            polaczenia = polaczenia.filter(uczelnia__skrot=uczelnia)
        polaczenia = list(polaczenia)
        if not polaczenia:
            raise CommandError(
                "Brak połączeń z POL-on — połącz uczelnię w panelu administracyjnym."
            )

        bledy = False
        for polaczenie in polaczenia:
            if not polaczenie.gotowe:
                self.stderr.write(f"{polaczenie}: {polaczenie.status()}")
                bledy = True
                continue
            try:
                wyniki = pobierz_wszystko(
                    polaczenie,
                    rodzaje=rodzaj,
                    rozmiar_strony=rozmiar_strony,
                    szczegoly=not bez_szczegolow,
                )
            except PobieranieJuzTrwa as e:
                self.stderr.write(str(e))
                bledy = True
                continue
            except PolonReloginRequired as e:
                self.stderr.write(f"{polaczenie}: {KOMUNIKAT_PONOWNE_LOGOWANIE} ({e})")
                bledy = True
                continue
            for r, wynik in wyniki:
                if isinstance(wynik, Exception):
                    bledy = True
                    self.stderr.write(f"{polaczenie} / {r}: BŁĄD {wynik}")
                else:
                    self.stdout.write(
                        f"{polaczenie} / {r}: {wynik.liczba_rekordow} rekordów "
                        f"({wynik.liczba_nowych} nowych, pominięto "
                        f"{wynik.pominieto}, szczegóły: {wynik.liczba_szczegolow})"
                    )
        if bledy:
            raise CommandError("Pobieranie z POL-on zakończone z błędami.")
