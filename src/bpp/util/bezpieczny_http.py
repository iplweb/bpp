"""Bezpieczny klient HTTP dla zapytań wychodzących z danymi od użytkownika.

Zasada: nie ufamy ani użytkownikowi (adres strony, identyfikator), ani
dostawcy (treść, nagłówki, przekierowania). Każde zapytanie importera do
sieci przechodzi przez :func:`zapytanie`, które:

* przyjmuje wyłącznie ``https`` na porcie 443 — także na każdym
  przekierowaniu;
* odrzuca dane logowania w adresie (``user:hasło@host``), odwrotny ukośnik,
  znaki sterujące i białe znaki;
* odrzuca hosty podane jako adres IP (IPv4 w dowolnym zapisie, IPv6) i
  nazwy spoza składni DNS; nazwy IDN zamienia na punycode (IDNA 2008), więc
  sprawdzamy i przypinamy dokładnie tę nazwę, z którą łączy się urllib3;
* składa adres na nowo z już sprawdzonych części — ``requests`` nie dostaje
  oryginalnego napisu, więc różnice w parsowaniu URL między ``urllib.parse``
  a urllib3 nie mają znaczenia;
* rozwiązuje nazwę wyłącznie do IPv4, wymaga, by KAŻDY adres był publiczny,
  i przypina połączenie do tego zestawu w trybie wyłącznym: próba
  rozwiązania jakiejkolwiek innej nazwy w trakcie zapytania kończy się
  błędem, a nie zapytaniem do systemowego DNS;
* ignoruje zmienne środowiskowe (``HTTPS_PROXY``, ``.netrc``,
  ``REQUESTS_CA_BUNDLE``) — ``trust_env = False``;
* ogranicza rozmiar ciała (po rozpakowaniu), czas pojedynczego odczytu i
  całkowity czas zapytania razem z przekierowaniami — strażnik zamyka
  gniazdo po przekroczeniu terminu, więc serwer sączący dane po bajcie nie
  zatrzyma workera.

Przekierowanie na inny serwer (schemat, host, port) jest odrzucane, gdy
zapytanie niesie dane logowania (``auth``, ``Authorization``, ``Cookie``,
nagłówki z tokenem lub kluczem) — inaczej token trafiłby do serwera
wskazanego przez dostawcę.

Tryb ``tylko_publiczne=False`` służy usługom skonfigurowanym przez
administratora w sieci wewnętrznej (GROBID, klient PBN z adresem z
ustawień): pomija wymóg https/443 i publicznego adresu, ale zostawia resztę
(brak proxy, limity rozmiaru i czasu). Przekierowania w tym trybie wolno
śledzić tylko w obrębie tego samego serwera — dostawca nie może
przekierować zapytania do innej usługi w sieci wewnętrznej.

``adres_ip``: adres serwera podany przez administratora (np.
``Uczelnia.dspace_adres_ip``) — połączenie idzie na ten adres zamiast na
wynik DNS; przekierowania są wtedy odrzucane.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import socket
import threading
import time
from contextlib import contextmanager
from urllib.parse import quote, urlsplit, urlunsplit
from xml.parsers import expat

import idna
import requests
from urllib3.util import connection as _urllib3_connection
from urllib3.util import parse_url

from bpp.util import przypinanie_dns
from bpp.util.ssrf import ip_is_public

logger = logging.getLogger(__name__)

#: Limit czasu pojedynczego połączenia / odczytu z gniazda (sekundy).
TIMEOUT = 15

#: Całkowity budżet czasu na zapytanie razem z przekierowaniami i ciałem.
DEADLINE = 30

#: Ile przekierowań śledzimy (każde sprawdzane osobno).
MAX_PRZEKIEROWAN = 5

#: Twardy limit rozmiaru ciała odpowiedzi po rozpakowaniu (10 MB).
MAX_BAJTOW = 10 * 1024 * 1024

#: Najdłuższy przyjmowany adres.
MAX_DLUGOSC_URL = 2048

_PORCJA = 64 * 1024

USER_AGENT = "Mozilla/5.0 (compatible; BPP-Importer/1.0)"


class NiedozwolonyAdres(requests.RequestException, ValueError):
    """Adres nie spełnia zasad bezpieczeństwa (schemat, port, host...).

    Dziedziczy po ``requests.RequestException``, żeby wołający, którzy
    obsługują błędy sieci, obsłużyli też odmowę — i po ``ValueError`` (zły
    adres to zła wartość)."""


class ZbytDuzaOdpowiedz(requests.RequestException):
    """Ciało odpowiedzi przekroczyło limit rozmiaru."""


class PrzekroczonyCzas(requests.Timeout):
    """Zapytanie trwało dłużej niż całkowity budżet czasu."""


class ZbytWielePrzekierowan(requests.TooManyRedirects):
    """Łańcuch przekierowań dłuższy niż ``MAX_PRZEKIEROWAN``."""


# --- Walidacja adresu ------------------------------------------------------

#: Etykieta DNS: litery, cyfry, myślnik; bez myślnika na brzegach.
_ETYKIETA = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"


def _nazwa_hosta_poprawna(host: str) -> bool:
    """True dla nazwy DNS z co najmniej dwiema etykietami, w której ostatnia
    etykieta (TLD) zaczyna się od litery — to wyklucza wszystkie zapisy
    adresów IPv4 (``1.2.3.4``, ``134744072``, ``0x7f.1``) i IPv6."""
    if not host or len(host) > 253:
        return False
    etykiety = host.split(".")
    if len(etykiety) < 2:
        return False
    for etykieta in etykiety:
        if not 1 <= len(etykieta) <= 63:
            return False
        if not all(c.isascii() and (c.isalnum() or c == "-") for c in etykieta):
            return False
        if etykieta[0] == "-" or etykieta[-1] == "-":
            return False
    return etykiety[-1][0].isalpha()


def _host_ascii(host: str) -> str:
    """Nazwa hosta małymi literami, IDN zamienione na punycode (IDNA 2008,
    tak jak robi to urllib3). Rzuca ``NiedozwolonyAdres``."""
    host = host.lower()
    if host.endswith("."):
        host = host[:-1]
    if not host.isascii():
        try:
            host = idna.encode(host, uts46=True).decode("ascii")
        except idna.IDNAError as e:
            raise NiedozwolonyAdres(f"Niepoprawna nazwa hosta: {e}") from None
    if not _nazwa_hosta_poprawna(host):
        raise NiedozwolonyAdres(
            "Adres musi zawierać nazwę serwera (np. „repozytorium.uczelnia.pl”), "
            "a nie adres IP."
        )
    return host


#: Znaki dozwolone bez kodowania w ścieżce i zapytaniu (RFC 3986 + ``%``).
_BEZPIECZNE_W_SCIEZCE = "/:@!$&'()*+,;=-._~%"
_BEZPIECZNE_W_ZAPYTANIU = _BEZPIECZNE_W_SCIEZCE + "?"


def _sprawdz_znaki(url) -> None:
    if not isinstance(url, str) or not url:
        raise NiedozwolonyAdres("Pusty adres.")
    if len(url) > MAX_DLUGOSC_URL:
        raise NiedozwolonyAdres("Adres jest za długi.")
    if "\\" in url:
        raise NiedozwolonyAdres("Adres zawiera niedozwolony znak „\\”.")
    if any(c.isspace() or ord(c) < 0x20 or ord(c) == 0x7F for c in url):
        raise NiedozwolonyAdres("Adres zawiera spacje lub znaki sterujące.")


def _sprawdz_schemat(schemat: str, tylko_publiczne: bool) -> str:
    schemat = schemat.lower()
    if tylko_publiczne:
        if schemat != "https":
            raise NiedozwolonyAdres("Dozwolony jest wyłącznie adres https://.")
    elif schemat not in ("https", "http"):
        raise NiedozwolonyAdres("Dozwolony jest wyłącznie adres http(s)://.")
    return schemat


def _host_i_autorytet(czesci, tylko_publiczne: bool) -> tuple[str, str]:
    """Sprawdzony host i autorytet (``host`` albo ``host:port``) adresu."""
    netloc = czesci.netloc
    if "@" in netloc:
        raise NiedozwolonyAdres(
            "Adres nie może zawierać nazwy użytkownika ani hasła (znak „@”)."
        )
    if "[" in netloc or "]" in netloc:
        raise NiedozwolonyAdres("Adresy IPv6 są niedozwolone.")
    try:
        port = czesci.port
    except ValueError:
        raise NiedozwolonyAdres("Niepoprawny numer portu.") from None

    if tylko_publiczne:
        if port not in (None, 443):
            raise NiedozwolonyAdres("Dozwolony jest wyłącznie port 443.")
        host = _host_ascii(czesci.hostname or "")
        return host, host

    # Usługa z ustawień administratora (GROBID, PBN): dowolny port, ale
    # nazwa hosta nadal tylko z bezpiecznych znaków.
    host = (czesci.hostname or "").lower().rstrip(".")
    if not host or not all(c.isascii() and (c.isalnum() or c in "-.") for c in host):
        raise NiedozwolonyAdres("Niepoprawna nazwa hosta.")
    return host, (host if port is None else f"{host}:{port}")


def sprawdz_url(url: str, *, tylko_publiczne: bool = True) -> str:
    """Zwaliduj adres i zwróć jego kanoniczną postać (składaną na nowo).

    Kanoniczna postać: ``https://<host-ascii><ścieżka>[?zapytanie]`` — bez
    portu, bez danych logowania i bez fragmentu. Rzuca
    :class:`NiedozwolonyAdres`.
    """
    _sprawdz_znaki(url)
    try:
        czesci = urlsplit(url)
    except ValueError as e:
        raise NiedozwolonyAdres(f"Niepoprawny adres: {e}") from None

    schemat = _sprawdz_schemat(czesci.scheme, tylko_publiczne)
    host, autorytet = _host_i_autorytet(czesci, tylko_publiczne)

    sciezka = quote(czesci.path or "/", safe=_BEZPIECZNE_W_SCIEZCE)
    zapytanie_url = quote(czesci.query, safe=_BEZPIECZNE_W_ZAPYTANIU)
    kanoniczny = urlunsplit((schemat, autorytet, sciezka, zapytanie_url, ""))

    # Pas i szelki: urllib3 (który faktycznie wyśle zapytanie) musi widzieć
    # ten sam host, który sprawdziliśmy.
    if (parse_url(kanoniczny).host or "").lower() != host:
        raise NiedozwolonyAdres("Niejednoznaczny adres.")
    return kanoniczny


def host_z_url(url_kanoniczny: str) -> str:
    """Host kanonicznego adresu (po :func:`sprawdz_url`)."""
    return urlsplit(url_kanoniczny).hostname or ""


# --- Rozwiązywanie nazw ----------------------------------------------------


def rozwiaz_ipv4(host: str) -> list[str]:
    """Adresy IPv4 hosta (bez IPv6). Wydzielony seam — testy podmieniają go
    zamiast globalnego ``socket.getaddrinfo``."""
    infos = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
    wynik = []
    for info in infos:
        ip = info[4][0]
        if ip not in wynik:
            wynik.append(ip)
    return wynik


def adres_ip_dozwolony(ip_str: str) -> bool:
    """True tylko dla publicznego adresu IPv4."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if not isinstance(ip, ipaddress.IPv4Address):
        return False
    return ip_is_public(ip)


