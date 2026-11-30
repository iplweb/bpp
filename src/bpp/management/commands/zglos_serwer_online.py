import time
import urllib.error
import urllib.request

import rollbar
import sentry_sdk
from django.core.management import BaseCommand

from bpp.zglaszanie_bledow import capture_message
from django_bpp.version import VERSION

#: Stałe teksty, bez wersji i nazwy hosta: monitoring grupuje po treści, więc
#: wszystkie starty wpadają do JEDNEGO wpisu. Wersja i host są w tagach;
#: zmienny tekst dawałby „nowy błąd” (i alert) przy każdym wdrożeniu.
ONLINE = "Serwer online"
NIE_ODPOWIADA = "Serwer nie odpowiada po starcie"


class Command(BaseCommand):
    help = (
        "Czeka, aż serwer aplikacji zacznie odpowiadać, i zgłasza to do "
        "GlitchTipa/Rollbara (znacznik wdrożenia na osi czasu błędów)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--url", default="http://127.0.0.1:8000/health/")
        parser.add_argument("--limit", type=float, default=120, help="sekundy")
        parser.add_argument(
            "--start",
            type=float,
            help="czas startu kontenera (epoch), do policzenia czasu rozruchu",
        )

    def handle(self, *args, url, limit, start, **options):
        online, opis = self._czekaj(url, limit)
        extra = {"health": opis}
        if start is not None:
            extra["sekund_od_startu_kontenera"] = round(time.time() - start, 1)

        capture_message(
            ONLINE if online else NIE_ODPOWIADA,
            level="info" if online else "error",
            extra=extra,
            # `release` jest też w zdarzeniu Sentry; tag widzi również Rollbar.
            tags={"wersja_bpp": VERSION},
        )
        # Proces zaraz się kończy, a oba SDK wysyłają w tle.
        sentry_sdk.flush(timeout=10)
        rollbar.wait()
        self.stdout.write(ONLINE if online else NIE_ODPOWIADA)

    @staticmethod
    def _czekaj(url, limit):
        koniec = time.monotonic() + limit
        while True:
            try:
                with urllib.request.urlopen(url, timeout=5) as odpowiedz:
                    return True, str(odpowiedz.status)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                # Serwer jeszcze wstaje (odmowa połączenia) albo /health/
                # oddaje 503 — próbujemy do upływu limitu.
                opis = str(e)
            if time.monotonic() >= koniec:
                return False, opis
            time.sleep(1)
