"""Klient HTTP API POL-on 2 (OPI).

Uwierzytelnianie: OAuth2 w MCL OPI (Keycloak), klient publiczny ``polon2``.
Konta z OTP pozwalają wyłącznie na ``grant_type=password`` z polem
``totp`` (6 cyfr z aplikacji uwierzytelniającej). Z zakresem
``offline_access`` dostajemy refresh token offline ważny 30 dni — tylko on
jest zapisywany w bazie (hasło i kod OTP nigdy).

Każde zapytanie do API wymaga nagłówków ``Authorization: Bearer …`` oraz
``institution: <UUID instytucji>``.
"""

import logging
import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta

import requests
from django.utils import timezone

from .exceptions import (
    PolonBladHTTP,
    PolonBladLogowania,
    PolonBladPolaczenia,
    PolonBrakUprawnien,
    PolonNieznanyFormat,
    PolonWymaganePonowneLogowanie,
)

logger = logging.getLogger(__name__)

TOKEN_URL = "https://mcl.opi.org.pl/auth/realms/OPI/protocol/openid-connect/token"
CLIENT_ID = "polon2"
SCOPE = "openid offline_access"

SRODOWISKO_PROD = "prod"
SRODOWISKO_DEMO = "demo"
SRODOWISKA = {
    SRODOWISKO_PROD: "https://polon2.opi.org.pl",
    SRODOWISKO_DEMO: "https://polon2-demo.opi.org.pl",
}

#: (timeout połączenia, timeout odczytu) w sekundach.
DOMYSLNY_TIMEOUT = (10, 120)

#: Margines, z jakim odświeżamy access token przed jego wygaśnięciem.
MARGINES_ODSWIEZENIA = timedelta(seconds=30)

#: Bezpiecznik stronicowania — chroni przed pętlą, gdyby API ignorowało
#: parametr ``page`` i ciągle zwracało pełną stronę.
MAKS_STRON = 10_000

NAGLOWEK_ACCEPT = "application/json, application/hal+json, application/vnd.hal+json"


@dataclass
class Tokeny:
    access_token: str
    access_wygasa: datetime
    refresh_token: str
    #: ``None``, gdy serwer nie podał czasu ważności refresh tokena.
    refresh_wygasa: datetime | None


def _opis_bledu_oauth(resp) -> str:
    try:
        dane = resp.json()
    except ValueError:
        return resp.text[:300]
    if not isinstance(dane, dict):
        return str(dane)[:300]
    return dane.get("error_description") or dane.get("error") or str(dane)[:300]


def _blad_oauth(resp) -> str:
    try:
        dane = resp.json()
    except ValueError:
        return ""
    return dane.get("error", "") if isinstance(dane, dict) else ""


def _tokeny_z_odpowiedzi(dane: dict) -> Tokeny:
    teraz = timezone.now()
    try:
        access_token = dane["access_token"]
        refresh_token = dane["refresh_token"]
    except KeyError as e:
        raise PolonNieznanyFormat(
            f"Odpowiedź serwera tokenów MCL nie zawiera pola {e.args[0]!r}."
        ) from e
    refresh_expires_in = dane.get("refresh_expires_in") or 0
    return Tokeny(
        access_token=access_token,
        access_wygasa=teraz + timedelta(seconds=int(dane.get("expires_in") or 0)),
        refresh_token=refresh_token,
        # Keycloak dla tokenów offline podaje czasem 0 = „bez limitu”
        # (decyduje bezczynność sesji) — wtedy nie znamy daty wygaśnięcia.
        refresh_wygasa=(
            teraz + timedelta(seconds=int(refresh_expires_in))
            if refresh_expires_in
            else None
        ),
    )


def _zadanie_tokena(dane_formularza, session=None, timeout=DOMYSLNY_TIMEOUT):
    session = session or requests.Session()
    try:
        resp = session.post(TOKEN_URL, data=dane_formularza, timeout=timeout)
    except requests.RequestException as e:
        raise PolonBladPolaczenia(
            f"Nie udało się połączyć z serwerem logowania MCL OPI: {e}"
        ) from e
    return resp


def zaloguj(login, haslo, kod_otp, session=None, timeout=DOMYSLNY_TIMEOUT) -> Tokeny:
    """Logowanie hasłem + kodem OTP. Zwraca tokeny (w tym refresh offline).

    Hasło i kod OTP nie są nigdzie zapisywane — idą wyłącznie w tym jednym
    zapytaniu do MCL.
    """
    resp = _zadanie_tokena(
        {
            "grant_type": "password",
            "client_id": CLIENT_ID,
            "username": login,
            "password": haslo,
            "totp": kod_otp,
            "scope": SCOPE,
        },
        session=session,
        timeout=timeout,
    )
    if resp.status_code in (400, 401):
        raise PolonBladLogowania(
            "MCL OPI odrzucił logowanie (sprawdź login, hasło i aktualny kod "
            f"OTP): {_opis_bledu_oauth(resp)}"
        )
    if resp.status_code >= 400:
        raise PolonBladHTTP(resp.status_code, TOKEN_URL, resp.text)
    return _tokeny_z_odpowiedzi(resp.json())


