"""Czytelne komunikaty, gdy drugie źródło (PBN, CrossRef) nie odpowiada.

Redaktor widział dotąd surowy tekst wyjątku z biblioteki ``requests``
(„HTTPSConnectionPool(host=…): Max retries exceeded … ProxyError …”).
Teraz dostaje zdanie po polsku z nazwą błędu w nawiasie — administrator
od razu widzi rodzaj problemu (``ProxyError``, ``ConnectTimeout`` …),
a pełny traceback trafia do GlitchTipa/Rollbara jako ostrzeżenie.
"""

import logging

import requests
from django.utils.translation import gettext_noop

from bpp.zglaszanie_bledow import capture_exception

logger = logging.getLogger(__name__)


# Wzory komunikatów (msgid). Komunikat zapisuje się po polsku — tłumaczy go
# przy wyświetlaniu ``progress.przetlumacz_komunikat``.
WZOR_TIMEOUT = gettext_noop(
    "%(zrodlo)s nie odpowiedział w wyznaczonym czasie (%(nazwa)s). "
    "Spróbuj ponownie później."
)
WZOR_POLACZENIE = gettext_noop(
    "Nie udało się połączyć z %(zrodlo)s (%(nazwa)s). Spróbuj ponownie "
    "później; jeśli problem się powtarza, zgłoś go administratorowi."
)
WZOR_INNY = gettext_noop(
    "Błąd podczas sprawdzania w %(zrodlo)s (%(nazwa)s). Szczegóły w logu serwera."
)
WZORY = (WZOR_TIMEOUT, WZOR_POLACZENIE, WZOR_INNY)


def komunikat_bledu_polaczenia(zrodlo: str, exc: BaseException) -> str:
    """Zdanie dla redaktora: co się stało i co zrobić, z nazwą błędu."""
    argumenty = {"zrodlo": zrodlo, "nazwa": type(exc).__name__}
    if isinstance(exc, requests.Timeout):
        return WZOR_TIMEOUT % argumenty
    if isinstance(exc, requests.ConnectionError):
        return WZOR_POLACZENIE % argumenty
    return WZOR_INNY % argumenty


def zglos_blad_polaczenia(zrodlo: str, exc: BaseException, **extra) -> str:
    """Zaloguj błąd, zgłoś go jako ostrzeżenie i zwróć komunikat dla redaktora.

    Wołać z bloku ``except`` — ``capture_exception`` bierze bieżący wyjątek.
    """
    logger.warning("%s: błąd połączenia: %s", zrodlo, exc)
    capture_exception(level="warning", tags={"zrodlo": zrodlo}, extra=extra or None)
    return komunikat_bledu_polaczenia(zrodlo, exc)