def _rozwiaz_z_limitem(host: str, limit: float) -> list[str]:
    """:func:`rozwiaz_ipv4` z twardym limitem czasu. ``getaddrinfo`` jest
    blokujące i nie ma własnego limitu, więc pytamy w osobnym wątku; po
    ``limit`` sekundach zgłaszamy błąd, a wątek (demon) kończy się sam, gdy
    resolver systemowy się podda."""
    wynik: dict = {}

    def pytaj():
        try:
            wynik["adresy"] = rozwiaz_ipv4(host)
        except (OSError, UnicodeError, ValueError) as e:
            wynik["blad"] = e

    watek = threading.Thread(target=pytaj, name="bpp-dns", daemon=True)
    watek.start()
    watek.join(max(0.0, limit))
    if watek.is_alive():
        raise PrzekroczonyCzas(f"Serwer DNS nie odpowiedział dla „{host}”.")
    if "blad" in wynik:
        raise wynik["blad"]
    return wynik["adresy"]


def bezpieczne_adresy(host: str, limit: float | None = None) -> list[str]:
    """Rozwiąż host i zwróć listę adresów — tylko gdy KAŻDY jest publicznym
    IPv4. Fail-closed: błąd DNS, pusty wynik albo choćby jeden adres
    niepubliczny → :class:`NiedozwolonyAdres`; DNS dłużej niż ``limit``
    sekund (domyślnie ``TIMEOUT``) → :class:`PrzekroczonyCzas`."""
    try:
        adresy = _rozwiaz_z_limitem(host, TIMEOUT if limit is None else limit)
    except PrzekroczonyCzas:
        # requests.Timeout dziedziczy po OSError — nie zamieniamy go niżej
        # na „nie można rozwiązać nazwy”.
        raise
    except (OSError, UnicodeError, ValueError):
        raise NiedozwolonyAdres(f"Nie można rozwiązać nazwy „{host}”.") from None
    if not adresy:
        raise NiedozwolonyAdres(f"Nazwa „{host}” nie ma adresu IPv4.")
    for ip in adresy:
        if not adres_ip_dozwolony(ip):
            raise NiedozwolonyAdres(
                f"Serwer „{host}” wskazuje na adres niepubliczny — import "
                "z sieci wewnętrznej jest niedozwolony."
            )
    return adresy


