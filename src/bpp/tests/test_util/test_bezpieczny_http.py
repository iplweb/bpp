"""Testy bezpiecznego klienta HTTP (``bpp.util.bezpieczny_http``).

Każdy test odpowiada konkretnej luce z przeglądu bezpieczeństwa importera
publikacji (grudzień 2026): rozbieżność parserów URL (odwrotny ukośnik),
dane logowania w adresie, IPv6 i literały IP, IDN, proxy ze środowiska,
serwer sączący dane po bajcie.
"""

import io
import socket
import threading
import time
from unittest.mock import MagicMock

import pytest
import requests

from bpp.util import bezpieczny_http, przypinanie_dns
from bpp.util.bezpieczny_http import (
    NiedozwolonyAdres,
    PrzekroczonyCzas,
    ZbytDuzaOdpowiedz,
    sprawdz_url,
)

PUBLICZNY = "93.184.216.34"


@pytest.fixture
def publiczny_dns(monkeypatch):
    monkeypatch.setattr(bezpieczny_http, "rozwiaz_ipv4", lambda h: [PUBLICZNY])


def _odpowiedz(status=200, body=b"ok", headers=None):
    resp = requests.Response()
    resp.status_code = status
    resp.headers.update(headers or {})
    resp.raw = io.BytesIO(body)
    return resp


# --- Walidacja i postać kanoniczna -----------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        # Rozbieżność urllib.parse / urllib3: urlparse widzi hosta po „@”,
        # urllib3 — przed „\”.
        "https://internal.corp\\@good.example/x",
        "https://good.example\\@internal.corp/",
        "https://good.example/\\..\\x",
        # Dane logowania (także „port@host”).
        "https://user:pw@good.example/",
        "https://user@good.example/",
        "https://good.example:443@evil.example/",
        # IPv6 i literały IPv4 w dowolnym zapisie.
        "https://[2606:4700:4700::1111]/",
        "https://[::ffff:127.0.0.1]/",
        "https://8.8.8.8/",
        "https://134744072/",
        "https://0x7f000001/",
        "https://0177.0.0.1/",
        "https://127.1/",
        # Nazwy bez domeny i spoza składni DNS.
        "https://localhost/",
        "https://intranet/",
        "https://good_example.com/",
        "https://-good.example/",
        # Białe znaki i znaki sterujące.
        "https://good.example /",
        "https://good.example/\r\nX-Header: 1",
        "https://good.example/\x00",
        # Schemat i port.
        "http://good.example/",
        "https://good.example:8443/",
        "ftp://good.example/",
        "",
        "https://" + "a" * 3000 + ".pl/",
    ],
)
def test_sprawdz_url_odrzuca(url):
    with pytest.raises(NiedozwolonyAdres):
        sprawdz_url(url)


@pytest.mark.parametrize(
    "url,oczekiwany",
    [
        ("https://good.example", "https://good.example/"),
        ("https://Good.Example:443/a?b=1#frag", "https://good.example/a?b=1"),
        ("https://good.example./a", "https://good.example/a"),
        # IDNA 2008 (jak urllib3): „ß” zostaje, nie zamienia się na „ss”.
        ("https://faß.de/", "https://xn--fa-hia.de/"),
        # Znaki spoza ASCII w ścieżce są kodowane.
        ("https://good.example/ścieżka", "https://good.example/%C5%9Bcie%C5%BCka"),
        # „@” w ścieżce jest w porządku (to nie autorytet).
        ("https://good.example/a@b", "https://good.example/a@b"),
    ],
)
def test_sprawdz_url_postac_kanoniczna(url, oczekiwany):
    assert sprawdz_url(url) == oczekiwany


def test_tryb_uslugi_wewnetrznej_dopuszcza_http_i_port():
    assert (
        sprawdz_url("http://grobid:8070/api", tylko_publiczne=False)
        == "http://grobid:8070/api"
    )
    for zly in ("http://u:p@grobid/", "http://grobid\\@x/", "gopher://grobid/"):
        with pytest.raises(NiedozwolonyAdres):
            sprawdz_url(zly, tylko_publiczne=False)


# --- Adresy IP ---------------------------------------------------------------


