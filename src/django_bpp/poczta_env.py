"""Ustawienia poczty per uczelnia ze zmiennych środowiskowych (FD#672).

Instalacja wielouczelniana (``DJANGO_BPP_HOSTNAMES``) może wysyłać maile
każdej uczelni z innego adresu i przez inny serwer SMTP. Zmienne mają postać
``<NAZWA>_<SKROT>``, gdzie ``<SKROT>`` to skrót uczelni (``Uczelnia.skrot``)
wielkimi literami, bez polskich znaków, z innymi znakami zamienionymi na
``_`` — np. ``DEFAULT_FROM_EMAIL_UAFM``, ``EMAIL_URL_UV``.

Moduł jest czytany przez ``settings`` — nie może importować niczego z Django
poza ``environ``.
"""

import re

import environ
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

    ``EMAIL_URL_<SKROT>`` jest parsowany tak jak ``EMAIL_URL``
    (``environ.Env.email_url_config``). Puste wartości są pomijane.
    """
    wynik = {}
    for klucz, wartosc in environ_dict.items():
        dopasowanie = _WZORZEC.match(klucz)
        if dopasowanie is None or not wartosc.strip():
            continue
        nazwa, sufiks = dopasowanie.groups()
        ustawienia = wynik.setdefault(sufiks, {})
        if nazwa == "EMAIL_URL":
            ustawienia["EMAIL_CONFIG"] = environ.Env.email_url_config(wartosc.strip())
        else:
            ustawienia[nazwa] = wartosc.strip()
    return wynik
