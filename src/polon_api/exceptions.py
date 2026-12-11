"""Wyjątki klienta API POL-on 2."""


class PolonError(Exception):
    """Bazowy wyjątek integracji z POL-on 2."""


class PolonBladLogowania(PolonError):
    """MCL OPI odrzucił login, hasło albo kod OTP."""


class PolonWymaganePonowneLogowanie(PolonError):
    """Refresh token wygasł, został unieważniony albo go brak.

    Jedyne wyjście: administrator loguje się ponownie (login, hasło, OTP)
    w panelu „Połączenia z POL-on”.
    """


class PolonBladPolaczenia(PolonError):
    """Błąd sieci: timeout, odmowa połączenia, błąd TLS itp."""


class PolonBladHTTP(PolonError):
    """API POL-on zwróciło kod błędu HTTP."""

    def __init__(self, status_code, url, tresc=""):
        self.status_code = status_code
        self.url = url
        self.tresc = tresc
        super().__init__(f"POL-on zwrócił HTTP {status_code} dla {url}: {tresc[:500]}")


class PolonBrakUprawnien(PolonBladHTTP):
    """HTTP 401/403 mimo ważnego tokena — konto nie ma roli do tego zasobu
    (np. brak roli *_PODGLAD w danym module) albo nie wybrano instytucji."""


class PolonNieznanyFormat(PolonError):
    """Odpowiedź API ma nieoczekiwaną strukturę (np. brak listy rekordów)."""
