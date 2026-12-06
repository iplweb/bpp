"""Ustawienia poczty per uczelnia ze zmiennych środowiskowych (FD#672).

Instalacja wielouczelniana (``DJANGO_BPP_HOSTNAMES``) może wysyłać maile
każdej uczelni z innego adresu i przez inny serwer SMTP. Zmienne mają postać
``<NAZWA>_<SKROT>``, gdzie ``<SKROT>`` to skrót uczelni (``Uczelnia.skrot``)
wielkimi literami, bez polskich znaków, z innymi znakami zamienionymi na
``_`` — np. ``DEFAULT_FROM_EMAIL_UAFM``, ``EMAIL_URL_UV``.

Moduł jest czytany przez ``settings`` — z Django importuje tylko
``ImproperlyConfigured``.
"""

import re

import environ
from django.core.exceptions import ImproperlyConfigured
from unidecode import unidecode

#: Zmienne, które można nadpisać per uczelnia.
NAZWY = ("DEFAULT_FROM_EMAIL", "SERVER_EMAIL", "EMAIL_URL")

_WZORZEC = re.compile(r"^(" + "|".join(NAZWY) + r")_([A-Z0-9][A-Z0-9_]*)$")


def sufiks_dla_skrotu(skrot):
    """Sufiks zmiennej dla skrótu uczelni albo ``None`` (pusty skrót).

    >>> sufiks_dla_skrotu("UAFM")
    'UAFM'
    >>> sufiks_dla_skrotu("uł-lek")
    'UL_LEK'
    """
    if not skrot:
        return None
    sufiks = re.sub(r"[^A-Z0-9]+", "_", unidecode(skrot).upper()).strip("_")
    return sufiks or None


def poczta_uczelni_z_env(environ_dict):
    """Słownik ``{SUFIKS: {"DEFAULT_FROM_EMAIL": …, "SERVER_EMAIL": …,
    "EMAIL_CONFIG": {…}}}`` z podanego środowiska.

    ``EMAIL_URL_<SKROT>`` jest zamieniany na argumenty backendu SMTP
    (``argumenty_polaczenia``). Puste wartości są pomijane.

    :raises ImproperlyConfigured: niepoprawny ``EMAIL_URL_<SKROT>`` — tak
        samo jak niepoprawny ``EMAIL_URL``, zatrzymuje start aplikacji.
    """
    wynik = {}
    for klucz, wartosc in environ_dict.items():
        dopasowanie = _WZORZEC.match(klucz)
        if dopasowanie is None or not wartosc.strip():
            continue
        nazwa, sufiks = dopasowanie.groups()
        ustawienia = wynik.setdefault(sufiks, {})
        if nazwa == "EMAIL_URL":
            ustawienia["POLACZENIE"] = argumenty_polaczenia(klucz, wartosc.strip())
        else:
            ustawienia[nazwa] = wartosc.strip()
    return wynik


def argumenty_polaczenia(nazwa_zmiennej, url):
    """Argumenty ``smtp.EmailBackend`` z adresu ``EMAIL_URL_<SKROT>``.

    Każdy parametr ma jawną wartość. ``smtp.EmailBackend`` dla ``None``
    bierze ustawienie ogólne (``EMAIL_URL``), więc serwer uczelni bez
    logowania albo bez portu dostałby login, hasło, TLS lub port serwera
    ogólnego.
    """
    try:
        konfiguracja = environ.Env.email_url_config(url)
    except ValueError as e:
        raise ImproperlyConfigured(f"Niepoprawny adres w {nazwa_zmiennej}: {e}") from e
    if not konfiguracja.get("EMAIL_HOST"):
        raise ImproperlyConfigured(f"{nazwa_zmiennej}: brak nazwy serwera SMTP")
    use_tls = bool(konfiguracja.get("EMAIL_USE_TLS"))
    use_ssl = bool(konfiguracja.get("EMAIL_USE_SSL"))
    port = konfiguracja.get("EMAIL_PORT") or (
        465 if use_ssl else 587 if use_tls else 25
    )
    argumenty = {
        "host": konfiguracja["EMAIL_HOST"],
        "port": port,
        "username": konfiguracja.get("EMAIL_HOST_USER") or "",
        "password": konfiguracja.get("EMAIL_HOST_PASSWORD") or "",
        "use_tls": use_tls,
        "use_ssl": use_ssl,
    }
    # ``?timeout=…`` w adresie trafia do ``OPTIONS``.
    opcje = {k.lower(): v for k, v in konfiguracja.get("OPTIONS", {}).items()}
    if opcje.get("timeout") is not None:
        argumenty["timeout"] = int(opcje["timeout"])
    return argumenty