def odswiez_token(refresh_token, session=None, timeout=DOMYSLNY_TIMEOUT) -> Tokeny:
    """Nowy access token na podstawie refresh tokena (offline)."""
    if not refresh_token:
        raise PolonWymaganePonowneLogowanie(
            "Brak zapisanego tokena POL-on — zaloguj się ponownie."
        )
    resp = _zadanie_tokena(
        {
            "grant_type": "refresh_token",
            "client_id": CLIENT_ID,
            "refresh_token": refresh_token,
        },
        session=session,
        timeout=timeout,
    )
    if resp.status_code in (400, 401):
        if resp.status_code == 401 or _blad_oauth(resp) == "invalid_grant":
            raise PolonWymaganePonowneLogowanie(
                "Token POL-on wygasł albo został unieważniony — zaloguj się "
                f"ponownie ({_opis_bledu_oauth(resp)})."
            )
        raise PolonBladHTTP(resp.status_code, TOKEN_URL, resp.text)
    if resp.status_code >= 400:
        raise PolonBladHTTP(resp.status_code, TOKEN_URL, resp.text)
    return _tokeny_z_odpowiedzi(resp.json())


@dataclass
class Strona:
    elementy: list
    numer: int
    liczba_stron: int | None
    liczba_elementow: int | None


def elementy_strony(odpowiedz) -> tuple[list, int | None, int | None]:
    """Wyciąga z odpowiedzi listującej: (rekordy, liczba stron, liczba rekordów).

    Obsługiwane formaty (różne moduły POL-on zwracają różne):

    - Spring ``Page``/``PageModel``: ``content`` + ``page.totalPages``
      (employees-api) albo ``content`` + ``totalPages``,
    - HAL ``PagedModel``: ``_embedded.<nazwa>`` + ``page.totalPages``
      (patents-api, projects-api),
    - ``content`` + ``total`` + ``pageable.pageSize`` (arts-api),
    - sama lista (bez stronicowania).
    """
    if isinstance(odpowiedz, list):
        return odpowiedz, 1, len(odpowiedz)
    if not isinstance(odpowiedz, dict):
        raise PolonNieznanyFormat(
            f"Oczekiwano obiektu JSON z listą rekordów, otrzymano "
            f"{type(odpowiedz).__name__}."
        )

    if "content" in odpowiedz:
        elementy = odpowiedz["content"] or []
    elif "_embedded" in odpowiedz:
        listy = [
            v for v in (odpowiedz["_embedded"] or {}).values() if isinstance(v, list)
        ]
        if len(listy) > 1:
            raise PolonNieznanyFormat(
                "Odpowiedź zawiera kilka list w _embedded: "
                + ", ".join(sorted(odpowiedz["_embedded"]))
            )
        elementy = listy[0] if listy else []
    elif "page" in odpowiedz:
        # HAL bez _embedded = pusta strona.
        elementy = []
    else:
        raise PolonNieznanyFormat(
            "Odpowiedź nie zawiera listy rekordów (brak 'content' i "
            f"'_embedded'); klucze: {', '.join(sorted(odpowiedz))}"
        )

    page = odpowiedz.get("page") if isinstance(odpowiedz.get("page"), dict) else {}
    liczba_stron = page.get("totalPages", odpowiedz.get("totalPages"))
    liczba_elementow = page.get("totalElements", odpowiedz.get("totalElements"))
    if liczba_stron is None and "total" in odpowiedz:
        liczba_elementow = odpowiedz["total"]
        rozmiar = (odpowiedz.get("pageable") or {}).get("pageSize")
        if rozmiar:
            liczba_stron = math.ceil(liczba_elementow / rozmiar)
    return elementy, liczba_stron, liczba_elementow


