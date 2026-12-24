"""Statystyki cache'a publicznych stron dla anonimów (``cache_publiczny``).

Pokazuje dla ostatnich dni:

* per host — ile żądań anonimów trafiło w gotową stronę (HIT), a ile
  trzeba było wyrenderować (MISS),
* które modele unieważniały cały cache i ile razy (generacja jest wspólna
  dla wszystkich uczelni na serwerze, więc częste unieważnienia z jednej
  uczelni zerują cache wszystkim).

Liczniki są w Redisie (``CACHES["default"]``); polecenie wymaga backendu
``django-redis``, bo tylko on potrafi wyliczyć klucze.
"""

import datetime
from collections import defaultdict

from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError

from bpp.views.cache_publiczny import HIT, MISS, PREFIKS_STATYSTYK


def rozbierz_klucz(klucz):
    """``(dzien, "host", host, rodzaj)`` albo ``(dzien, "bump", model)``.

    Host może zawierać dwukropek (port), więc rodzaj bierzemy z końca.
    Zwraca ``None`` dla klucza o nieznanym kształcie.
    """
    if not klucz.startswith(PREFIKS_STATYSTYK + ":"):
        return None
    reszta = klucz[len(PREFIKS_STATYSTYK) + 1 :].split(":")
    if len(reszta) < 3:
        return None
    try:
        dzien = datetime.date.fromisoformat(reszta[0])
    except ValueError:
        return None
    if reszta[1] == "host" and len(reszta) >= 4 and reszta[-1] in (HIT, MISS):
        return dzien, "host", ":".join(reszta[2:-1]), reszta[-1]
    if reszta[1] == "bump":
        return dzien, "bump", ":".join(reszta[2:])
    return None


def zbierz(klucze_i_wartosci, od_dnia):
    """Zsumuj liczniki od ``od_dnia`` włącznie.

    Zwraca ``(hosty, bumpy)``: ``hosty[(dzien, host)] = {"hit": n, "miss": n}``,
    ``bumpy[(dzien, model)] = n``.
    """
    hosty = defaultdict(lambda: {HIT: 0, MISS: 0})
    bumpy = defaultdict(int)
    for klucz, wartosc in klucze_i_wartosci:
        rozebrany = rozbierz_klucz(klucz)
        if rozebrany is None or rozebrany[0] < od_dnia:
            continue
        if rozebrany[1] == "host":
            dzien, _, host, rodzaj = rozebrany
            hosty[(dzien, host)][rodzaj] += int(wartosc or 0)
        else:
            dzien, _, model = rozebrany
            bumpy[(dzien, model)] += int(wartosc or 0)
    return hosty, bumpy


class Command(BaseCommand):
    help = "Trafienia/chybienia cache'a stron publicznych i przyczyny unieważnień"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dni", type=int, default=7, help="Ile ostatnich dni pokazać (7)."
        )

    def handle(self, *args, dni, **options):
        if not hasattr(cache, "iter_keys"):
            raise CommandError(
                "Backend cache'a nie potrafi wyliczyć kluczy (potrzebny "
                "django-redis). Na dev/test (DummyCache) statystyk nie ma."
            )

        klucze = list(cache.iter_keys(f"{PREFIKS_STATYSTYK}:*"))
        wartosci = cache.get_many(klucze) if klucze else {}
        od_dnia = datetime.date.today() - datetime.timedelta(days=dni - 1)
        hosty, bumpy = zbierz(wartosci.items(), od_dnia)

        if not hosty and not bumpy:
            self.stdout.write(f"Brak statystyk z ostatnich {dni} dni.")
            return

        self.stdout.write(
            "Dzień        Host                                HIT    MISS   HIT%"
        )
        for (dzien, host), licz in sorted(hosty.items()):
            razem = licz[HIT] + licz[MISS]
            procent = 100 * licz[HIT] / razem if razem else 0
            self.stdout.write(
                f"{dzien}  {host:<34} {licz[HIT]:>6} {licz[MISS]:>7} {procent:5.1f}"
            )

        self.stdout.write("")
        self.stdout.write("Dzień        Unieważnienia cache'a (model → liczba)")
        for (dzien, model), liczba in sorted(bumpy.items()):
            self.stdout.write(f"{dzien}  {model:<40} {liczba:>6}")
