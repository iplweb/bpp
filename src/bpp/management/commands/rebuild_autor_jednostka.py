from collections import defaultdict

import rollbar
import sentry_sdk
from django.core.management import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from bpp.models import Autor, Autor_Jednostka
from bpp.util import pbar
from bpp.views.cache_publiczny import (
    uniewaznij_cache_publiczny,
    wstrzymaj_uniewaznianie,
)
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

        # Każdy zapis poniżej to osobna transakcja, a każda transakcja
        # zapisująca ``Autor_Jednostka`` unieważnia CAŁY publiczny cache stron.
        # Przy ~89 tys. powiązań cache był czyszczony ~89 tys. razy na noc,
        # choć zwykle nic widocznego się nie zmienia. Wstrzymujemy więc
        # unieważnienia na czas pętli i robimy JEDNO na końcu — tylko gdy
        # trigger faktycznie zmienił komuś aktualną jednostkę lub funkcję.
        przed = self._aktualne_jednostki()
        try:
            with wstrzymaj_uniewaznianie():
                for elem in pbar(Autor_Jednostka.objects.all()):
                    wszystkich += 1
                    try:
                        # Osobna transakcja na rekord, a nie savepointy w jednej
                        # wspólnej: trigger DEFERRED (jedno podstawowe miejsce
                        # pracy) zgłasza błąd dopiero przy COMMIT i wycofałby
                        # przebudowę wszystkich.
                        with transaction.atomic():
                            elem.save()
                    except IntegrityError as e:
                        # Np. CHECK ``poczatek_przed_koncem`` (NOT VALID): stary
                        # rekord leży w bazie, ale nie daje się zapisać. Zbieramy
                        # do zbiorczego zgłoszenia po pętli; danych nie
                        # poprawiamy — zrobi to człowiek.
                        wadliwe[self._przyczyna(e)].append(elem.pk)
        finally:
            # Także po przerwanym przebiegu: zapisy sprzed błędu są już
            # zatwierdzone, więc cache musi o nich wiedzieć.
            if self._aktualne_jednostki() != przed:
                uniewaznij_cache_publiczny(sender=Autor)

        if wadliwe:
            self._zglos(wadliwe, wszystkich)

    @staticmethod
    def _aktualne_jednostki():
        """Stan liczony przez trigger: ``{autor_id: (jednostka, funkcja)}``."""
        return {
            pk: (jednostka_id, funkcja_id)
            for pk, jednostka_id, funkcja_id in Autor.objects.values_list(
                "pk", "aktualna_jednostka_id", "aktualna_funkcja_id"
            )
        }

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
