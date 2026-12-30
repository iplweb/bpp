"""Postęp pytania do AI w przeglądarce, pod wymuszaną ostrą polityką CSP.

Model udaje lokalny serwer zgodny z API OpenAI, który wysyła odpowiedź po
kawałku i czeka na zgodę testu — reszta drogi (serwer BPP w osobnym procesie,
Redis, websocket, strona) jest prawdziwa.
"""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from ai_search.models import AISearchQuery, UstawieniaAI
from integration_tests import axe_helper
from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)


class AtrapaAI:
    def __init__(self):
        self.czesci = []
        #: Całe odpowiedzi wysyłane przed ``czesci``, po jednej na żądanie.
        self.najpierw = []
        self.dalej = threading.Event()
        self.zadania = 0
        atrapa = self

        class Obsluga(BaseHTTPRequestHandler):
            def do_POST(self):
                atrapa.zadania += 1
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                czesci = [atrapa.najpierw.pop(0)] if atrapa.najpierw else atrapa.czesci
                for i, czesc in enumerate(list(czesci)):
                    if i:
                        atrapa.dalej.wait(20)
                    delta = {"index": 0, "delta": {"content": czesc}}
                    self._sse({"choices": [delta]})
                usage = {"prompt_tokens": 22000, "completion_tokens": 345}
                self._sse({"choices": [], "usage": usage})
                self.wfile.write(b"data: [DONE]\n\n")

            def _sse(self, dane):
                dane |= {"id": "x", "object": "chat.completion.chunk", "model": "m"}
                self.wfile.write(f"data: {json.dumps(dane)}\n\n".encode())
                self.wfile.flush()

            def log_message(self, *args):
                """Bez wypisywania żądań na konsolę testu."""

        self.serwer = ThreadingHTTPServer(("127.0.0.1", 0), Obsluga)
        self.adres = f"http://127.0.0.1:{self.serwer.server_port}/v1"
        threading.Thread(target=self.serwer.serve_forever, daemon=True).start()


@pytest.fixture
def atrapa(transactional_db, uczelnia):
    atrapa = AtrapaAI()
    UstawieniaAI.objects.create(
        uczelnia=uczelnia,
        tryb=UstawieniaAI.Tryb.WLASNY,
        zestaw=UstawieniaAI.Zestaw.INNY,
        rodzaj_api=UstawieniaAI.RodzajApi.OPENAI,
        model="atrapa",
        adres_api=atrapa.adres,
    )
    yield atrapa
    atrapa.dalej.set()
    atrapa.serwer.shutdown()
    atrapa.serwer.server_close()


def _wyslij(page, url):
    """Otwiera formularz, czeka na gniazdo i wysyła pytanie."""
    _otworz(page, url + reverse("ai_search:index"))
    page.wait_for_function(
        "() => channelsBroadcast.chatSocket?.readyState === 1", timeout=10000
    )
    page.locator("#id_pytanie").fill("prace z 2024 roku")
    page.get_by_role("button", name="Szukaj", exact=True).click()


def _zapytaj(page, url):
    """Pytanie zadane pod ostrą polityką CSP; zwraca listę błędów JS."""
    bledy = _wymus_ostra_polityke(page)
    # Strona podstawiona przez page.route nie ma dla Chromium adresu lokalnego,
    # więc bez zgody nie otworzyłaby gniazda do localhost.
    page.context.grant_permissions(["local-network-access"])
    _wyslij(page, url)
    return bledy


def test_postep_do_wynikow(channels_live_server, admin_page: Page, atrapa):
    atrapa.czesci = ['{"model": "rekord", "query": "rok = ', '2024"}']
    bledy = _zapytaj(admin_page, channels_live_server.url)

    trwa = admin_page.locator(".ai-postep__etap--trwa")
    expect(trwa).to_contain_text("Odbieranie odpowiedzi AI")
    expect(trwa).to_contain_text(re.compile(r"tokeny: ok\. \d+"))
    expect(trwa).to_contain_text("AI układa zapytanie o prace:")
    expect(trwa.locator("code")).to_have_text("rok =")
    expect(admin_page.locator(".ai-postep__etap")).to_have_count(3)

    _sprawdz_brak_naruszen(admin_page, bledy)

    atrapa.dalej.set()
    admin_page.wait_for_url("**" + reverse("bpp:zapytanie") + "?**")
    assert "2024" in admin_page.url
    assert atrapa.zadania == 1
    assert AISearchQuery.objects.get().output_tokens == 345


def test_postep_sprawdzania_nazw(channels_live_server, admin_page: Page, atrapa):
    baker.make("bpp.Zrodlo", nazwa="Lancet (London, England)", skrot="Lancet")
    prosba = {"slownik": "czasopismo", "nazwa": "Lancet"}
    atrapa.najpierw = [json.dumps({"sprawdz": [prosba]})]
    atrapa.czesci = ['{"query": null, "error": "Nie ', 'wiem."}']
    bledy = _zapytaj(admin_page, channels_live_server.url)

    etap = admin_page.locator(".ai-postep__etap", has_text="AI sprawdza nazwy w BPP")
    expect(etap).to_contain_text("czasopisma: Lancet")
    atrapa.dalej.set()
    expect(admin_page.locator("[data-ai-odpowiedz] .alert")).to_have_text("Nie wiem.")
    assert atrapa.zadania == 2
    _sprawdz_brak_naruszen(admin_page, bledy)
    wpis = AISearchQuery.objects.get()
    assert "Lancet (London, England)" in wpis.odpowiedzi[0]["sprawdzono"][0]