@pytest.mark.parametrize(
    "ip,dozwolony",
    [
        (PUBLICZNY, True),
        ("2606:4700:4700::1111", False),  # IPv6 — nawet publiczny
        ("127.0.0.1", False),
        ("10.0.0.1", False),
        ("169.254.169.254", False),
        ("100.64.0.1", False),
        ("192.88.99.1", False),  # dawny anycast 6to4
        ("0.0.0.0", False),
        ("nie-ip", False),
    ],
)
def test_adres_ip_dozwolony(ip, dozwolony):
    assert bezpieczny_http.adres_ip_dozwolony(ip) is dozwolony


def test_fec0_nie_jest_publiczny():
    import ipaddress

    from bpp.util.ssrf import ip_is_public

    assert not ip_is_public(ipaddress.ip_address("fec0::1"))


def test_rozwiaz_ipv4_pyta_tylko_o_ipv4(monkeypatch):
    zapytania = []

    def getaddrinfo(host, port, family=0, type=0, *a, **k):
        zapytania.append(family)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (PUBLICZNY, port))]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    assert bezpieczny_http.rozwiaz_ipv4("good.example") == [PUBLICZNY]
    assert zapytania == [socket.AF_INET]


def test_jeden_niepubliczny_adres_blokuje(monkeypatch):
    monkeypatch.setattr(
        bezpieczny_http, "rozwiaz_ipv4", lambda h: [PUBLICZNY, "10.0.0.5"]
    )
    with pytest.raises(NiedozwolonyAdres):
        bezpieczny_http.bezpieczne_adresy("good.example")


# --- Przypinanie wyłączne ----------------------------------------------------


def test_wylaczne_przypiecie_odmawia_innych_nazw():
    with przypinanie_dns.przypnij_host("good.example", [PUBLICZNY], wylacznie=True):
        wynik = socket.getaddrinfo("good.example", 443)
        assert wynik[0][4][0] == PUBLICZNY
        with pytest.raises(socket.gaierror):
            socket.getaddrinfo("internal.corp", 443)
    # Poza blokiem tryb wyłączny znika.
    assert not getattr(przypinanie_dns._pin, "wylacznie", False)


def test_rozbieznosc_parsera_nie_dochodzi_do_polaczenia(publiczny_dns, monkeypatch):
    """Adres z „\\@” odrzucamy, zanim cokolwiek zostanie wysłane."""
    wyslij = MagicMock()
    monkeypatch.setattr(bezpieczny_http, "_wyslij_get", wyslij)
    with pytest.raises(NiedozwolonyAdres):
        bezpieczny_http.get("https://internal.corp\\@good.example/x")
    wyslij.assert_not_called()


def test_wyslany_jest_adres_kanoniczny(publiczny_dns, monkeypatch):
    wyslane = []

    def wyslij(url, **kwargs):
        wyslane.append(url)
        return _odpowiedz()

    monkeypatch.setattr(bezpieczny_http, "_wyslij_get", wyslij)
    bezpieczny_http.get("https://Good.Example:443/a#x")
    assert wyslane == ["https://good.example/a"]


# --- Przekierowania ----------------------------------------------------------


@pytest.mark.parametrize(
    "lokalizacja",
    [
        "http://good.example/",
        "https://good.example:8080/",
        "https://internal.corp\\@good.example/",
        "https://user:pw@good.example/",
        "https://[::1]/",
        "https://127.0.0.1/",
    ],
)
def test_przekierowanie_sprawdzane(publiczny_dns, monkeypatch, lokalizacja):
    wyslane = []

    def wyslij(url, **kwargs):
        wyslane.append(url)
        return _odpowiedz(302, b"", {"Location": lokalizacja})

    monkeypatch.setattr(bezpieczny_http, "_wyslij_get", wyslij)
    with pytest.raises(NiedozwolonyAdres):
        bezpieczny_http.get("https://good.example/")
    assert wyslane == ["https://good.example/"]


def test_post_nie_podaza_za_przekierowaniem(publiczny_dns, monkeypatch):
    monkeypatch.setattr(
        bezpieczny_http,
        "_wyslij_post",
        lambda url, **k: _odpowiedz(307, b"", {"Location": "https://x.example/"}),
    )
    with pytest.raises(requests.ConnectionError):
        bezpieczny_http.post("https://good.example/")


