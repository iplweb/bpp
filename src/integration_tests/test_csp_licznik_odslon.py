"""Licznik odsłon Umami pod WYMUSZANĄ ostrą polityką CSP w Chromium.

Serwer testowy działa w osobnym procesie i nie ma identyfikatora strony
Umami, więc wyrenderowany ``umami.html`` wstawiamy do odpowiedzi. Skrypt
Umami zastępuje atrapa, która — jak prawdziwy — pyta funkcję
z ``data-before-send`` o dane do wysłania.
"""

import pytest
from django.template.loader import render_to_string
from django.urls import reverse
from playwright.sync_api import Page

from integration_tests.test_csp_ostra_w_przegladarce import (
    OSTRA_POLITYKA,
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)

ATRAPA_UMAMI = """
(function () {
    var s = document.currentScript;
    var filtr = window[s.getAttribute("data-before-send")];
    window.__umami = {
        atrybuty: Object.assign({}, s.dataset),
        wewnetrzny: filtr("event", {url: "/a", referrer: "/reset/tajne/"}),
        zewnetrzny: filtr("event", {url: "/a", referrer: "https://example.org/"})
    };
})();
"""


@pytest.fixture
def strona_z_licznikiem(channels_live_server, page: Page, uczelnia):
    url = channels_live_server.url + reverse("bpp:browse_lata")
    bledy = _wymus_ostra_polityke(page)
    znacznik = render_to_string(
        "umami.html", {"UMAMI": {"script_url": "/_licznik/s.js", "website_id": "abc"}}
    )

    def wstaw(route):
        odpowiedz = route.fetch()
        naglowki = {
            k: v
            for k, v in odpowiedz.headers.items()
            if not k.lower().startswith("content-security-policy")
        }
        naglowki["Content-Security-Policy"] = OSTRA_POLITYKA
        html = odpowiedz.text()
        assert "</body>" in html
        route.fulfill(
            response=odpowiedz,
            headers=naglowki,
            body=html.replace("</body>", znacznik + "</body>"),
        )

    page.route(url, wstaw)
    return page, url, bledy


def test_licznik_dziala_pod_ostra_polityka(strona_z_licznikiem):
    page, url, bledy = strona_z_licznikiem
    page.route(
        "**/_licznik/s.js",
        lambda r: r.fulfill(content_type="application/javascript", body=ATRAPA_UMAMI),
    )
    _otworz(page, url)
    page.wait_for_function("() => window.__umami")
    wynik = page.evaluate("window.__umami")

    assert wynik["atrybuty"] == {
        "websiteId": "abc",
        "excludeSearch": "true",
        "excludeHash": "true",
        "beforeSend": "bppLicznikPrzedWyslaniem",
    }
    # Poprzednia strona BPP (mogła mieć token w ścieżce) nie wychodzi.
    assert wynik["wewnetrzny"] == {"url": "/a", "referrer": ""}
    assert wynik["zewnetrzny"]["referrer"] == "https://example.org/"
    _sprawdz_brak_naruszen(page, bledy)


def test_brak_umami_nie_psuje_strony(strona_z_licznikiem):
    page, url, bledy = strona_z_licznikiem
    page.route("**/_licznik/s.js", lambda r: r.fulfill(status=502, body=""))
    with page.expect_response("**/_licznik/s.js"):
        _otworz(page, url)
    _sprawdz_brak_naruszen(page, bledy)