class PolonClient:
    """Klient API POL-on 2 dla jednego konta i jednej instytucji.

    :param refresh_token: refresh token (offline) zapisany przy logowaniu,
    :param instytucja_uuid: UUID instytucji wysyłany w nagłówku
        ``institution``; ``None`` tylko dla zapytań o samo konto
        (lista instytucji, uprawnienia),
    :param przy_odswiezeniu: wywoływane z nowymi :class:`Tokeny` po każdym
        odświeżeniu — MCL może przy tym wydać nowy refresh token, który
        trzeba zapisać zamiast starego.
    """

    def __init__(
        self,
        srodowisko,
        refresh_token,
        instytucja_uuid=None,
        przy_odswiezeniu: Callable[[Tokeny], None] | None = None,
        session=None,
        timeout=DOMYSLNY_TIMEOUT,
        tokeny: Tokeny | None = None,
    ):
        if srodowisko not in SRODOWISKA:
            raise ValueError(f"Nieznane środowisko POL-on: {srodowisko!r}")
        self.base_url = SRODOWISKA[srodowisko]
        self.refresh_token = refresh_token
        self.instytucja_uuid = str(instytucja_uuid) if instytucja_uuid else None
        self.przy_odswiezeniu = przy_odswiezeniu
        self.session = session or requests.Session()
        self.timeout = timeout
        self._access_token = tokeny.access_token if tokeny else None
        self._access_wygasa = tokeny.access_wygasa if tokeny else None

    def odswiez(self):
        tokeny = odswiez_token(
            self.refresh_token, session=self.session, timeout=self.timeout
        )
        self.refresh_token = tokeny.refresh_token
        self._access_token = tokeny.access_token
        self._access_wygasa = tokeny.access_wygasa
        if self.przy_odswiezeniu is not None:
            self.przy_odswiezeniu(tokeny)
        return tokeny

    def _token(self):
        if (
            self._access_token is None
            or self._access_wygasa is None
            or self._access_wygasa - MARGINES_ODSWIEZENIA <= timezone.now()
        ):
            self.odswiez()
        return self._access_token

    def url(self, sciezka):
        return f"{self.base_url}/{sciezka.lstrip('/')}"

    def _naglowki(self, z_instytucja):
        naglowki = {
            "Authorization": f"Bearer {self._token()}",
            "Accept": NAGLOWEK_ACCEPT,
        }
        if z_instytucja:
            if not self.instytucja_uuid:
                raise ValueError(
                    "Zapytanie wymaga instytucji — najpierw wybierz instytucję "
                    "POL-on dla tego połączenia."
                )
            naglowki["institution"] = self.instytucja_uuid
        return naglowki

    def _wykonaj(self, url, params, z_instytucja):
        try:
            return self.session.get(
                url,
                params=params,
                headers=self._naglowki(z_instytucja),
                timeout=self.timeout,
            )
        except requests.RequestException as e:
            raise PolonBladPolaczenia(f"Błąd połączenia z {url}: {e}") from e

    def get(self, sciezka, params=None, z_instytucja=True):
        """GET z obsługą 401: odświeża token i ponawia zapytanie raz."""
        url = self.url(sciezka)
        resp = self._wykonaj(url, params, z_instytucja)
        if resp.status_code == 401:
            logger.info("POL-on: HTTP 401 dla %s — odświeżam token i ponawiam", url)
            self.odswiez()
            resp = self._wykonaj(url, params, z_instytucja)
        if resp.status_code in (401, 403):
            raise PolonBrakUprawnien(resp.status_code, url, resp.text)
        if resp.status_code >= 400:
            raise PolonBladHTTP(resp.status_code, url, resp.text)
        try:
            return resp.json()
        except ValueError as e:
            raise PolonNieznanyFormat(
                f"Odpowiedź z {url} nie jest poprawnym JSON-em: {resp.text[:200]}"
            ) from e

    # --- Konto użytkownika (bez nagłówka institution) ---

    def instytucje(self) -> list[dict]:
        """Instytucje, w których konto ma aktywne role: ``[{id, nazwa}]``."""
        dane = self.get(
            "users-api/auth/institutionsWhereUserHasActiveRoles", z_instytucja=False
        )
        if isinstance(dane, dict):
            lista = (dane.get("_embedded") or {}).get("institutionDataResources", [])
        elif isinstance(dane, list):
            lista = dane
        else:
            raise PolonNieznanyFormat("Nieoczekiwana odpowiedź z listą instytucji.")
        return [
            {"id": str(i["institutionId"]), "nazwa": i.get("name") or ""}
            for i in lista
            if i.get("institutionId")
        ]

    def uprawnienia(self):
        return self.get("users-api/currentuser/permissions", z_instytucja=False)

    # --- Dane instytucji ---

    def stronicuj(self, sciezka, params=None, rozmiar_strony=100) -> Iterator[Strona]:
        """Pobiera kolejne strony (``page`` od 0, ``size``) aż do ostatniej."""
        numer = 0
        while numer < MAKS_STRON:
            parametry = dict(params or {})
            parametry.update({"page": numer, "size": rozmiar_strony})
            elementy, liczba_stron, liczba_elementow = elementy_strony(
                self.get(sciezka, params=parametry)
            )
            yield Strona(elementy, numer, liczba_stron, liczba_elementow)
            numer += 1
            if not elementy:
                return
            if liczba_stron is not None:
                if numer >= liczba_stron:
                    return
            elif len(elementy) < rozmiar_strony:
                return
        raise PolonNieznanyFormat(
            f"Przekroczono {MAKS_STRON} stron dla {sciezka} — API prawdopodobnie "
            "ignoruje parametr 'page'."
        )
