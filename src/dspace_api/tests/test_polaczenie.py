"""Połączenie bezpośrednie z serwerem DSpace po adresie IP
(``Uczelnia.dspace_adres_ip``, ``dspace_api.polaczenie``)."""

import datetime
import http.server
import socket
import ssl
import threading
from unittest import mock

import pytest
import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from django.core.exceptions import ValidationError
from model_bakery import baker
from requests.adapters import HTTPAdapter

from bpp.util import przypinanie_dns
from bpp.util.ssrf import waliduj_adres_ip_polaczenia_bezposredniego
from dspace_api.client import DSpaceClient
from dspace_api.polaczenie import (
    AdapterPrzypietegoAdresu,
    przypnij_adres,
    przypnij_adres_uczelni,
)
from dspace_api.wyszukiwanie import PublicznyKlientDSpace, sprawdz_api_dspace

API = "https://repozytorium.uczelnia.test/server/api"


# --- Montowanie adaptera ---------------------------------------------------


def test_puste_ip_nie_zmienia_sesji():
    session = requests.Session()
    przypnij_adres(session, API, "")
    adapter = session.get_adapter(API)
    assert type(adapter) is HTTPAdapter


def test_adapter_tylko_dla_hosta_z_adresu_api():
    session = przypnij_adres(requests.Session(), API, "172.16.1.10")
    adapter = session.get_adapter(f"{API}/core/items")
    assert isinstance(adapter, AdapterPrzypietegoAdresu)
    assert adapter.ip == "172.16.1.10"
    assert isinstance(
        session.get_adapter("https://repozytorium.uczelnia.test:443/server/api"),
        AdapterPrzypietegoAdresu,
    )
    for inny in (
        "https://example.com/",
        "https://repozytorium.uczelnia.test.evil.example/",
        "http://repozytorium.uczelnia.test/",
    ):
        assert type(session.get_adapter(inny)) is HTTPAdapter, inny


def test_adapter_przypina_rozwiazanie_nazwy_tylko_na_czas_zadania(monkeypatch):
    """W ``send`` nazwa hosta rozwiązuje się na przypięty IP; po żądaniu —
    znów normalnie."""
    widziane = {}

    def fake_send(self, request, **kwargs):
        widziane["ip"] = socket.getaddrinfo("repozytorium.uczelnia.test", 443)[0][4][0]
        widziane["url"] = request.url
        return requests.Response()

    monkeypatch.setattr(HTTPAdapter, "send", fake_send)
    session = przypnij_adres(requests.Session(), API, "172.16.1.10")
    session.get(f"{API}/core/collections")
    assert widziane["ip"] == "172.16.1.10"
    # URL bez zmian — nazwa hosta zostaje (Host, SNI, certyfikat, ciasteczka).
    assert widziane["url"] == f"{API}/core/collections"
    assert getattr(przypinanie_dns._pin, "hosts", None) in (None, {})


@pytest.mark.django_db
def test_dspace_client_i_klient_publiczny_dostaja_adapter():
    uczelnia = baker.make(
        "bpp.Uczelnia", dspace_api_endpoint=API, dspace_adres_ip="172.16.1.10"
    )
    klient = DSpaceClient(uczelnia)
    assert isinstance(
        klient._raw.session.get_adapter(f"{API}/core/items"),
        AdapterPrzypietegoAdresu,
    )
    publiczny = PublicznyKlientDSpace(API, adres_ip="172.16.1.10")
    assert isinstance(
        publiczny.session.get_adapter(f"{API}/discover/search/objects"),
        AdapterPrzypietegoAdresu,
    )


@pytest.mark.django_db
def test_bez_adresu_ip_klient_bez_zmian():
    uczelnia = baker.make("bpp.Uczelnia", dspace_api_endpoint=API)
    klient = DSpaceClient(uczelnia)
    assert type(klient._raw.session.get_adapter(API)) is HTTPAdapter
    assert (
        type(przypnij_adres_uczelni(requests.Session(), uczelnia).get_adapter(API))
        is HTTPAdapter
    )


# --- Prawdziwe połączenie TLS: IP z ustawień, certyfikat po nazwie ---------


