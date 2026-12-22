"""Limit liczby zakończonych zgłoszeń publikacji w oknie godzinowym.

Klucz limitu: zalogowany użytkownik — jego konto (``user:<pk>``), anonim —
IP klienta wyznaczone przez ``django_bpp.client_ip.get_client_ip`` (ostatni
wpis X-Forwarded-For doklejony przez nginx). Zalogowani nie są liczeni per
IP, żeby pracownicy za wspólnym NAT-em uczelni nie blokowali się nawzajem.

Licznik żyje w domyślnym cache (Redis w produkcji): ``cache.add`` zakłada
klucz z TTL 1 h (okno stałe od pierwszego zgłoszenia), ``cache.incr`` jest
atomowy, więc równoległe żądania nie przekroczą limitu.

Limity (env, 0 = brak limitu): ``settings.ZGLOS_LIMIT_NA_GODZINE`` dla
anonimów (domyślnie 5) i ``settings.ZGLOS_LIMIT_NA_GODZINE_ZALOGOWANI`` dla
zalogowanych (domyślnie 10).
"""

import logging
import os

from django.conf import settings
from django.core.cache import cache
from django.utils.translation import gettext_lazy

from django_bpp.client_ip import get_client_ip

logger = logging.getLogger(__name__)

OKNO_SEKUNDY = 60 * 60

KOMUNIKAT_LIMIT_ZGLOSZEN = gettext_lazy(
    "Przekroczono limit zgłoszeń publikacji na godzinę. Spróbuj ponownie "
    "później lub skontaktuj się z zespołem Biblioteki."
)


def _zalogowany(request):
    user = getattr(request, "user", None)
    return user is not None and user.is_authenticated


def limit_na_godzine(request):
    if _zalogowany(request):
        return getattr(settings, "ZGLOS_LIMIT_NA_GODZINE_ZALOGOWANI", 0) or 0
    return getattr(settings, "ZGLOS_LIMIT_NA_GODZINE", 0) or 0


def klucz_limitu(request):
    if _zalogowany(request):
        return f"zglos_publikacje:limit:user:{request.user.pk}"
    ip = get_client_ip(request) or "brak-ip"
    return f"zglos_publikacje:limit:ip:{ip}"


def limit_wyczerpany(request):
    """Czy limit jest już wyczerpany (odczyt, bez zwiększania licznika)."""
    limit = limit_na_godzine(request)
    if limit <= 0:
        return False
    return (cache.get(klucz_limitu(request)) or 0) >= limit


def zarezerwuj_zgloszenie(request):
    """Atomowo policz jedno zgłoszenie. Zwraca False, gdy limit przekroczony.

    Gdy cache nie wspiera liczników (np. DummyCache w dev), zgłoszenie jest
    przepuszczane, a problem logowany.
    """
    limit = limit_na_godzine(request)
    if limit <= 0:
        return True
    klucz = klucz_limitu(request)
    for _proba in range(2):
        cache.add(klucz, 0, timeout=OKNO_SEKUNDY)
        try:
            return cache.incr(klucz) <= limit
        except ValueError:
            # Klucz wygasł między add a incr (albo cache bez liczników) —
            # jedna ponowna próba z nowym oknem.
            continue
    logger.warning(
        "zglos_publikacje: cache nie obsługuje licznika limitu zgłoszeń "
        "— limit nieaktywny dla tego żądania"
    )
    return True


# --- Pliki tymczasowe kreatora ----------------------------------------------

KOMUNIKAT_LIMIT_PLIKOW = gettext_lazy(
    "Przekroczono limit przesyłanych plików na godzinę. Spróbuj ponownie "
    "później lub skontaktuj się z zespołem Biblioteki."
)

KOMUNIKAT_BRAK_MIEJSCA = gettext_lazy(
    "Przyjmowanie plików jest chwilowo wstrzymane. Spróbuj ponownie później "
    "lub skontaktuj się z zespołem Biblioteki."
)


def _limit_bajtow_na_godzine():
    return (getattr(settings, "ZGLOS_LIMIT_PLIKOW_MB_NA_GODZINE", 0) or 0) * 2**20


def _klucz_bajtow(request):
    return klucz_limitu(request).replace(":limit:", ":limit_bajtow:", 1)


def zarezerwuj_bajty(request, bajty):
    """Atomowo dolicz ``bajty`` przesłanych plików klienta w oknie godzinowym.

    Pliki kroku 2 lądują na dysku przed zakończeniem zgłoszenia, więc limit
    zgłoszeń ich nie obejmuje — ten licznik tak. Zwraca False (i cofa
    doliczenie), gdy limit byłby przekroczony. Cache bez liczników → przepuść
    i zaloguj, jak w :func:`zarezerwuj_zgloszenie`.
    """
    limit = _limit_bajtow_na_godzine()
    if limit <= 0 or bajty <= 0:
        return True
    klucz = _klucz_bajtow(request)
    for _proba in range(2):
        cache.add(klucz, 0, timeout=OKNO_SEKUNDY)
        try:
            suma = cache.incr(klucz, bajty)
        except ValueError:
            continue  # klucz wygasł między add a incr — nowe okno
        if suma <= limit:
            return True
        try:
            cache.decr(klucz, bajty)
        except ValueError:
            pass  # klucz zdążył wygasnąć — nie ma czego cofać
        return False
    logger.warning(
        "zglos_publikacje: cache nie obsługuje licznika limitu plików "
        "— limit nieaktywny dla tego żądania"
    )
    return True


def katalog_tmp_przepelniony():
    """Czy pliki tymczasowe kreatora zajmują już ``ZGLOS_TMP_MAX_MB``.

    Próg globalny — chroni wolumen media także przed wieloma adresami IP
    naraz (limit na klienta tego nie robi)."""
    from zglos_publikacje.storage import zglos_tmp_dir

    limit = (getattr(settings, "ZGLOS_TMP_MAX_MB", 0) or 0) * 2**20
    if limit <= 0:
        return False
    suma = 0
    try:
        with os.scandir(zglos_tmp_dir()) as wpisy:
            for wpis in wpisy:
                try:
                    if wpis.is_file(follow_symlinks=False):
                        suma += wpis.stat(follow_symlinks=False).st_size
                except FileNotFoundError:
                    continue  # skasowany w międzyczasie (sprzątanie, sesja)
                if suma >= limit:
                    return True
    except FileNotFoundError:
        return False  # katalog jeszcze nie powstał — nic nie zajmuje
    return False
