"""Sprzątanie bazy po teście dopiero wtedy, gdy live server skończy żądania.

``live_server`` (pytest-django) obsługuje żądania w wątkach tego samego
procesu i jest session-scoped. Zamknięcie strony Playwrighta po teście nie
przerywa żądania, które serwer już obsługuje — np. podglądu wyników
multiseeka w ramce. Takie żądanie pisało do bazy W TRAKCIE lub PO flushu:
``BppMultiseekVisibility`` powstaje leniwie (``sort_order`` = max + 1), więc
część wierszy sprzed TRUNCATE znikała, a reszta powstawała od nowa
z numerami od 1. Gdy zdążyła przed zapamiętaniem S0
(``fixtures/selektywny_flush.py``), selektywne sprzątanie przywracało ją po
KAŻDYM następnym teście na tym workerze. Formularz wyszukiwarki brał jako
domyślne pierwsze pole wg ``sort_order`` (np. „Rok” z pustą wartością =
„rok równy None”), podgląd był pusty i ``test_wyrzuc`` padał razem
z rerunem — tylko na CI, gdzie wolniejsze maszyny poszerzają okno.

Dlatego teardown testu transakcyjnego (``_fixture_teardown`` w
``src/conftest.py``) czeka, aż serwer skończy obsługiwać rozpoczęte żądania.
Liczymy wywołania aplikacji WSGI, a nie wątki: wątek z połączeniem
keep-alive żyje dalej bez żadnego żądania. ``channels_live_server`` to
osobny proces Daphne — tego mechanizm nie obejmuje.

Moduł bez importów modeli — ładuje go ``src/conftest.py`` przed
``django.setup()`` (patrz ``fixtures/__init__.py``).
"""

import logging
import threading

from django.core.servers.basehttp import ThreadedWSGIServer
from django.test.testcases import LiveServerThread

logger = logging.getLogger(__name__)

# Żądanie wiszące dłużej niż to na pewno nie jest podglądem z poprzedniego
# testu; nie blokujemy przez nie całej suity.
LIMIT_CZEKANIA = 30


class _ZadaniaLiveServera:
    """Liczba żądań, które live server obsługuje w tej chwili."""

    def __init__(self):
        self._warunek = threading.Condition()
        self._w_toku = 0

    def poczatek(self):
        with self._warunek:
            self._w_toku += 1

    def koniec(self):
        with self._warunek:
            self._w_toku -= 1
            self._warunek.notify_all()

    def poczekaj(self, limit):
        """True, gdy w ciągu ``limit`` sekund serwer skończył wszystkie żądania."""
        with self._warunek:
            return self._warunek.wait_for(lambda: self._w_toku == 0, timeout=limit)


ZADANIA = _ZadaniaLiveServera()


def _zliczaj(aplikacja):
    def aplikacja_zliczajaca(environ, start_response):
        ZADANIA.poczatek()
        try:
            return aplikacja(environ, start_response)
        finally:
            ZADANIA.koniec()

    return aplikacja_zliczajaca


class ZliczajacyWSGIServer(ThreadedWSGIServer):
    def set_app(self, application):
        super().set_app(_zliczaj(application))


def zainstaluj():
    """Live server (``LiveServerThread``) zlicza obsługiwane żądania."""
    LiveServerThread.server_class = ZliczajacyWSGIServer


def poczekaj(limit=None):
    """Czekaj, aż live server skończy rozpoczęte żądania (najwyżej ``limit``
    sekund, domyślnie ``LIMIT_CZEKANIA``); po czasie tylko ostrzeżenie."""
    if limit is None:
        limit = LIMIT_CZEKANIA
    if not ZADANIA.poczekaj(limit):
        logger.warning(
            "Live server nadal obsługuje żądanie po %s s — sprzątam bazę mimo to",
            limit,
        )
