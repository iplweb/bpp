"""Gunicorn config dla ASGI appservera BPP (UvicornWorker).

Cel: ograniczyć nieograniczony wzrost RSS pojedynczego, nigdy-nierecyklowanego
procesu uvicorn. uvicorn uruchamiany samodzielnie nie ma odpowiednika
``--max-requests``, więc wolne wycieki i fragmentacja glibc malloc kumulują się
przez cały czas życia procesu (obserwowane ~1.5 GB RSS). gunicorn jako lekki
master z workerem uvicorn recykluje workera po N żądaniach, oddając pamięć do
OS — RSS dostaje pułap zamiast rosnąć monotonicznie.

Mechanika recyklingu (max_requests) — uczciwie, bez upiększeń:
- worker obsługuje swoje OSTATNIE żądanie, potem proces wychodzi; master od
  razu odradza nowego. To NIE jest blue-green „nowy wstaje zanim stary padnie".
- Socket nasłuchowy trzyma master i współdzieli z workerami, więc przychodzące
  połączenia HTTP czekają w backlogu (nie ma odrzuconych) — co najwyżej krótki
  skok latencji w oknie restartu.
- ⚠️ AKTYWNE WEBSOCKETY na recyklowanym workerze SĄ ZRYWANE. Appserver serwuje
  /asgi/notifications/ (channels) z tego samego ASGI-app, więc każdy recykling
  rozłącza podłączonych klientów (front auto-reconnectuje). Przy 1 workerze
  recykluje się ~co max_requests żądań HTTP — jeśli reconnecty są uciążliwe,
  podnieś GUNICORN_MAX_REQUESTS (rzadszy recykling) albo daj 2+ workery
  (rozłączani tylko klienci akurat recyklowanego workera).

Dev (ENABLE_AUTORELOAD_ON_CODE_CHANGE=1) NIE używa tego configu — tam entrypoint
zostaje na ``uvicorn --reload``. Ten config dotyczy tylko gałęzi produkcyjnej.
"""

import asyncio
import logging
import multiprocessing
import os
import sys

from gunicorn.arbiter import Arbiter
from uvicorn.server import Server
from uvicorn_worker import UvicornWorker

# Liczba workerów. Domyślnie 1 — zachowuje dotychczasowe single-process
# zachowanie uvicorna (mniejsze zużycie RAM). Override przez WEB_CONCURRENCY.
# Master gunicorna jest lekki i recykluje każdego workera niezależnie.
workers = int(os.environ.get("WEB_CONCURRENCY", "1"))

# Limit równoległości — PER WORKER. Bez niego uvicorn przyjmuje dowolnie wiele
# równoległych żądań, a każde trzyma własne połączenie z PostgreSQL: scraper
# z ~7 tys. IP spiętrzył je ponad max_connections i baza odpowiadała
# „too many clients" wszystkim, łącznie z celery (publikacje.up.lublin.pl,
# 2026-09-27). Ponad limit uvicorn od razu oddaje 503 zamiast kolejkować.
#
# Liczone są POŁĄCZENIA, łącznie z tym, które właśnie przyszło — limit N
# przepuszcza N-1 równoległych żądań (sprawdzone: przy 4 z 8 naraz przeszły 3).
# Liczą się też otwarte WebSockety
# (/asgi/notifications/), stąd zapas ponad globalny limit nginksa w bpp-deploy.
# Sufit połączeń do bazy z appservera ≈ limit × WEB_CONCURRENCY; musi zostać
# poniżej max_connections PostgreSQL z miejscem na celery/authserver.
#
# Nazwa celowo NIE ``UVICORN_LIMIT_CONCURRENCY``: CLI uvicorna (gałąź dev,
# ``uvicorn --reload``) czyta zmienne ``UVICORN_*`` samo, więc „0 = wyłączony"
# znaczyłoby tam limit zero, czyli 503 na wszystko.
#
# Puste / brak = 80, 0 = bez limitu. Śmieć NIE zatrzymuje startu — literówka
# w .env nie może położyć serwisu; wracamy do domyślnej wartości z ostrzeżeniem.
DOMYSLNY_LIMIT_CONCURRENCY = 80


def _limit_concurrency(surowa):
    surowa = (surowa or "").strip()
    if not surowa:
        return DOMYSLNY_LIMIT_CONCURRENCY
    if not surowa.isdigit():
        print(
            f"OSTRZEZENIE: GUNICORN_LIMIT_CONCURRENCY={surowa!r} nie jest liczbą "
            f"nieujemną — używam {DOMYSLNY_LIMIT_CONCURRENCY}.",
            file=sys.stderr,
        )
        return DOMYSLNY_LIMIT_CONCURRENCY
    return int(surowa) or None


# Wspólne dla workerów (tworzone w masterze, dziedziczone przez fork): przy kilku
# workerach „wyłącza się” zgłasza tylko pierwszy, który dostał sygnał.
# Kontekst „fork”: domyślny „forkserver” (Python 3.14) uruchamia przy blokadzie
# dodatkowy proces resource_tracker.
_wylaczenie_zgloszone = multiprocessing.get_context("fork").Value("b", 0)


def _pierwszy_zglaszajacy_wylaczenie():
    with _wylaczenie_zgloszone.get_lock():
        pierwszy = not _wylaczenie_zgloszone.value
        _wylaczenie_zgloszone.value = 1
        return pierwszy


def _zglos(nazwa):
    # Import dopiero w workerze: master nie ładuje Django.
    try:
        from bpp import zdarzenia_serwera

        zdarzenia_serwera.zglos(getattr(zdarzenia_serwera, nazwa))
    except Exception:
        # Komunikat informacyjny nie może położyć ani zatrzymać serwera.
        logging.getLogger("gunicorn.error").exception("Nie zgłoszono %s", nazwa)


