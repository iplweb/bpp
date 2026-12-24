"""Teardown testu nie sprząta bazy, dopóki live server obsługuje żądanie.

Żądanie rozpoczęte w trakcie testu (np. podgląd multiseeka w ramce) pisało
do bazy w trakcie flusha, a jego wiersze trafiały do stanu S0 selektywnego
sprzątania i psuły kolejne testy na tym samym workerze (``test_wyrzuc``).
Mechanizm opisuje ``src/fixtures/live_server_zadania.py``.
"""

import threading
import time
import urllib.request

from bpp.multiseek_registry.fields import JezykQueryObject
from fixtures import live_server_zadania


def test_teardown_czeka_na_zadanie_live_servera(live_server, monkeypatch):
    w_trakcie = threading.Event()
    po_przerwie = threading.Event()
    oryginal = JezykQueryObject.option_enabled

    def wolne(self, request=None):
        # Tylko pierwsze wywołanie: żądanie ma trwać, gdy test sprząta.
        if not w_trakcie.is_set():
            w_trakcie.set()
            time.sleep(1)
            po_przerwie.set()
        return oryginal(self, request)

    monkeypatch.setattr(JezykQueryObject, "option_enabled", wolne)

    def pobierz():
        with urllib.request.urlopen(live_server.url + "/multiseek/") as odpowiedz:
            odpowiedz.read()

    threading.Thread(target=pobierz, daemon=True).start()
    assert w_trakcie.wait(30)

    # To samo, co robi teardown testu transakcyjnego przed flushem.
    live_server_zadania.poczekaj()

    assert po_przerwie.is_set()
    assert live_server_zadania.ZADANIA.poczekaj(0)
