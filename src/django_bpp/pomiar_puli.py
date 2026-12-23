"""Pomiar czekania na wolne połączenie z puli (``DJANGO_BPP_DB_POOL``).

``django_bpp.pula_polaczen`` odzywa się dopiero, gdy żądanie czekało do końca
``DJANGO_BPP_DB_POOL_TIMEOUT`` i dostało 503. Tu widać wcześniejszy etap:
żądania jeszcze się udają, ale stoją w kolejce po połączenie.

Każdy proces appservera ma jeden wątek, który o pełnej minucie czyta liczniki
puli (``ConnectionPool.get_stats()``). Pula liczy je sama, więc pomiar nie bierze
połączenia i nie potrzebuje bazy. Wynik:

* linia INFO w logu — tylko za minutę, w której naprawdę czekano
  (``PROG_LOGU_MS``);
* ostrzeżenie do Sentry/GlitchTip — gdy czekanie przekracza ``PROG_MINUTY_MS``
  w każdej z ``MINUT_Z_RZEDU`` kolejnych minut.

Minuty sumujemy w cache (Redis), wspólnie dla procesów, a nie w pamięci
procesu: worker jest wymieniany po ok. 1000 żądań, więc pod obciążeniem — czyli
właśnie wtedy, gdy kolejka się tworzy — żyje krócej niż kilka minut.

Wątek uruchamia ``docker/appserver/gunicorn_conf.py`` (``BppServer.startup``),
czyli tylko appserver; Celery i ``manage.py`` tego pliku nie używają.
Jak czytać wyniki: ``docs/deweloper/pula-polaczen.md``.
"""

import logging
import threading
import time

import sentry_sdk
from django.conf import settings
from django.core.cache import cache
from django.db import DEFAULT_DB_ALIAS, connections

from django_bpp.pula_polaczen import OKRES_ZGLOSZEN

logger = logging.getLogger(__name__)

#: Krótszego łącznego czekania w minucie nie logujemy. Pula liczy jako czekanie
#: także otwarcie nowego połączenia (ok. 10 ms), co zdarza się po każdej
#: wymianie workera i przy każdym powiększeniu puli.
PROG_LOGU_MS = 100

#: Minuta jest „zatorem”, gdy żądania wszystkich procesów czekały w niej łącznie
#: co najmniej tyle — np. dziesięć żądań po pół sekundy.
PROG_MINUTY_MS = 5000

#: Tyle zatorów z rzędu daje ostrzeżenie. Zator po restarcie mija wcześniej.
MINUT_Z_RZEDU = 5

KLUCZ_MINUTY = "bpp:pula-polaczen:minuta"
KLUCZ_ZGLOSZENIA = "bpp:pula-polaczen:zgloszono-kolejke"

#: Jak długo cache trzyma sumy minuty: okno oceny i zapas.
WAZNOSC_MINUTY = (MINUT_Z_RZEDU + 5) * 60

#: Liczniki puli, które mierzymy (nazwy z ``psycopg_pool``).
WSZYSTKIE = "requests_num"
CZEKAJACE = "requests_queued"
CZAS_MS = "requests_wait_ms"
NIEOBSLUZONE = "requests_errors"
LICZNIKI = (WSZYSTKIE, CZEKAJACE, CZAS_MS, NIEOBSLUZONE)

#: Nazwa transakcji i fingerprint — stałe, bo treść ostrzeżenia zawiera liczby,
#: a bez tego każde byłoby w GlitchTipie osobnym wpisem.
TRANSAKCJA = "django_bpp.pomiar_puli"


def _sekundy(ms):
    return f"{ms / 1000:.1f}".replace(".", ",") + " s"


def _klucz(minuta, licznik):
    return f"{KLUCZ_MINUTY}:{minuta}:{licznik}"


def _dopisz_minute(minuta, przyrost):
    """Dolicz przyrost tego procesu do wspólnych sum danej minuty."""
    for licznik in LICZNIKI:
        klucz = _klucz(minuta, licznik)
        cache.add(klucz, 0, WAZNOSC_MINUTY)
        cache.incr(klucz, przyrost[licznik])


def _sumy_zatoru(minuta):
    """Sumy z ostatnich ``MINUT_Z_RZEDU`` minut albo ``None``, gdy choć jedna
    z nich nie była zatorem."""
    minuty = range(minuta - MINUT_Z_RZEDU + 1, minuta + 1)
    dane = cache.get_many([_klucz(m, x) for m in minuty for x in LICZNIKI])
    if any(dane.get(_klucz(m, CZAS_MS), 0) < PROG_MINUTY_MS for m in minuty):
        return None
    return {x: sum(dane.get(_klucz(m, x), 0) for m in minuty) for x in LICZNIKI}


