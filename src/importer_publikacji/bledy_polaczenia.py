"""Czytelne komunikaty, gdy drugie źródło (PBN, CrossRef) nie odpowiada.

Redaktor widział dotąd surowy tekst wyjątku z biblioteki ``requests``
(„HTTPSConnectionPool(host=…): Max retries exceeded … ProxyError …”).
Teraz dostaje zdanie po polsku z nazwą błędu w nawiasie — administrator
od razu widzi rodzaj problemu (``ProxyError``, ``ConnectTimeout`` …),
a pełny traceback trafia do GlitchTipa/Rollbara jako ostrzeżenie.
"""

import logging

import requests

from bpp.zglaszanie_bledow import capture_exception

logger = logging.getLogger(__name__)


def komunikat_bledu_polaczenia(zrodlo: str, exc: BaseException) -> str:
    """Zdanie dla redaktora: co się stało i co zrobić, z nazwą błędu."""
    nazwa = type(exc).__name__
    if isinstance(exc, requests.Timeout):
        return (
            f"{zrodlo} nie odpowiedział w wyznaczonym czasie ({nazwa}). "
            "Spróbuj ponownie później."
        )
    if isinstance(exc, requests.ConnectionError):
        return (
            f"Nie udało się połączyć z {zrodlo} ({nazwa}). Spróbuj ponownie "
            "później; jeśli problem się powtarza, zgłoś go administratorowi."
        )
    return f"Błąd podczas sprawdzania w {zrodlo} ({nazwa}). Szczegóły w logu serwera."


def zglos_blad_polaczenia(zrodlo: str, exc: BaseException, **extra) -> str:
    """Zaloguj błąd, zgłoś go jako ostrzeżenie i zwróć komunikat dla redaktora.

    Wołać z bloku ``except`` — ``capture_exception`` bierze bieżący wyjątek.
    """
    logger.warning("%s: błąd połączenia: %s", zrodlo, exc)
    capture_exception(level="warning", tags={"zrodlo": zrodlo}, extra=extra or None)
    return komunikat_bledu_polaczenia(zrodlo, exc)
