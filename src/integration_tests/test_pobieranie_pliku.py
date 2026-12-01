"""Eksport pobierany skryptem: strona zostaje także, gdy serwer zawiedzie
(bpp/js/blokada-wysylania.js, django_bpp/pobieranie.py)."""

import http.client
import socket
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import pytest
from django.contrib.sessions.models import Session
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Wydawnictwo_Zwarte
from django_bpp.playwright_util import wait_for_page_load
from integration_tests.test_podwojne_klikniecie import (
    _kliknij,
    _licz_zadania,
    _wstaw_formularz,
)

KOMUNIKAT = "[data-blokada-komunikat]"
LISTA = "admin:bpp_wydawnictwo_zwarte_changelist"
PLIK = "/__plik__/"


class _Posrednik(BaseHTTPRequestHandler):
    """Prawdziwy serwer HTTP przed aplikacją: potrafi zerwać połączenie."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _zerwij(self):
        # SO_LINGER=0 → RST, jak po zabiciu procesu serwera.
        self.connection.setsockopt(
            socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)
        )
        self.close_connection = True
        self.connection.close()

    def _wyslij(self, status, naglowki, tresc):
        self.send_response_only(status)
        for nazwa, wartosc in naglowki:
            self.send_header(nazwa, wartosc)
        self.send_header("Content-Length", str(len(tresc)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(tresc)
        self.close_connection = True

    def _obsluz(self):
        s = self.server
        tresc = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        awaria = s.awaria if self.command == "POST" else None
        if self.command == "POST":
            s.posty.append((self.path, tresc))
            time.sleep(s.opoznienie)
        if awaria == "przed":
            return self._zerwij()
        if awaria in ("polowa", "polowa-chunked"):
            self.send_response_only(200)
            self.send_header("Content-Disposition", 'attachment; filename="a.xlsx"')
            if awaria == "polowa":
                self.send_header("Content-Length", "1000000")
            else:
                self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.write(b"400\r\n" + b"x" * 1024 + b"\r\n")
            self.wfile.flush()
            time.sleep(0.3)
            return self._zerwij()
        if awaria == 500:
            return self._wyslij(500, [("Content-Type", "text/html")], b"<h1>500</h1>")
        if isinstance(awaria, str):  # gotowy Content-Disposition
            return self._wyslij(
                200,
                [
                    ("Content-Disposition", awaria),
                    ("Content-Type", "application/octet-stream"),
                ],
                b"dane",
            )
        polaczenie = http.client.HTTPConnection(*s.cel, timeout=60)
        naglowki = {k: v for k, v in self.headers.items() if k.lower() != "connection"}
        polaczenie.request(self.command, self.path, tresc or None, naglowki)
        odp = polaczenie.getresponse()
        dane = odp.read()
        polaczenie.close()
        pominiete = {"content-length", "connection", "transfer-encoding"}
        self._wyslij(
            odp.status,
            [
                (k.removesuffix("-Report-Only") if s.csp_wymuszane else k, v)
                for k, v in odp.getheaders()
                if k.lower() not in pominiete
            ],
            dane,
        )

    do_GET = do_POST = _obsluz


@pytest.fixture
def serwer(channels_live_server):
    cel = urlsplit(channels_live_server.url)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Posrednik)
    httpd.daemon_threads = True
    httpd.cel = (cel.hostname, cel.port)
    httpd.awaria = None
    httpd.opoznienie = 0
    httpd.csp_wymuszane = False
    httpd.posty = []
    httpd.url = f"http://localhost:{httpd.server_port}"
    watek = threading.Thread(target=httpd.serve_forever, daemon=True)
    watek.start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def lista(admin_page: Page, serwer, uczelnia):
    """Lista z dwoma rekordami, zaznaczony jeden, wybrany eksport XLSX."""
    for tytul in ("Pierwszy", "Drugi"):
        baker.make(Wydawnictwo_Zwarte, tytul_oryginalny=tytul)
    admin_page.goto(serwer.url + reverse(LISTA))
    wait_for_page_load(admin_page)
    admin_page.locator("input.action-select").first.check()
    admin_page.select_option("select[name=action]", "export_selected_xlsx")
    # Znacznik tej samej, niepodmienionej strony.
    admin_page.evaluate("window.bppTaSama = true")
    return admin_page


@pytest.fixture
def przycisk(lista):
    return lista.locator("button[name=index]")


def _strona_zostala(page: Page, przycisk):
    assert page.evaluate("window.bppTaSama") is True
    expect(przycisk).not_to_have_attribute("aria-disabled", "true")
    expect(przycisk).not_to_have_text("Przygotowuję…")
    assert page.locator("input.action-select").first.is_checked()
    assert page.locator("select[name=action]").input_value() == "export_selected_xlsx"


def test_sukces_i_podwojny_klik(lista: Page, przycisk, serwer):
    serwer.opoznienie = 1
    with lista.expect_download() as pobranie:
        _kliknij(przycisk)
        expect(przycisk).to_have_text("Przygotowuję…")
        _kliknij(przycisk)
    assert pobranie.value.suggested_filename == "export.xlsx"
    with open(pobranie.value.path(), "rb") as f:
        assert f.read(2) == b"PK"
    _strona_zostala(lista, przycisk)
    expect(lista.locator(KOMUNIKAT)).to_have_count(0)
    assert len(serwer.posty) == 1
    tresc = serwer.posty[0][1].decode()
    for pole in ("index=0", "action=export_selected_xlsx", "csrfmiddlewaretoken="):
        assert pole in tresc
    # Kolejny eksport od razu działa.
    with lista.expect_download():
        _kliknij(przycisk)
    assert len(serwer.posty) == 2


@pytest.mark.parametrize("awaria", ["przed", "polowa", "polowa-chunked", 500])
def test_blad_serwera_strona_zostaje_i_ponowienie(
    lista: Page, przycisk, serwer, awaria
):
    pobrania = []
    lista.on("download", lambda d: pobrania.append(d))
    serwer.awaria = awaria
    _kliknij(przycisk)
    komunikat = lista.locator(KOMUNIKAT)
    expect(komunikat).to_contain_text("Błąd, pliku nie pobrano", timeout=10000)
    expect(komunikat).to_have_attribute("aria-live", "polite")
    _strona_zostala(lista, przycisk)
    assert pobrania == []
    assert len(serwer.posty) == 1

    serwer.awaria = None
    with lista.expect_download():
        _kliknij(przycisk)
    expect(komunikat).to_have_count(0)
    _strona_zostala(lista, przycisk)
    assert len(serwer.posty) == 2


def test_wygasla_sesja(lista: Page, przycisk, serwer):
    Session.objects.all().delete()
    _kliknij(przycisk)
    expect(lista.locator(KOMUNIKAT)).to_contain_text("zaloguj się ponownie")
    _strona_zostala(lista, przycisk)
    assert len(serwer.posty) == 1


def test_brak_wyboru_komunikat_admina_nie_przepada(lista: Page, przycisk, serwer):
    """Nic nie zaznaczono: Django przekierowuje z komunikatem zamiast pliku."""
    lista.evaluate(
        """() => {
            // Zaznaczenie znika dopiero po stronie żądania.
            document.querySelectorAll("input.action-select").forEach(
                c => { c.checked = false; });
        }"""
    )
    _kliknij(przycisk)
    expect(lista.locator(".grp-messagelist")).to_be_visible()
    expect(lista.locator(KOMUNIKAT)).to_have_count(0)
    assert len(serwer.posty) == 1


def test_formularz_eksportu_bledy_walidacji_widoczne(
    admin_page: Page, serwer, uczelnia
):
    baker.make(Wydawnictwo_Zwarte, tytul_oryginalny="Do eksportu")
    url = reverse("admin:bpp_wydawnictwo_zwarte_export")
    admin_page.goto(serwer.url + url)
    wait_for_page_load(admin_page)
    admin_page.locator("[name=django-import-export-format]").evaluate(
        "p => p.append(new Option('zły', '99', true, true))"
    )
    _kliknij(admin_page.locator("#export_form [type=submit]"))
    expect(admin_page.locator("#export_form .errorlist").first).to_be_visible()
    assert admin_page.url == serwer.url + url
    assert [p for p, _ in serwer.posty] == [url]

    # Strona jest prawdziwa: poprawiony formularz pobiera plik.
    admin_page.goto(serwer.url + url)
    wait_for_page_load(admin_page)
    with admin_page.expect_download():
        _kliknij(admin_page.locator("#export_form [type=submit]"))


def test_raport_plik_pobierany_html_zwyczajnie(admin_page: Page, serwer, uczelnia):
    url = reverse("bpp:ranking_autorow_formularz")
    admin_page.goto(serwer.url + url)
    wait_for_page_load(admin_page)
    admin_page.evaluate("window.bppTaSama = true")
    przycisk = admin_page.locator("[data-pobieranie] [type=submit]").first
    napis = przycisk.input_value()
    admin_page.select_option("select[name=_export]", "xlsx")
    with admin_page.expect_download() as pobranie:
        _kliknij(przycisk)
        _kliknij(przycisk)
    assert pobranie.value.suggested_filename.endswith(".xlsx")
    assert admin_page.evaluate("window.bppTaSama") is True
    expect(przycisk).to_have_value(napis)
    expect(przycisk).not_to_have_attribute("aria-disabled", "true")
    assert len(serwer.posty) == 1

    admin_page.select_option("select[name=_export]", "html")
    _kliknij(przycisk)
    admin_page.wait_for_url(lambda u: "wybierz" not in u)
    assert "X-BPP-Pobieranie" not in admin_page.content()


@pytest.mark.parametrize(
    "naglowek,nazwa",
    [
        (
            "attachment; filename*=UTF-8''za%C5%BC%C3%B3%C5%82%C4%87%20raport.xlsx",
            "zażółć raport.xlsx",
        ),
        (
            "attachment; filename=\"awaryjna.xlsx\"; filename*=utf-8''%C5%BC.xlsx",
            "ż.xlsx",
        ),
        ('attachment; filename="zwykła \\"x\\".bib"'.replace("ł", "l"), None),
        ("attachment; filename=bez-cudzyslowu.csv", "bez-cudzyslowu.csv"),
    ],
)
def test_nazwa_pliku(admin_page: Page, serwer, uczelnia, naglowek, nazwa):
    admin_page.goto(serwer.url + reverse("admin:index"))
    wait_for_page_load(admin_page)
    serwer.awaria = naglowek
    przycisk = _wstaw_formularz(admin_page, 'data-pobieranie=""', adres=PLIK)
    with admin_page.expect_download() as pobranie:
        _kliknij(przycisk)
    if nazwa is None:  # cudzysłów w nazwie przeglądarka zastępuje po swojemu
        assert pobranie.value.suggested_filename.startswith("zwykla")
    else:
        # WebKit Playwrighta zamienia odstęp na podkreślnik.
        assert pobranie.value.suggested_filename in (nazwa, nazwa.replace(" ", "_"))
    assert b"ktory=a" in serwer.posty[0][1]


def test_akcja_bez_oznaczenia_wysylana_zwyczajnie(lista: Page, przycisk, serwer):
    zadania = _licz_zadania(lista, reverse(LISTA))
    lista.select_option("select[name=action]", "delete_selected")
    _kliknij(przycisk)
    expect(lista.locator("input[name=post]")).not_to_have_count(0)
    assert "x-bpp-pobieranie" not in zadania[0].headers


def test_opuszczenie_strony_przerywa_bez_komunikatu(lista: Page, przycisk, serwer):
    bledy = []
    lista.on("console", lambda m: m.type == "error" and bledy.append(m.text))
    serwer.opoznienie = 2
    _kliknij(przycisk)
    expect(przycisk).to_have_text("Przygotowuję…")
    lista.goto(serwer.url + reverse("admin:index"))
    wait_for_page_load(lista)
    lista.wait_for_timeout(2500)
    expect(lista.locator(KOMUNIKAT)).to_have_count(0)
    assert [b for b in bledy if "Pobieranie pliku" in b] == []


def test_pobieranie_przy_wymuszonej_polityce_csp(admin_page: Page, serwer, uczelnia):
    serwer.csp_wymuszane = True
    baker.make(Wydawnictwo_Zwarte, tytul_oryginalny="Do eksportu")
    odp = admin_page.goto(serwer.url + reverse(LISTA))
    assert "connect-src" in odp.headers["content-security-policy"]
    wait_for_page_load(admin_page)
    admin_page.locator("input.action-select").first.check()
    admin_page.select_option("select[name=action]", "export_selected_xlsx")
    with admin_page.expect_download() as pobranie:
        _kliknij(admin_page.locator("button[name=index]"))
    assert pobranie.value.suggested_filename == "export.xlsx"
