"""Wyczerpana pula połączeń z bazą → 503 zamiast 500.

Przy włączonej puli (``DJANGO_BPP_DB_POOL``) żądanie, które przez
``DJANGO_BPP_DB_POOL_TIMEOUT`` sekund nie dostanie połączenia, kończy się
``django.db.utils.OperationalError`` („couldn't get a connection after …”),
którego przyczyną jest ``psycopg_pool.PoolTimeout``. To przeciążenie (np. zalew
scrapera), a nie błąd w kodzie: odwiedzający dostaje 503 z ``Retry-After``,
a do Rollbara nic nie idzie. Do Sentry/GlitchTip idzie najwyżej jedno
ostrzeżenie na 15 minut (``zglos_przeciazenie``) — żeby wiedzieć
o przeciążeniu bez lawiny alertów.
Każdy inny ``OperationalError`` dalej daje 500 i trafia do zgłoszeń.
"""

import logging

import sentry_sdk
from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.utils.cache import patch_cache_control
from django.utils.deprecation import MiddlewareMixin
from psycopg_pool import PoolTimeout

logger = logging.getLogger(__name__)

#: Szablon strony 503. Samodzielny (bez ``base.html`` i procesorów kontekstu),
#: bo renderujemy go właśnie wtedy, gdy nie ma połączenia z bazą.
SZABLON = "503.html"


def czy_wyczerpana_pula_polaczen(exc):
    """Czy wyjątek (albo jego przyczyna) to ``psycopg_pool.PoolTimeout``.

    Django opakowuje błąd psycopg w swój ``OperationalError`` (``raise … from``),
    więc ``PoolTimeout`` siedzi w ``__cause__``; sprawdzamy też ``__context__``.
    Rozpoznajemy po typie, nie po treści komunikatu.
    """
    widziane = set()
    while exc is not None and id(exc) not in widziane:
        if isinstance(exc, PoolTimeout):
            return True
        widziane.add(id(exc))
        exc = exc.__cause__ or exc.__context__
    return False


#: Najwyżej jedno ostrzeżenie o przeciążeniu do GlitchTipa na tyle sekund.
OKRES_ZGLOSZEN = 15 * 60
KLUCZ_ZGLOSZENIA = "bpp:pula-polaczen:zgloszono"


def zglos_przeciazenie(request, exc):
    """Ostrzeżenie w logu przy każdym wystąpieniu; do Sentry/GlitchTip —
    najwyżej raz na ``OKRES_ZGLOSZEN`` (klucz w cache, wspólny dla procesów
    instalacji). Cache to Redis, nie PostgreSQL, więc działa mimo pustej puli."""
    logger.warning(
        "Wyczerpana pula połączeń z bazą, odpowiadam 503: %s %s (%s)",
        request.method,
        request.path,
        exc,
    )
    try:
        pierwsze = cache.add(KLUCZ_ZGLOSZENIA, 1, OKRES_ZGLOSZEN)
    except Exception:
        # Niedostępny cache nie może zamienić 503 w 500 — bez zgłoszenia.
        logger.exception("Nie udało się sprawdzić limitu zgłoszeń przeciążenia")
        return
    if pierwsze:
        sentry_sdk.capture_message(
            "Wyczerpana pula połączeń z bazą — serwer odpowiada 503 "
            f"(kolejne zgłoszenie najwcześniej za {OKRES_ZGLOSZEN // 60} min)",
            level="warning",
        )


def odpowiedz_przeciazenia():
    """Odpowiedź 503 z ``Retry-After`` i stroną „serwer chwilowo przeciążony”."""
    retry_after = settings.DJANGO_BPP_DB_POOL_RETRY_AFTER
    response = HttpResponse(
        render_to_string(SZABLON, {"retry_after": retry_after}), status=503
    )
    response["Retry-After"] = str(retry_after)
    patch_cache_control(response, no_store=True)
    return response


class PrzeciazonaPulaPolaczenMiddleware(MiddlewareMixin):
    """Zamienia wyczerpanie puli połączeń w widoku na odpowiedź 503.

    Stoi w ``MIDDLEWARE`` pod ``CustomRollbarNotifierMiddleware``, więc jego
    ``process_exception`` działa wcześniej i Rollbar wyjątku nie widzi; Sentry
    też nie, bo obsłużony tu wyjątek nie wysyła sygnału
    ``got_request_exception``. Wyczerpanie puli w samym middleware (przed
    widokiem) obsługuje ``bpp.views.handler500`` (też 503); do Sentry nie
    puszcza go tam ``before_send`` (``bpp.sentry_config``).
    """

    def process_exception(self, request, exception):
        if not czy_wyczerpana_pula_polaczen(exception):
            return None
        zglos_przeciazenie(request, exception)
        return odpowiedz_przeciazenia()