def _certyfikat(tmp_path, nazwa):
    """CA + certyfikat serwera dla ``nazwa``; zwraca (ca.pem, cert, klucz)."""
    teraz = datetime.datetime.now(datetime.UTC)
    ca_klucz = ec.generate_private_key(ec.SECP256R1())
    ca_nazwa = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Testowe CA")])
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_nazwa)
        .issuer_name(ca_nazwa)
        .public_key(ca_klucz.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(teraz - datetime.timedelta(days=1))
        .not_valid_after(teraz + datetime.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(ca_klucz.public_key()), False
        )
        .sign(ca_klucz, hashes.SHA256())
    )
    klucz = ec.generate_private_key(ec.SECP256R1())
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, nazwa)]))
        .issuer_name(ca_nazwa)
        .public_key(klucz.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(teraz - datetime.timedelta(days=1))
        .not_valid_after(teraz + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(nazwa)]), False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_klucz.public_key()),
            False,
        )
        .add_extension(
            x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), False
        )
        .sign(ca_klucz, hashes.SHA256())
    )
    ca_pem = tmp_path / "ca.pem"
    ca_pem.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    cert_pem = tmp_path / "cert.pem"
    cert_pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    klucz_pem = tmp_path / "klucz.pem"
    klucz_pem.write_bytes(
        klucz.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return ca_pem, cert_pem, klucz_pem


@pytest.fixture
def serwer_https(tmp_path):
    """Serwer HTTPS na 127.0.0.1 z certyfikatem dla ``repozytorium.uczelnia.test``
    (nazwa nie istnieje w DNS). Zwraca (port, ca.pem, lista nagłówków Host)."""
    ca_pem, cert_pem, klucz_pem = _certyfikat(tmp_path, "repozytorium.uczelnia.test")
    hosty = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hosty.append(self.headers.get("Host"))
            body = b'{"dspaceServer": "test"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass  # bez szumu w wyjściu testów

    serwer = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    kontekst = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    kontekst.minimum_version = ssl.TLSVersion.TLSv1_2
    kontekst.load_cert_chain(cert_pem, klucz_pem)
    serwer.socket = kontekst.wrap_socket(serwer.socket, server_side=True)
    watek = threading.Thread(target=serwer.serve_forever, daemon=True)
    watek.start()
    yield serwer.server_address[1], ca_pem, hosty
    serwer.shutdown()
    serwer.server_close()


def test_polaczenie_idzie_na_ip_a_certyfikat_po_nazwie(serwer_https):
    port, ca_pem, hosty = serwer_https
    api = f"https://repozytorium.uczelnia.test:{port}/server/api"
    session = requests.Session()
    session.verify = str(ca_pem)
    przypnij_adres(session, api, "127.0.0.1")

    res = session.get(api, timeout=5)

    assert res.json() == {"dspaceServer": "test"}
    assert hosty == [f"repozytorium.uczelnia.test:{port}"]


def test_sprawdz_api_dspace_odrzuca_port_inny_niz_443():
    """Repozytorium tylko przez https na 443 — inny port odrzucony, zanim
    pójdzie jakiekolwiek zapytanie."""
    session = mock.Mock()
    with pytest.raises(ValidationError, match="443"):
        sprawdz_api_dspace(
            "https://repozytorium.uczelnia.test:8443/server/api", session=session
        )
    session.get.assert_not_called()


def test_wyszukiwanie_z_adresem_ip_laczy_sie_tylko_z_nim(monkeypatch):
    """Z ``dspace_adres_ip`` zapytanie idzie na ten adres (DNS nie jest
    pytany), a rozwiązanie innej nazwy w trakcie zapytania jest błędem."""
    from bpp.util import bezpieczny_http
    from dspace_api.tests.odpowiedz import odpowiedz_json

    monkeypatch.setattr(
        bezpieczny_http,
        "rozwiaz_ipv4",
        lambda host: pytest.fail("DNS nie powinien być pytany"),
    )
    widziane = {}

    def fake_get(url, **kwargs):
        widziane["ip"] = socket.getaddrinfo("repozytorium.uczelnia.test", 443)[0][4][0]
        with pytest.raises(socket.gaierror):
            socket.getaddrinfo("inny.example.org", 443)
        return odpowiedz_json({"dspaceServer": "test"})

    session = mock.Mock()
    session.get.side_effect = fake_get
    dane = sprawdz_api_dspace(API, session=session, adres_ip="172.16.1.10")
    assert dane == {"dspaceServer": "test"}
    assert widziane["ip"] == "172.16.1.10"


def test_wyszukiwanie_odrzuca_przekierowanie():
    from dspace_api.tests.odpowiedz import odpowiedz_json

    session = mock.Mock()
    session.get.return_value = odpowiedz_json(
        {}, status=302, naglowki={"Location": "https://repozytorium.uczelnia.test/x"}
    )
    klient = PublicznyKlientDSpace(API, session=session)
    with pytest.raises(requests.TooManyRedirects):
        klient.szukaj("x")
    assert session.get.call_count == 1


def test_bez_adresu_ip_nazwa_rozwiazywana_normalnie(serwer_https):
    """Kontrola: bez przypięcia nazwa (spoza DNS) się nie rozwiązuje."""
    port, ca_pem, _hosty = serwer_https
    session = requests.Session()
    session.verify = str(ca_pem)
    with pytest.raises(requests.ConnectionError):
        session.get(f"https://repozytorium.uczelnia.test:{port}/server/api", timeout=5)


def test_certyfikat_na_inna_nazwe_odrzucony(serwer_https):
    """Przypięcie IP nie wyłącza weryfikacji: certyfikat serwera wystawiono
    na repozytorium.uczelnia.test, a łączymy się jako inny.uczelnia.test."""
    port, ca_pem, hosty = serwer_https
    api = f"https://inny.uczelnia.test:{port}/server/api"
    session = requests.Session()
    session.verify = str(ca_pem)
    przypnij_adres(session, api, "127.0.0.1")
    with pytest.raises(requests.exceptions.SSLError):
        session.get(api, timeout=5)
    assert hosty == []


# --- Walidacja pola --------------------------------------------------------


@pytest.mark.parametrize(
    "adres", ["172.16.101.63", "10.1.2.3", "192.168.0.5", "100.64.1.1", "fd00::5"]
)
def test_adresy_prywatne_dozwolone(adres):
    waliduj_adres_ip_polaczenia_bezposredniego(adres)


@pytest.mark.parametrize(
    "adres",
    [
        "127.0.0.1",
        "::1",
        "169.254.169.254",
        "fe80::1",
        "0.0.0.0",
        "224.0.0.1",
        "240.0.0.1",
        "::ffff:127.0.0.1",
        "nie-ip",
    ],
)
def test_adresy_niedozwolone(adres):
    with pytest.raises(ValidationError):
        waliduj_adres_ip_polaczenia_bezposredniego(adres)


@pytest.mark.django_db
def test_model_odrzuca_loopback_i_ip_bez_adresu_api():
    uczelnia = baker.make("bpp.Uczelnia", dspace_api_endpoint=API)
    uczelnia.dspace_adres_ip = "127.0.0.1"
    with pytest.raises(ValidationError) as e:
        uczelnia.clean()
    assert "dspace_adres_ip" in e.value.message_dict

    uczelnia.dspace_adres_ip = "172.16.101.63"
    uczelnia.clean()

    uczelnia.dspace_api_endpoint = ""
    with pytest.raises(ValidationError) as e:
        uczelnia.clean()
    assert "dspace_adres_ip" in e.value.message_dict


@pytest.mark.django_db
def test_adres_ip_dla_tylko_tego_samego_hosta():
    from dspace_api.admin import _adres_ip_dla

    uczelnia = baker.make(
        "bpp.Uczelnia", dspace_api_endpoint=API, dspace_adres_ip="172.16.1.10"
    )
    assert _adres_ip_dla(uczelnia, API + "/") == "172.16.1.10"
    assert _adres_ip_dla(uczelnia, "https://inne.uczelnia.test/server/api") == ""