# --- Strażnik czasu (zamyka gniazda po terminie) ---------------------------

_gniazda = threading.local()
_oryginalne_create_connection = _urllib3_connection.create_connection


def _create_connection_z_rejestracja(*args, **kwargs):
    sock = _oryginalne_create_connection(*args, **kwargs)
    lista = getattr(_gniazda, "lista", None)
    if lista is not None:
        # Kopia deskryptora, nie samo gniazdo: przy HTTPS urllib3 owija je
        # w ``SSLSocket``, a ``wrap_socket`` odłącza oryginał (``fileno() ==
        # -1``) — ``shutdown()`` na nim rzucałby EBADF i strażnik nie
        # przerwałby żadnego połączenia TLS. ``shutdown()`` na kopii zamyka
        # to samo połączenie TCP. Kopie zamyka strażnik po bloku.
        lista.append(sock.dup())
    return sock


def _zainstaluj_rejestracje_gniazd():
    if getattr(_urllib3_connection.create_connection, "_bpp_rejestr", False):
        return
    _create_connection_z_rejestracja._bpp_rejestr = True
    _urllib3_connection.create_connection = _create_connection_z_rejestracja


_zainstaluj_rejestracje_gniazd()


@contextmanager
def _straznik_czasu(termin: float):
    """Po upływie ``termin`` (``time.monotonic``) zamknij wszystkie gniazda
    otwarte w tym bloku przez urllib3 — przerywa zablokowany odczyt."""
    lista: list = []
    poprzednia = getattr(_gniazda, "lista", None)
    _gniazda.lista = lista

    def zamknij():
        for sock in list(lista):
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # gniazdo już zamknięte — nic do przerwania

    straznik = threading.Timer(max(0.0, termin - time.monotonic()), zamknij)
    straznik.daemon = True
    straznik.start()
    try:
        yield
    finally:
        straznik.cancel()
        # Czekamy na wątek strażnika, żeby nie zamknąć kopii w trakcie
        # ``shutdown()`` (po ``cancel()`` wątek kończy się od razu albo
        # dokańcza zamykanie).
        straznik.join()
        _gniazda.lista = poprzednia
        for kopia in lista:
            kopia.close()