def test_limit_przekierowan(publiczny_dns, monkeypatch):
    monkeypatch.setattr(
        bezpieczny_http,
        "_wyslij_get",
        lambda url, **k: _odpowiedz(302, b"", {"Location": "/znowu"}),
    )
    with pytest.raises(requests.TooManyRedirects):
        bezpieczny_http.get("https://good.example/")


# --- Środowisko --------------------------------------------------------------


def test_sesja_ignoruje_proxy_i_netrc(monkeypatch, tmp_path):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.internal:3128")
    monkeypatch.setenv("ALL_PROXY", "http://proxy.internal:3128")
    netrc = tmp_path / ".netrc"
    netrc.write_text("machine good.example login ja password tajne\n")
    netrc.chmod(0o600)
    monkeypatch.setenv("NETRC", str(netrc))

    sesja = bezpieczny_http._nowa_sesja()
    assert sesja.trust_env is False
    ustawienia = sesja.merge_environment_settings(
        "https://good.example/", {}, None, None, None
    )
    assert not ustawienia["proxies"]
    przygotowane = sesja.prepare_request(
        requests.Request("GET", "https://good.example/")
    )
    assert "Authorization" not in przygotowane.headers


# --- Limity rozmiaru i czasu --------------------------------------------------


def test_limit_rozmiaru(publiczny_dns, monkeypatch):
    monkeypatch.setattr(bezpieczny_http, "MAX_BAJTOW", 10)
    monkeypatch.setattr(
        bezpieczny_http, "_wyslij_get", lambda url, **k: _odpowiedz(body=b"x" * 11)
    )
    with pytest.raises(ZbytDuzaOdpowiedz):
        bezpieczny_http.get("https://good.example/")


class _SaczacySerwer:
    """Lokalny serwer HTTP, który wysyła odpowiedź po jednym bajcie co
    ``przerwa`` sekund — każdy odczyt mieści się w limicie gniazda, ale
    całość trwałaby bardzo długo."""

    def __init__(self, przerwa=0.2, w_naglowkach=False, kontekst_tls=None):
        self.przerwa = przerwa
        self.w_naglowkach = w_naglowkach
        self.kontekst_tls = kontekst_tls
        self.gniazdo = socket.socket()
        self.gniazdo.bind(("127.0.0.1", 0))
        self.gniazdo.listen(1)
        self.port = self.gniazdo.getsockname()[1]
        self.stop = threading.Event()
        self.watek = threading.Thread(target=self._obsluz, daemon=True)
        self.watek.start()

    def _obsluz(self):
        polaczenie, _ = self.gniazdo.accept()
        if self.kontekst_tls is not None:
            try:
                polaczenie = self.kontekst_tls.wrap_socket(
                    polaczenie, server_side=True
                )
            except OSError:
                return  # klient zerwał uzgadnianie TLS
        with polaczenie:
            polaczenie.recv(65536)
            if self.w_naglowkach:
                naglowki = b"HTTP/1.1 200 OK\r\n"
                polaczenie.sendall(naglowki)
                dane = b"X-Sacz: " + b"a" * 10_000
            else:
                polaczenie.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 100000\r\n\r\n")
                dane = b"a" * 100_000
            for bajt in dane:
                if self.stop.is_set():
                    return
                try:
                    polaczenie.sendall(bytes([bajt]))
                except OSError:
                    return  # klient zamknął połączenie — o to chodzi
                time.sleep(self.przerwa)

    def zamknij(self):
        self.stop.set()
        self.gniazdo.close()


@pytest.mark.parametrize("w_naglowkach", [False, True])
def test_termin_calkowity_przerywa_saczenie(w_naglowkach):
    """Serwer sączący dane po bajcie (każdy odczyt mieści się w limicie
    gniazda) nie trzyma workera dłużej niż budżet czasu — strażnik zamyka
    gniazdo, także w trakcie nagłówków.

    Lokalny serwer na 127.0.0.1 nie przeszedłby walidacji w trybie
    publicznym, więc używamy trybu usługi wewnętrznej; strażnik działa tak
    samo w obu trybach."""
    serwer = _SaczacySerwer(przerwa=0.05, w_naglowkach=w_naglowkach)
    start = time.monotonic()
    try:
        with pytest.raises(PrzekroczonyCzas):
            bezpieczny_http.zapytanie(
                "GET",
                f"http://127.0.0.1:{serwer.port}/",
                timeout=1,
                deadline=1.5,
                tylko_publiczne=False,
            )
    finally:
        serwer.zamknij()
    assert time.monotonic() - start < 5


