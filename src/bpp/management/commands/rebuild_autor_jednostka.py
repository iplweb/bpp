from collections import defaultdict

import rollbar
import sentry_sdk
from django.core.management import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from bpp.models import Autor_Jednostka
from bpp.util import pbar
from bpp.zglaszanie_bledow import capture_message

#: Stała treść, bez liczb i ID: monitoring grupuje po treści, więc kolejne noce
#: wpadają do JEDNEGO wpisu. Liczba i ID wadliwych rekordów są w ``extra``.
KOMUNIKAT = "rebuild_autor_jednostka: baza odrzuciła zapis części rekordów"


class Command(BaseCommand):
    help = (
        "Przebudowuje przypisania autora do jednostek w całej bazie; "
        "wskazane uruchamianie raz na dobę"
    )

    # Pusty zapis odpala trigger ``bpp_autor_ustaw_jednostka_aktualna``, który
    # liczy Autor.aktualna_jednostka/aktualna_funkcja względem NOW(). Gdy
    # zatrudnienie kończy się z upływem czasu (bez edycji rekordu), tylko ta
    # komenda aktualizuje autora.
    def handle(self, *args, **options):
        wadliwe = defaultdict(list)
        wszystkich = 0

        for elem in pbar(Autor_Jednostka.objects.all()):
            wszystkich += 1
            try:
                # Osobna transakcja na rekord, a nie savepointy w jednej wspólnej:
                # trigger DEFERRED (jedno podstawowe miejsce pracy) zgłasza błąd
                # dopiero przy COMMIT i wycofałby przebudowę wszystkich.
                with transaction.atomic():
                    elem.save()
            except IntegrityError as e:
                # Np. CHECK ``poczatek_przed_koncem`` (NOT VALID): stary rekord
                # leży w bazie, ale nie daje się zapisać. Zbieramy do zbiorczego
                # zgłoszenia po pętli; danych nie poprawiamy — zrobi to człowiek.
                wadliwe[self._przyczyna(e)].append(elem.pk)

        if wadliwe:
            self._zglos(wadliwe, wszystkich)

    @staticmethod
    def _przyczyna(e):
        """Nazwa naruszonego constraintu albo (``RAISE`` z triggera) komunikat."""
        diag = getattr(e.__cause__, "diag", None)
        return (
            getattr(diag, "constraint_name", None)
            or getattr(diag, "message_primary", None)
            or str(e)
        )

    @staticmethod
    def _zglos(wadliwe, wszystkich):
        liczba = sum(len(ids) for ids in wadliwe.values())
        # ID jako napis, nie lista: Sentry obcina listy w ``extra`` do 10 pozycji.
        opis = {
            przyczyna: ", ".join(str(pk) for pk in ids)
            for przyczyna, ids in wadliwe.items()
        }

        capture_message(
            KOMUNIKAT,
            level="error",
            extra={
                "liczba_wadliwych": liczba,
                "liczba_wszystkich": wszystkich,
                "wadliwe": opis,
            },
        )
        # Proces zaraz się kończy, a oba SDK wysyłają w tle.
        sentry_sdk.flush(timeout=10)
        rollbar.wait()

        # Niezerowy kod wyjścia i pełna lista na stderr (log Ofelii); pozostałe
        # rekordy są już zapisane.
        szczegoly = "; ".join(f"{przyczyna}: {ids}" for przyczyna, ids in opis.items())
        raise CommandError(
            f"Nie przebudowano {liczba} z {wszystkich} powiązań autor-jednostka, "
            f"pozostałe zapisano. Popraw rekordy Autor_Jednostka o ID — {szczegoly}"
        )