def _ostrzez(sumy, rozmiar_puli):
    """Jedno ostrzeżenie na ``OKRES_ZGLOSZEN`` dla wszystkich procesów."""
    if not cache.add(KLUCZ_ZGLOSZENIA, 1, OKRES_ZGLOSZEN):
        return
    tresc = (
        f"Żądania czekają w kolejce po połączenie z bazą: od {MINUT_Z_RZEDU} minut "
        f"bez przerwy, {sumy[CZEKAJACE]} z {sumy[WSZYSTKIE]} pobrań połączenia "
        f"czekało łącznie {_sekundy(sumy[CZAS_MS])}, nie doczekało się "
        f"{sumy[NIEOBSLUZONE]}. Sprawdź, co zajmuje połączenia (wolne zapytania, "
        "roboty); jeśli ruch jest zwykły, a baza ma zapas, zwiększ "
        f"DJANGO_BPP_DB_POOL_MAX_SIZE (teraz {rozmiar_puli} na proces). Następne "
        f"ostrzeżenie najwcześniej za {OKRES_ZGLOSZEN // 60} min."
    )
    logger.warning(tresc)
    with sentry_sdk.new_scope() as scope:
        scope.set_transaction_name(TRANSAKCJA)
        scope.fingerprint = [TRANSAKCJA]
        sentry_sdk.capture_message(tresc, level="warning")


class PomiarPuli:
    """Wątek mierzący pulę tego procesu."""

    def __init__(self):
        self._koniec = threading.Event()
        self._pula = None
        self._poprzednie = {}
        # Daemon: nie wstrzymuje zakończenia procesu, nawet gdy cache nie odpowiada.
        self._watek = threading.Thread(
            target=self._petla, name="bpp-pomiar-puli", daemon=True
        )

    def start(self):
        self._watek.start()

    def zatrzymaj(self):
        """Poproś o ostatni pomiar i koniec; nie czeka na wątek."""
        self._koniec.set()

    def _petla(self):
        koniec = False
        while not koniec:
            # Pomiary o pełnych minutach zegara, żeby minuty różnych procesów
            # były tymi samymi minutami.
            minuta, sekunda = divmod(time.time(), 60)
            koniec = self._koniec.wait(60 - sekunda)
            try:
                self.zmierz(int(minuta))
            except Exception:
                # Pomiar jest pomocniczy: błąd (np. niedostępny cache) zostaje
                # w logu, a następna minuta próbuje od nowa.
                logger.exception("Nie udało się zmierzyć puli połączeń z bazą")

    def zmierz(self, minuta):
        """Zapisz, co pula naliczyła od poprzedniego pomiaru."""
        # Wprost ze słownika Django: ``connection.pool`` utworzyłoby pulę, a my
        # chcemy tylko popatrzeć na tę, której używają żądania (jeśli już jest).
        pula = connections[DEFAULT_DB_ALIAS]._connection_pools.get(DEFAULT_DB_ALIAS)
        if pula is None:
            return
        if pula is not self._pula:
            self._pula, self._poprzednie = pula, {}

        # Różnica zamiast ``pop_stats()``, które zerowałoby liczniki innym.
        stan = pula.get_stats()
        przyrost = {x: stan.get(x, 0) - self._poprzednie.get(x, 0) for x in LICZNIKI}
        self._poprzednie = stan

        if przyrost[CZAS_MS] < PROG_LOGU_MS and not przyrost[NIEOBSLUZONE]:
            return
        logger.info(
            "Czekanie na połączenie z bazą w ostatniej minucie: %s z %s pobrań "
            "czekało, łącznie %s, nie doczekało się %s; teraz pula %s/%s, "
            "wolnych %s, w kolejce %s",
            przyrost[CZEKAJACE],
            przyrost[WSZYSTKIE],
            _sekundy(przyrost[CZAS_MS]),
            przyrost[NIEOBSLUZONE],
            stan["pool_size"],
            stan["pool_max"],
            stan["pool_available"],
            stan["requests_waiting"],
        )
        _dopisz_minute(minuta, przyrost)
        if sumy := _sumy_zatoru(minuta):
            _ostrzez(sumy, stan["pool_max"])


def uruchom():
    """Uruchom pomiar w tym procesie; ``None``, gdy pula jest wyłączona."""
    if not settings.DATABASES[DEFAULT_DB_ALIAS].get("OPTIONS", {}).get("pool"):
        return None
    pomiar = PomiarPuli()
    pomiar.start()
    return pomiar