def _certyfikat_dla_127(katalog):
    """Samopodpisany certyfikat dla IP 127.0.0.1 → (plik_certyfikatu, plik_klucza)."""
    import datetime
    import ipaddress

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    klucz = ec.generate_private_key(ec.SECP256R1())
    nazwa = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    teraz = datetime.datetime.now(datetime.UTC)
    certyfikat = (
        x509.CertificateBuilder()
        .subject_name(nazwa)
        .issuer_name(nazwa)
        .public_key(klucz.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(teraz - datetime.timedelta(days=1))
        .not_valid_after(teraz + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
        .sign(klucz, hashes.SHA256())
    )
    plik_cert = katalog / "cert.pem"
    plik_klucza = katalog / "klucz.pem"
    plik_cert.write_bytes(certyfikat.public_bytes(serialization.Encoding.PEM))
    plik_klucza.write_bytes(
        klucz.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return plik_cert, plik_klucza


@pytest.mark.parametrize("w_naglowkach", [False, True])
def test_termin_calkowity_przerywa_saczenie_po_tls(tmp_path, w_naglowkach):
    """Jak wyżej, ale przez HTTPS. urllib3 owija gniazdo w ``SSLSocket``,
    a ``wrap_socket`` odłącza oryginał — strażnik musi przerwać połączenie
    mimo to (wcześniej ``shutdown()`` na odłączonym gnieździe rzucał EBADF,
    połykany po cichu, i odczyt trwał do limitu zadania Celery)."""
    import ssl

    plik_cert, plik_klucza = _certyfikat_dla_127(tmp_path)
    kontekst = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    kontekst.load_cert_chain(plik_cert, plik_klucza)
    serwer = _SaczacySerwer(
        przerwa=0.05, w_naglowkach=w_naglowkach, kontekst_tls=kontekst
    )
    sesja = requests.Session()
    sesja.trust_env = False
    sesja.verify = str(plik_cert)
    start = time.monotonic()
    try:
        with pytest.raises(PrzekroczonyCzas):
            bezpieczny_http.zapytanie(
                "GET",
                f"https://127.0.0.1:{serwer.port}/",
                timeout=1,
                deadline=1.5,
                tylko_publiczne=False,
                sesja=sesja,
            )
    finally:
        serwer.zamknij()
        sesja.close()
    assert time.monotonic() - start < 5


# --- Parsowanie odpowiedzi ---------------------------------------------------


def test_wczytaj_json_gleboko_zagniezdzony():
    with pytest.raises(ValueError):
        bezpieczny_http.wczytaj_json("[" * 200_000 + "]" * 200_000)


@pytest.mark.parametrize(
    "xml",
    [
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>',
        "<!doctype x><x/>",
        b"<!ENTITY a 'b'>",
    ],
)
def test_odrzuc_dtd(xml):
    with pytest.raises(ValueError):
        bezpieczny_http.odrzuc_dtd(xml)


@pytest.mark.parametrize(
    "xml",
    [
        '<?xml version="1.0" encoding="UTF-16"?>'
        '<!DOCTYPE a [<!ENTITY e "xxxx">]><a>&e;</a>'.encode("utf-16"),
        '<?xml version="1.0" encoding="UTF-16BE"?><!DOCTYPE a><a/>'.encode("utf-16-be"),
    ],
)
def test_odrzuc_dtd_w_utf16(xml):
    """DTD w UTF-16 ma bajty zerowe między literami — sprawdza parser."""
    with pytest.raises(ValueError):
        bezpieczny_http.odrzuc_dtd(xml)


def test_odrzuc_dtd_przepuszcza_zwykly_xml_w_utf16():
    bezpieczny_http.odrzuc_dtd(
        '<?xml version="1.0" encoding="UTF-16"?><a>ż</a>'.encode("utf-16")
    )


# --- Przekierowania a dane logowania i usługi wewnętrzne -------------------


def _przekieruj_na(monkeypatch, lokalizacja):
    wyslane = []

    def wyslij(url, **kwargs):
        wyslane.append((url, kwargs.get("headers"), kwargs.get("auth")))
        if len(wyslane) == 1:
            return _odpowiedz(302, b"", {"Location": lokalizacja})
        return _odpowiedz(200, b"ok")

    monkeypatch.setattr(bezpieczny_http, "_wyslij_get", wyslij)
    return wyslane


@pytest.mark.parametrize(
    "kwargs",
    [
        {"headers": {"Authorization": "Bearer tajny"}},
        {"headers": {"X-App-Token": "tajny"}},
        {"headers": {"X-User-Token": "tajny"}},
        {"headers": {"Cookie": "sesja=1"}},
        {"headers": {"X-Api-Key": "tajny"}},
        {"auth": object()},  # dowolny obiekt auth (requests.auth.AuthBase itp.)
    ],
)
def test_dane_logowania_nie_ida_na_inny_serwer(publiczny_dns, monkeypatch, kwargs):
    wyslane = _przekieruj_na(monkeypatch, "https://attacker.example/")
    with pytest.raises(NiedozwolonyAdres):
        bezpieczny_http.get("https://ops.epo.example/x", **kwargs)
    assert [u for u, _h, _a in wyslane] == ["https://ops.epo.example/x"]


def test_dane_logowania_przekierowanie_w_obrebie_serwera(publiczny_dns, monkeypatch):
    wyslane = _przekieruj_na(monkeypatch, "/inna/sciezka")
    resp = bezpieczny_http.get(
        "https://ops.epo.example/x", headers={"Authorization": "Bearer t"}
    )
    assert resp.status_code == 200
    assert [u for u, _h, _a in wyslane][-1] == "https://ops.epo.example/inna/sciezka"


def test_bez_danych_logowania_przekierowanie_na_inny_serwer(publiczny_dns, monkeypatch):
    wyslane = _przekieruj_na(monkeypatch, "https://inny.example/")
    assert bezpieczny_http.get("https://strona.example/").status_code == 200
    assert [u for u, _h, _a in wyslane][-1] == "https://inny.example/"


@pytest.mark.parametrize(
    "lokalizacja",
    [
        "http://169.254.169.254/latest/meta-data/",
        "http://localhost:8080/",
        "https://pbn.example/",  # inny schemat niż usługa
        "http://pbn.example:8080/",  # inny port
    ],
)
def test_usluga_wewnetrzna_nie_przekierowuje_na_inny_serwer(monkeypatch, lokalizacja):
    wyslane = _przekieruj_na(monkeypatch, lokalizacja)
    with pytest.raises(NiedozwolonyAdres):
        bezpieczny_http.get("http://pbn.example/api", tylko_publiczne=False)
    assert len(wyslane) == 1


def test_usluga_wewnetrzna_przekierowanie_w_obrebie_serwera(monkeypatch):
    wyslane = _przekieruj_na(monkeypatch, "/api/v2")
    resp = bezpieczny_http.get("http://pbn.example/api", tylko_publiczne=False)
    assert resp.status_code == 200
    assert wyslane[-1][0] == "http://pbn.example/api/v2"


def test_adres_ip_z_ustawien_bez_dns_i_bez_przekierowan(monkeypatch):
    monkeypatch.setattr(
        bezpieczny_http, "rozwiaz_ipv4", lambda h: pytest.fail("bez DNS")
    )
    wyslane = _przekieruj_na(monkeypatch, "/x")
    with pytest.raises(requests.TooManyRedirects):
        bezpieczny_http.get("https://repo.example/", adres_ip="172.16.1.10")
    assert len(wyslane) == 1


# --- DNS w terminie --------------------------------------------------------


def test_zawieszony_dns_konczy_sie_w_terminie(monkeypatch):
    zwolnij = threading.Event()

    def wolny_dns(host):
        zwolnij.wait(10)
        return ["93.184.216.34"]

    monkeypatch.setattr(bezpieczny_http, "rozwiaz_ipv4", wolny_dns)
    monkeypatch.setattr(
        bezpieczny_http, "_wyslij_get", lambda url, **k: pytest.fail("bez wysyłki")
    )
    start = time.monotonic()
    try:
        with pytest.raises(PrzekroczonyCzas):
            bezpieczny_http.get("https://wolny.example/", timeout=0.5, deadline=1)
    finally:
        zwolnij.set()
    assert time.monotonic() - start < 3