def _uruchom_pomiar_puli():
    # Import dopiero w workerze: master nie ładuje Django.
    try:
        from django_bpp import pomiar_puli

        return pomiar_puli.uruchom()
    except Exception:
        # Pomiar jest pomocniczy, nie może zatrzymać serwera.
        logging.getLogger("gunicorn.error").exception("Brak pomiaru puli połączeń")
        return None


class BppServer(Server):
    """Uvicorn zgłaszający do monitoringu otwarcie portu i zatrzymanie (INFO).

    W każdym workerze uruchamia też pomiar czekania na połączenie z bazą.
    """

    def __init__(self, config, *, pierwszy_worker):
        super().__init__(config)
        self._pierwszy_worker = pierwszy_worker
        self._sygnal = None
        self._zgloszenie_startu = None
        self._pomiar_puli = None

    def handle_exit(self, sig, frame):
        # Tylko zapamiętanie: w handlerze sygnału nie wolno robić sieci ani
        # brać blokad. Recykling po max_requests nie idzie przez sygnał.
        self._sygnal = sig
        super().handle_exit(sig, frame)

    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started:
            self._pomiar_puli = _uruchom_pomiar_puli()
        # age == 1 to pierwszy worker od startu mastera; recyklowane mają więcej.
        if self.started and self._pierwszy_worker:
            # Referencja w atrybucie: pętla trzyma zadania tylko słabo.
            self._zgloszenie_startu = asyncio.create_task(
                asyncio.to_thread(_zglos, "PRZYJMUJE_POLACZENIA")
            )

    async def shutdown(self, sockets=None):
        if self._pomiar_puli is not None:
            # Tylko sygnał dla wątku, bez czekania na niego.
            self._pomiar_puli.zatrzymaj()
        zgloszenie = None
        if self._sygnal is not None and _pierwszy_zglaszajacy_wylaczenie():
            # Równolegle z zamykaniem: Docker po 10 s zabija kontener, a
            # zamykanie połączeń (WebSockety) może trwać dłużej.
            zgloszenie = asyncio.create_task(asyncio.to_thread(_zglos, "WYLACZA_SIE"))
        await super().shutdown(sockets=sockets)
        if zgloszenie is not None:
            await zgloszenie


class BppUvicornWorker(UvicornWorker):
    # uvicorn_worker nie przekłada żadnego ustawienia gunicorna na
    # limit_concurrency; jedyną drogą jest CONFIG_KWARGS, doklejany do
    # uvicorn.Config w __init__ workera. Klasę z pliku configu gunicorn przyjmuje
    # wprost (validate_class), a workery są forkowane — bez importu po nazwie.
    CONFIG_KWARGS = {
        **UvicornWorker.CONFIG_KWARGS,
        "limit_concurrency": _limit_concurrency(
            os.environ.get("GUNICORN_LIMIT_CONCURRENCY")
        ),
    }

    async def _serve(self):
        # Kopia UvicornWorker._serve z podmienioną klasą serwera — pakiet nie
        # daje innego punktu zaczepienia.
        self.config.app = self.wsgi
        server = BppServer(config=self.config, pierwszy_worker=self.age == 1)
        self._install_sigquit_handler()
        await server.serve(sockets=self.sockets)
        if not server.started:
            sys.exit(Arbiter.WORKER_BOOT_ERROR)


# Pakiet ``uvicorn-worker`` (osobny od uvicorn): oficjalna kontynuacja dawnego
# ``uvicorn.workers.UvicornWorker`` (deprecated i usuwany z samego uvicorn).
worker_class = BppUvicornWorker
bind = "0.0.0.0:8000"

# Recykling: po ~max_requests (+/- jitter) żądaniach gunicorn restartuje workera,
# oddając pamięć do OS. jitter rozrzuca restarty, by przy >1 workerze nie padały
# wszystkie naraz. Override przez GUNICORN_MAX_REQUESTS / *_JITTER. Patrz uwaga
# o WebSocketach w docstringu — wyższy max_requests = rzadszy recykling = mniej
# rozłączeń WS, ale wolniejsze oddawanie pamięci.
max_requests = int(os.environ.get("GUNICORN_MAX_REQUESTS", "1000"))
max_requests_jitter = int(os.environ.get("GUNICORN_MAX_REQUESTS_JITTER", "200"))

# Dla async-workera (UvicornWorker) ``timeout`` jest heartbeatem workera do
# mastera, NIE limitem czasu pojedynczego żądania — pętla zdarzeń pinguje
# mastera niezależnie od długości żądania. Ustawiamy hojnie pod długie
# raporty/PDF/xlsx. graceful_timeout = czas na dokończenie żądań przy recyklingu.
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "120"))
graceful_timeout = int(os.environ.get("GUNICORN_GRACEFUL_TIMEOUT", "30"))


class HealthCheckFilter(logging.Filter):
    """Wytnij /health/ i /metrics z access logu — Docker healthcheck odpytuje
    /health/ co 30 s, co inaczej zalewałoby logi (parytet z
    uvicorn_log_config.json używanym w gałęzi dev)."""

    def filter(self, record):
        msg = record.getMessage()
        return "/health/" not in msg and "/metrics" not in msg


logconfig_dict = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"health_check": {"()": HealthCheckFilter}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "filters": ["health_check"],
        },
        "error_console": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stderr",
        },
    },
    "loggers": {
        "gunicorn.access": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "gunicorn.error": {
            "handlers": ["error_console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}