# --- Zapytanie -------------------------------------------------------------


def _nowa_sesja() -> requests.Session:
    sesja = requests.Session()
    # Bez HTTPS_PROXY/NO_PROXY, .netrc i REQUESTS_CA_BUNDLE ze środowiska.
    sesja.trust_env = False
    sesja.max_redirects = 0
    sesja.headers["User-Agent"] = USER_AGENT
    return sesja


def _wyslij_sesja(url, **kwargs):
    sesja = kwargs.pop("sesja")
    metoda = kwargs.pop("metoda")
    return getattr(sesja, metoda.lower())(url, **kwargs)


def _wyslij_get(url, **kwargs):
    """Seam dla testów: jedno zapytanie GET/HEAD bez przekierowań."""
    return _wyslij_sesja(url, **kwargs)


def _wyslij_post(url, **kwargs):
    """Seam dla testów: jedno zapytanie POST/DELETE bez przekierowań."""
    return _wyslij_sesja(url, **kwargs)


def _wyslij(url, **kwargs):
    if kwargs["metoda"] in ("GET", "HEAD"):
        return _wyslij_get(url, **kwargs)
    return _wyslij_post(url, **kwargs)


def _sprawdz_deklarowany_rozmiar(resp, max_bajtow: int) -> None:
    deklarowany = resp.headers.get("Content-Length")
    if deklarowany is None:
        return
    try:
        za_duzo = int(deklarowany) > max_bajtow
    except ValueError:
        return  # nagłówek śmieciowy — liczymy bajty przy odczycie
    if za_duzo:
        resp.close()
        raise ZbytDuzaOdpowiedz("Odpowiedź serwera jest za duża.")


