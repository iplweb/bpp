"""Znaczniki życia serwera aplikacji w monitoringu (GlitchTip/Rollbar).

Trzy komunikaty INFO: start kontenera, pierwszy worker przyjmuje połączenia,
serwer dostał sygnał zatrzymania. Nic tu nie sprawdza, czy serwer działa — od
tego jest healthcheck Dockera.

Teksty są stałe, bez wersji i nazwy hosta (te są w tagach): monitoring grupuje
po treści, więc kolejne starty nie tworzą nowych wpisów ani alertów.
"""

import rollbar
import sentry_sdk

from bpp.zglaszanie_bledow import capture_message, rollbar_skonfigurowany
from django_bpp.version import VERSION

STARTUJE = "Serwer startuje"
PRZYJMUJE_POLACZENIA = "Serwer przyjmuje połączenia"
WYLACZA_SIE = "Serwer wyłącza się"


def zglos(komunikat, *, limit_wysylki=5):
    """Wyślij komunikat INFO i poczekaj, aż wyjdzie (proces może się kończyć)."""
    # `release` jest też w zdarzeniu Sentry; tag widzi również Rollbar.
    capture_message(komunikat, level="info", tags={"wersja_bpp": VERSION})
    sentry_sdk.flush(timeout=limit_wysylki)
    if rollbar_skonfigurowany():
        rollbar.wait()
