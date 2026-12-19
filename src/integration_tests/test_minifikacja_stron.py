"""Prawdziwe strony po produkcyjnej minifikacji, w przeglądarce.

Dev i testy nie mają ``BppMinifyHtmlMiddleware``, więc awarie skryptów po
minifikacji wychodziły dopiero na produkcji. Tu każdy dokument przechodzi przez
``minifikuj_html`` w drodze z serwera testowego do przeglądarki.
"""

import json
import re
from urllib.parse import urlsplit

import pytest
from django.contrib.staticfiles import finders
from django.test import override_settings
from playwright.sync_api import Page

from bpp.models import Uczelnia
from django_bpp.minifikacja import minifikuj_html
from django_bpp.playwright_util import wait_for_page_load


def _minifikuj_dokumenty(page):
    bledy = []
    rozmiary = {}
    page.on("pageerror", lambda e: bledy.append(str(e)))

    def obsluz(route):
        if route.request.resource_type != "document":
            route.continue_()
            return
        odpowiedz = route.fetch()
        html = odpowiedz.text()
        wynik = minifikuj_html(html)
        rozmiary[urlsplit(route.request.url).path] = (len(html), len(wynik))
        route.fulfill(response=odpowiedz, body=wynik)

    page.route("**/*", obsluz)
    return bledy, rozmiary


@pytest.mark.parametrize(
    "sciezka",
    ["/", "/multiseek/", "/bpp/autorzy/", "/accounts/login/", "/bpp/zrodla/"],
)
def test_strona_po_minifikacji_bez_bledow_js(
    channels_live_server, page: Page, transactional_db, uczelnia: Uczelnia, sciezka
):
    bledy, rozmiary = _minifikuj_dokumenty(page)
    page.goto(channels_live_server.url + sciezka)
    wait_for_page_load(page)
    page.wait_for_function("() => typeof window.openGlobalSearch === 'function'")

    # Globalne wyszukiwanie — to ono przestawało działać.
    page.evaluate("openGlobalSearch(null, true)")
    page.wait_for_selector("#globalSearchInput", state="visible", timeout=5000)

    assert bledy == []
    przed, po = rozmiary[sciezka]
    assert po < przed


def test_multiseek_po_minifikacji_buduje_formularz(
    channels_live_server, page: Page, transactional_db, uczelnia: Uczelnia
):
    bledy, _ = _minifikuj_dokumenty(page)
    page.goto(channels_live_server.url + "/multiseek/")
    wait_for_page_load(page)
    # Skrypt formularza zbudował pierwszy wiersz warunku i potrafi dodać kolejny.
    page.wait_for_selector("#frame-0 select", state="visible")
    przed = page.locator("#frame-0 select").count()
    page.evaluate("$('#frame-0').multiseekFrame('addField')")
    page.wait_for_function(
        "n => document.querySelectorAll('#frame-0 select').length > n", arg=przed
    )
    # Ten blok <script> padał na przepisanej składni (iframeLoadHandler&&=…).
    assert "&&=" not in page.content()
    assert bledy == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    "awaria",
    ["brak_pliku", "uciety_plik"],
)
def test_niedzialajaca_paczka_trafia_do_glitchtipa(
    page: Page, client, uczelnia, awaria
):
    with override_settings(
        SENTRY_CLIENT_DSN="https://klucz@glitchtip.invalid/2", COMPRESS_ENABLED=False
    ):
        html = minifikuj_html(client.get("/").content.decode())
    koperty = []

    def obsluz(route):
        url = urlsplit(route.request.url)
        # Nazwa bez sufiksu z ManifestStaticFilesStorage (bundle.<hash>.js).
        sciezka = re.sub(r"\.[0-9a-f]{12}(?=\.\w+$)", "", url.path)
        if url.hostname == "glitchtip.invalid":
            koperty.append(route.request.post_data)
            route.fulfill(
                status=200, body="{}", headers={"Access-Control-Allow-Origin": "*"}
            )
        elif url.hostname != "bpp.example.com":
            route.abort()
        elif url.path == "/":
            route.fulfill(body=html, content_type="text/html; charset=utf-8")
        elif sciezka.endswith("/dist/bundle.js"):
            if awaria == "brak_pliku":
                route.fulfill(status=404, body="nie ma")
            else:
                route.fulfill(
                    body="(function(){window.jQuery=1;var a={",
                    content_type="application/javascript",
                )
        elif plik := finders.find(sciezka.removeprefix("/static/")):
            route.fulfill(path=plik)
        else:
            route.fulfill(status=404, body="")

    page.route("**/*", obsluz)
    with page.expect_request("**/api/2/envelope/**"):
        page.goto("https://bpp.example.com/", wait_until="domcontentloaded")
    page.wait_for_timeout(1000)

    zdarzenia = [json.loads(k.split("\n")[2]) for k in koperty if k]
    raporty = [z for z in zdarzenia if "Paczka skryptów" in str(z.get("message", ""))]
    assert len(raporty) == 1
    # Bez syntetycznego wyjątku — inaczej GlitchTip tytułuje raport nazwą
    # zminifikowanej funkcji („Ft”, BPP-FRONTEND-38) i skleja rodzaje raportu.
    assert "exception" not in raporty[0]
    assert raporty[0]["fingerprint"] == ["nieudane-zasoby", raporty[0]["message"]]
    nieudane = raporty[0]["extra"]["nieudane"]
    assert any("/dist/bundle." in z["url"] for z in nieudane)
    opisy = " ".join(z["opis"] for z in nieudane)
    assert ("nie pobrano" if awaria == "brak_pliku" else "SyntaxError") in opisy