def _limit_hopu(timeout, pozostalo: float):
    """Limit czasu jednego zapytania przycięty do pozostałego budżetu;
    krotka ``(połączenie, odczyt)`` zostaje krotką."""
    if isinstance(timeout, (tuple, list)):
        polaczenie, odczyt = timeout
        return (
            min(polaczenie or pozostalo, pozostalo),
            min(odczyt or pozostalo, pozostalo),
        )
    return min(timeout, pozostalo)


def wczytaj_cialo(resp, *, termin: float, max_bajtow: int | None = None) -> bytes:
    """Wczytaj ciało (``stream=True``) z limitem rozmiaru i terminem.

    Materializuje ``resp._content``, żeby ``resp.text``/``resp.json()``
    działały. Rzuca :class:`ZbytDuzaOdpowiedz` / :class:`PrzekroczonyCzas`
    (i zamyka odpowiedź).
    """
    if max_bajtow is None:
        max_bajtow = MAX_BAJTOW
    _sprawdz_deklarowany_rozmiar(resp, max_bajtow)
    if getattr(resp, "raw", True) is None and isinstance(
        getattr(resp, "_content", None), bytes
    ):
        # Odpowiedź z już wczytanym ciałem (np. zbudowana przez adapter) —
        # sprawdzamy tylko rozmiar.
        if len(resp._content) > max_bajtow:
            raise ZbytDuzaOdpowiedz("Odpowiedź serwera jest za duża.")
        return resp._content
    bufor = bytearray()
    try:
        for porcja in resp.iter_content(_PORCJA):
            bufor += porcja
            if len(bufor) > max_bajtow:
                raise ZbytDuzaOdpowiedz("Odpowiedź serwera jest za duża.")
            if time.monotonic() > termin:
                raise PrzekroczonyCzas("Serwer odpowiadał za długo.")
    except requests.RequestException:
        resp.close()
        if time.monotonic() > termin:
            raise PrzekroczonyCzas("Serwer odpowiadał za długo.") from None
        raise
    except OSError as e:
        # Strażnik czasu zamknął gniazdo w trakcie odczytu.
        resp.close()
        raise PrzekroczonyCzas("Serwer odpowiadał za długo.") from e
    resp._content = bytes(bufor)
    resp._content_consumed = True
    return resp._content


