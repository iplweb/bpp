"""Atrapa HTTP dla testów klienta POL-on — bez prawdziwych danych i tokenów.

Wartości „tokenów” są sklejane z kawałków, żeby skaner sekretów nie brał
ich za prawdziwe (patrz CLAUDE.md, sekcja Tests).
"""

import json

import requests

from polon_api.client import TOKEN_URL


def tok(nazwa):
    return "atrapa-" + "tokena-" + nazwa


class FakeResponse:
    def __init__(self, status_code=200, dane=None, text=None):
        self.status_code = status_code
        self._dane = dane
        self.text = text if text is not None else json.dumps(dane)

    def json(self):
        if self._dane is None:
            raise ValueError("brak JSON")
        return self._dane


class FakeSession:
    """Kolejka odpowiedzi; zapisuje wszystkie wywołania."""

    def __init__(self, *odpowiedzi):
        self.odpowiedzi = list(odpowiedzi)
        self.wywolania = []

    def _nastepna(self, metoda, url, **kw):
        self.wywolania.append({"metoda": metoda, "url": url, **kw})
        if not self.odpowiedzi:
            raise AssertionError(f"Nieoczekiwane zapytanie {metoda} {url}")
        odp = self.odpowiedzi.pop(0)
        if isinstance(odp, Exception):
            raise odp
        return odp

    def post(self, url, **kw):
        return self._nastepna("POST", url, **kw)

    def get(self, url, **kw):
        return self._nastepna("GET", url, **kw)

    @property
    def zapytania_api(self):
        return [w for w in self.wywolania if w["url"] != TOKEN_URL]

    @property
    def zapytania_tokena(self):
        return [w for w in self.wywolania if w["url"] == TOKEN_URL]


def odpowiedz_tokena(nazwa="1", refresh_expires_in=2592000):
    return FakeResponse(
        200,
        {
            "access_token": tok("access-" + nazwa),
            "expires_in": 900,
            "refresh_token": tok("refresh-" + nazwa),
            "refresh_expires_in": refresh_expires_in,
            "token_type": "Bearer",
        },
    )


def blad_sieci():
    return requests.ConnectionError("odmowa połączenia")
