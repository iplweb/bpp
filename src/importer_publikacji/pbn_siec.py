"""Zapytania importera do API PBN: walidacja identyfikatorów i transport.

``pbn_client`` wstawia identyfikatory wprost do ścieżki i zapytania
(``/api/v1/publications/id/{id}``, ``…?publicationId=`` + id). Identyfikator
może pochodzić z formularza (ukryte pole), z bazy albo z odpowiedzi samego
PBN — nie ufamy żadnemu z tych źródeł, więc sprawdzamy go tuż przed użyciem.

Transport klienta PBN w importerze przechodzi przez
:mod:`bpp.util.bezpieczny_http` w trybie usługi skonfigurowanej przez
administratora (``tylko_publiczne=False``): adres PBN pochodzi z ustawień
uczelni i jest walidowany przy zapisie, ale odpowiedzi nadal mają limit
rozmiaru i czasu, nie korzystamy z proxy ze środowiska, a przekierowania są
sprawdzane.
"""

import re

from bpp.util import bezpieczny_http

#: PBN UID (MongoDB ObjectId): dokładnie 24 znaki szesnastkowe.
_PBN_UID_RE = re.compile(r"[0-9a-fA-F]{24}")


class NiepoprawnyPbnUid(ValueError):
    """Identyfikator nie jest poprawnym PBN UID."""


def pbn_uid_do_zapytania(wartosc) -> str:
    """Zwróć ``wartosc`` jako PBN UID albo rzuć :class:`NiepoprawnyPbnUid`."""
    if not isinstance(wartosc, str) or not _PBN_UID_RE.fullmatch(wartosc):
        raise NiepoprawnyPbnUid(f"Niepoprawny PBN UID: {str(wartosc)[:50]!r}")
    return wartosc


def pbn_uid_lub_none(wartosc) -> str | None:
    try:
        return pbn_uid_do_zapytania(wartosc)
    except NiepoprawnyPbnUid:
        return None


def _limit_czasu(timeout):
    """Limit czasu transportu PBN (liczba albo krotka połączenie/odczyt)."""
    return timeout or bezpieczny_http.TIMEOUT


def bezpieczny_get_pbn(transport, url, headers):
    """GET do PBN (jedna próba) przez bezpieczny klient."""
    return bezpieczny_http.get(
        transport.base_url + url,
        headers=headers,
        timeout=_limit_czasu(transport.timeout),
        tylko_publiczne=False,
    )


def utwardz_klienta_pbn(client):
    """Przestaw transport TEGO egzemplarza klienta PBN na bezpieczny klient
    HTTP (GET, POST i DELETE). Zwraca ten sam obiekt."""
    transport = client.transport

    def get_jedna_proba(url, headers, max_retries=1):
        return bezpieczny_get_pbn(transport, url, headers)

    def metoda(delete):
        nazwa = "DELETE" if delete else "POST"

        def wyslij(url, *, headers=None, json=None, timeout=None):
            return bezpieczny_http.zapytanie(
                nazwa,
                url,
                headers=headers,
                json=json,
                timeout=_limit_czasu(timeout or transport.timeout),
                tylko_publiczne=False,
            )

        return wyslij

    transport._make_get_request_with_retry = get_jedna_proba
    transport._get_request_method = metoda
    return client