def _wyslij_hop(kanoniczny, host, adresy, kwargs, termin):
    """Jedno zapytanie (bez przekierowań). ``adresy`` — sprawdzone IPv4, do
    których przypinamy połączenie w trybie wyłącznym; ``None`` w trybie
    usługi wewnętrznej."""
    try:
        if adresy is not None:
            with przypinanie_dns.przypnij_host(host, adresy, wylacznie=True):
                resp = _wyslij(kanoniczny, **kwargs)
        else:
            resp = _wyslij(kanoniczny, **kwargs)
    except (requests.ConnectionError, OSError) as e:
        if time.monotonic() > termin:
            raise PrzekroczonyCzas("Serwer odpowiadał za długo.") from e
        raise
    if time.monotonic() > termin:
        # Strażnik zamknął gniazdo w trakcie nagłówków — urllib3 mógł to
        # odczytać jako koniec nagłówków.
        resp.close()
        raise PrzekroczonyCzas("Serwer odpowiadał za długo.")
    return resp


#: Nagłówki, które są danymi logowania (małymi literami).
_NAGLOWKI_LOGOWANIA = frozenset({"authorization", "proxy-authorization", "cookie"})
_FRAGMENTY_NAGLOWKOW_LOGOWANIA = ("token", "key", "secret", "auth", "session")


def _niesie_dane_logowania(headers, auth) -> bool:
    if auth is not None:
        return True
    for nazwa in headers or {}:
        nazwa = str(nazwa).lower()
        if nazwa in _NAGLOWKI_LOGOWANIA or any(
            f in nazwa for f in _FRAGMENTY_NAGLOWKOW_LOGOWANIA
        ):
            return True
    return False


def _serwer(url: str) -> tuple[str, str, int | None]:
    czesci = urlsplit(url)
    domyslny = 443 if czesci.scheme == "https" else 80
    try:
        port = czesci.port or domyslny
    except ValueError:
        port = -1  # niepoprawny port — na pewno nie ten sam serwer
    return (czesci.scheme, (czesci.hostname or "").lower(), port)


def _sprawdz_cel_przekierowania(
    obecny: str, cel: str, *, tylko_publiczne: bool, dane_logowania: bool
) -> None:
    """Przekierowanie na inny serwer jest zabronione w trybie usługi
    wewnętrznej (dostawca nie wskaże innej usługi w sieci) i przy zapytaniu
    z danymi logowania (token nie wycieknie do obcego serwera)."""
    if _serwer(obecny) == _serwer(cel):
        return
    if not tylko_publiczne:
        raise NiedozwolonyAdres(
            "Usługa przekierowała zapytanie na inny serwer — odrzucone."
        )
    if dane_logowania:
        raise NiedozwolonyAdres(
            "Serwer przekierował zapytanie z danymi logowania na inny "
            "serwer — odrzucone."
        )


def _cel_przekierowania(resp, metoda: str) -> str | None:
    """Wartość ``Location`` dla przekierowania, za którym podążamy; ``None``
    dla odpowiedzi innej niż 3xx. Przekierowanie bez ``Location`` albo dla
    metody innej niż GET/HEAD → ``requests.ConnectionError``."""
    if not 300 <= resp.status_code < 400 or resp.status_code == 304:
        return None
    resp.close()
    lokalizacja = resp.headers.get("Location")
    if not lokalizacja or metoda not in ("GET", "HEAD"):
        raise requests.ConnectionError(
            f"Serwer przekierował zapytanie {metoda} (HTTP {resp.status_code})."
        )
    return lokalizacja