def test_postep_odmowa_zostaje_na_stronie(
    channels_live_server, admin_page: Page, atrapa
):
    atrapa.czesci = ['{"query": null, "error": "Nie znam ', 'odpowiedzi."}']
    bledy = _zapytaj(admin_page, channels_live_server.url)
    expect(admin_page.locator(".ai-postep__etap--odmowa")).to_contain_text(
        "AI nie umie odpowiedzieć: Nie znam"
    )

    atrapa.dalej.set()
    expect(admin_page.locator("[data-ai-odpowiedz] .alert")).to_have_text(
        "Nie znam odpowiedzi."
    )
    expect(admin_page.locator(".ai-postep__podglad:not(:empty)")).to_have_count(0)
    # Wynik jest w okienku; po powrocie pytanie czeka w polu.
    okno = admin_page.locator("[data-ai-postep]")
    okno.get_by_role("button", name="Wróć do pytania").click()
    expect(okno).to_be_hidden()
    expect(admin_page.locator("#id_pytanie")).to_have_value("prace z 2024 roku")
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_postep_wskazowka_zostaje_na_stronie(
    channels_live_server, admin_page: Page, atrapa
):
    """Pytanie o obsługę BPP: odpowiedź w okienku, z linkiem dopisanym przez BPP."""
    atrapa.czesci = [
        '{"wskazowka": {"tekst": "Ranking jest ',
        'w menu raporty.", "strony": ["ranking_autorow"], "warunek": null}}',
    ]
    bledy = _zapytaj(admin_page, channels_live_server.url)
    etap = admin_page.locator(".ai-postep__etap--trwa")
    expect(etap).to_contain_text("AI podpowiada: Ranking jest")
    expect(etap.locator("code")).to_have_count(0)

    atrapa.dalej.set()
    wskazowka = admin_page.locator("[data-ai-odpowiedz] [data-ai-wskazowka]")
    expect(wskazowka).to_contain_text("Ranking jest w menu raporty.")
    expect(wskazowka.get_by_role("link", name="Ranking autorów")).to_have_attribute(
        "href", reverse("bpp:ranking_autorow_formularz")
    )
    expect(admin_page.locator(".ai-postep__etap--odmowa")).to_have_count(0)
    expect(admin_page.locator(".ai-postep__podglad:not(:empty)")).to_have_count(0)
    _sprawdz_brak_naruszen(admin_page, bledy)
    assert AISearchQuery.objects.get().success


def test_panel_postepu_dostepny(channels_live_server, admin_page: Page, atrapa):
    """Bez ostrej polityki: axe wstrzykuje swój skrypt do strony."""
    atrapa.czesci = ['{"query": null, "error": "Nie znam ', 'odpowiedzi."}']
    _wyslij(admin_page, channels_live_server.url)
    expect(admin_page.locator(".ai-postep__etap--odmowa")).to_be_visible()
    wynik = axe_helper.skanuj(admin_page)
    assert not wynik["violations"], axe_helper.opisz_naruszenia(wynik)


def test_anulowane_pytanie_nie_miesza_sie_z_nastepnym(
    channels_live_server, admin_page: Page, atrapa
):
    atrapa.czesci = ['{"query": null, "error": "Stare ', 'pytanie."}']
    _wyslij(admin_page, channels_live_server.url)
    okno = admin_page.locator("[data-ai-postep]")
    expect(okno).to_contain_text("Stare")
    przewiniecie = admin_page.evaluate("() => window.scrollY")
    okno.get_by_role("button", name="Anuluj").click()
    expect(okno).to_be_hidden()
    assert admin_page.evaluate("() => window.scrollY") == przewiniecie

    atrapa.czesci = ['{"query": null, "error": "Nowe ', 'pytanie."}']
    admin_page.get_by_role("button", name="Szukaj", exact=True).click()
    expect(okno).to_contain_text("Nowe")
    atrapa.dalej.set()  # kończą się oba pytania naraz
    expect(okno.locator(".alert")).to_have_text("Nowe pytanie.")
    expect(okno).not_to_contain_text("Stare")
    assert atrapa.zadania == 2


def test_zapytanie_od_ai_mozna_skopiowac(
    channels_live_server, admin_page: Page, atrapa, wydawnictwo_ciagle, denorms
):
    wydawnictwo_ciagle.rok = 2024
    wydawnictwo_ciagle.save()
    denorms.flush()
    atrapa.czesci = ['{"model": "rekord", "query": "rok = 2024"}']
    bledy = _zapytaj(admin_page, channels_live_server.url)
    admin_page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    admin_page.wait_for_url("**" + reverse("bpp:zapytanie") + "?**")

    ramka = admin_page.locator("[data-zapytanie-z-ai]")
    ramka.get_by_role("button", name="Skopiuj zapytanie").click()
    expect(ramka.get_by_role("status")).to_have_text("Skopiowano.")
    assert admin_page.evaluate("() => navigator.clipboard.readText()") == "rok = 2024"
    _sprawdz_brak_naruszen(admin_page, bledy)
