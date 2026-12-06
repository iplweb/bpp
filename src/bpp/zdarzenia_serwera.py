"""Znaczniki życia serwera aplikacji w monitoringu (GlitchTip/Rollbar).

Trzy komunikaty INFO: start kontenera, pierwszy worker przyjmuje połączenia,
serwer dostał sygnał zatrzymania. Nic tu nie sprawdza, czy serwer działa — od
tego jest healthcheck Dockera.

Teksty są stałe, bez wersji i nazwy hosta (te są w tagach), a zdarzenie ma
stały ``fingerprint`` i nazwę transakcji: kolejne starty trafiają do jednego
wpisu w monitoringu i nie odpalają alertu „nowy błąd”. Sama treść nie
wystarcza: sentry-sdk 3 traktuje każde zapytanie SQL jako span i bez jawnej
nazwy transakcji zdarzenie dostaje treść ostatniego zapytania, po której
GlitchTip grupuje (culprit) — każda zmiana zapytań startowych dawała nowy wpis.
"""

import rollbar
import sentry_sdk

from bpp.zglaszanie_bledow import capture_message, rollbar_skonfigurowany
from django_bpp.version import VERSION

STARTUJE = "Serwer startuje"
PRZYJMUJE_POLACZENIA = "Serwer przyjmuje połączenia"
WYLACZA_SIE = "Serwer wyłącza się"

#: Stała nazwa transakcji i początek fingerprintu zdarzeń życia serwera.
TRANSAKCJA = "bpp.zdarzenia_serwera"


def zglos(komunikat, *, limit_wysylki=5):
    """Wyślij komunikat INFO i poczekaj, aż wyjdzie (proces może się kończyć)."""
    with sentry_sdk.new_scope() as scope:
        scope.set_transaction_name(TRANSAKCJA)
        scope.fingerprint = [TRANSAKCJA, komunikat]
        # `release` jest też w zdarzeniu Sentry; tag widzi również Rollbar.
        capture_message(komunikat, level="info", tags={"wersja_bpp": VERSION})
    sentry_sdk.flush(timeout=limit_wysylki)
    if rollbar_skonfigurowany():
        rollbar.wait()