def _adresy_hopu(host, adres_ip, tylko_publiczne, pozostalo):
    """Adresy, do których przypinamy połączenie: adres IP z ustawień,
    sprawdzone publiczne IPv4 z DNS (w trybie publicznym) albo ``None``
    (usługa wewnętrzna — zwykłe rozwiązanie nazwy)."""
    if adres_ip:
        return [adres_ip]
    if tylko_publiczne:
        return bezpieczne_adresy(host, min(TIMEOUT, max(0.0, pozostalo)))
    return None


def zapytanie(
    metoda: str,
    url: str,
    *,
    params=None,
    data=None,
    json=None,
    files=None,
    headers: dict | None = None,
    auth=None,
    timeout: float | None = None,
    deadline: float | None = None,
    max_bajtow: int | None = None,
    max_przekierowan: int | None = None,
    tylko_publiczne: bool = True,
    sesja: requests.Session | None = None,
    adres_ip: str | None = None,
) -> requests.Response:
    """Wykonaj zapytanie zgodnie z zasadami modułu i zwróć odpowiedź
    (z wczytanym ciałem, dowolny kod HTTP poza 3xx).

    Przekierowania śledzimy ręcznie tylko dla GET/HEAD; każdy hop przechodzi
    pełną walidację. Rzuca :class:`NiedozwolonyAdres` albo wyjątki
    ``requests`` (w tym :class:`ZbytDuzaOdpowiedz`,
    :class:`PrzekroczonyCzas`, :class:`ZbytWielePrzekierowan`).

    ``sesja`` — sesja wołającego (np. z adapterem połączenia bezpośredniego);
    nie jest zamykana. ``adres_ip`` — adres serwera z ustawień
    administratora: zamiast DNS, bez przekierowań.
    """
    metoda = metoda.upper()
    # Domyślne wartości czytane w chwili wywołania (testy i ustawienia mogą
    # zmienić stałe modułu).
    timeout = TIMEOUT if timeout is None else timeout
    deadline = DEADLINE if deadline is None else deadline
    max_bajtow = MAX_BAJTOW if max_bajtow is None else max_bajtow
    if max_przekierowan is None:
        max_przekierowan = MAX_PRZEKIEROWAN
    if adres_ip:
        max_przekierowan = 0
    termin = time.monotonic() + deadline
    biezacy = url
    wlasna_sesja = sesja is None
    if wlasna_sesja:
        sesja = _nowa_sesja()
    else:
        # Sesja wołającego trzyma połączenia (keep-alive) otwarte przed tym
        # zapytaniem — strażnik czasu ich nie zna i nie mógłby ich przerwać.
        # Każde zapytanie na nowym połączeniu, zamykanym po odpowiedzi.
        headers = {**(headers or {}), "Connection": "close"}
    dane_logowania = _niesie_dane_logowania(headers, auth)
    try:
        with _straznik_czasu(termin):
            for _ in range(max_przekierowan + 1):
                kanoniczny = sprawdz_url(biezacy, tylko_publiczne=tylko_publiczne)
                host = host_z_url(kanoniczny)
                adresy = _adresy_hopu(
                    host, adres_ip, tylko_publiczne, termin - time.monotonic()
                )
                pozostalo = termin - time.monotonic()
                if pozostalo <= 0:
                    raise PrzekroczonyCzas("Serwer odpowiadał za długo.")
                limit = _limit_hopu(timeout, pozostalo)
                kwargs = dict(
                    sesja=sesja,
                    metoda=metoda,
                    params=params,
                    data=data,
                    json=json,
                    files=files,
                    headers=headers,
                    auth=auth,
                    timeout=limit,
                    allow_redirects=False,
                    stream=True,
                )
                resp = _wyslij_hop(kanoniczny, host, adresy, kwargs, termin)
                lokalizacja = _cel_przekierowania(resp, metoda)
                if lokalizacja is not None:
                    biezacy = requests.compat.urljoin(kanoniczny, lokalizacja)
                    _sprawdz_cel_przekierowania(
                        kanoniczny,
                        biezacy,
                        tylko_publiczne=tylko_publiczne,
                        dane_logowania=dane_logowania,
                    )
                    # Parametry są już w adresie docelowym przekierowania.
                    params = None
                    continue

                wczytaj_cialo(resp, termin=termin, max_bajtow=max_bajtow)
                if time.monotonic() > termin:
                    raise PrzekroczonyCzas("Serwer odpowiadał za długo.")
                return resp
    finally:
        if wlasna_sesja:
            sesja.close()
    raise ZbytWielePrzekierowan("Za dużo przekierowań.")


def get(url: str, **kwargs) -> requests.Response:
    return zapytanie("GET", url, **kwargs)


def post(url: str, **kwargs) -> requests.Response:
    return zapytanie("POST", url, **kwargs)


# --- Parsowanie odpowiedzi -------------------------------------------------


def wczytaj_json(dane):
    """``json.loads`` odporny na złośliwie głęboko zagnieżdżone dane:
    ``RecursionError`` zamieniamy na ``ValueError`` (jak każdy błędny JSON)."""
    try:
        return json.loads(dane)
    except RecursionError:
        raise ValueError("JSON jest zbyt głęboko zagnieżdżony.") from None


def json_odpowiedzi(resp):
    """``resp.json()`` z tą samą ochroną co :func:`wczytaj_json`."""
    try:
        return resp.json()
    except RecursionError:
        raise ValueError("JSON jest zbyt głęboko zagnieżdżony.") from None


class _ZawieraDTD(Exception):
    pass


def _odmowa_dtd(*_args):
    raise _ZawieraDTD


def odrzuc_dtd(tekst: str | bytes) -> None:
    """XML z dostawcy nie może zawierać DTD ani deklaracji encji (XXE,
    „billion laughs”). Rzuca ``ValueError``.

    Sprawdza parser (expat), nie wyszukiwanie napisu w bajtach: dokument
    w UTF-16 (czy innym kodowaniu) ma ``<!DOCTYPE`` przeplecione bajtami
    zerowymi i proste wyszukiwanie by go nie zauważyło. Expat sam rozpoznaje
    kodowanie dokładnie tak jak późniejsze ``ElementTree.fromstring``, a na
    deklaracji DTD przerywamy, zanim jakakolwiek encja zostanie rozwinięta."""
    probka = tekst if isinstance(tekst, bytes) else tekst.encode("utf-8", "replace")
    probka = probka.upper()
    if b"<!DOCTYPE" in probka or b"<!ENTITY" in probka:
        # Szybka ścieżka dla zwykłego UTF-8/ASCII (także w niepoprawnym XML).
        raise ValueError("XML zawiera DTD lub deklarację encji.")
    parser = expat.ParserCreate()
    parser.StartDoctypeDeclHandler = _odmowa_dtd
    parser.EntityDeclHandler = _odmowa_dtd
    parser.UnparsedEntityDeclHandler = _odmowa_dtd
    parser.ExternalEntityRefHandler = _odmowa_dtd
    try:
        parser.Parse(tekst, True)
    except _ZawieraDTD:
        raise ValueError("XML zawiera DTD lub deklarację encji.") from None
    except expat.ExpatError:
        # Niepoprawny XML: ten sam błąd zgłosi wołającemu jego parser
        # (``ET.fromstring``) w tym samym miejscu dokumentu — DTD za miejscem
        # błędu nie zostanie przez niego przeczytane.
        return
