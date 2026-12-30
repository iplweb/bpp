"""Strony publiczne pod WYMUSZANĄ ostrą polityką CSP w prawdziwym Chromium.

``integration_tests/xss/test_csp_bez_inline.py`` sprawdza HTML z serwera:
czy nie ma w nim skryptów inline i atrybutów ``on*``. Nie widzi jednak tego,
co dzieje się dopiero w przeglądarce — ``eval``/``new Function`` w plikach
statycznych, handlerów wstawianych przez ``innerHTML``, skryptów dokładanych
w locie. Tu Chromium dostaje ostrą politykę (``zaostrz_polityke``) jako
nagłówek WYMUSZAJĄCY, a test sprawdza, że:

* przeglądarka nie zgłosiła żadnego naruszenia (``securitypolicyviolation``),
* na stronie nie poleciał błąd JS (np. ``$ is not defined``),
* inicjalizacja strony doszła do końca, a funkcje z przeniesionych skryptów
  nadal działają (pasek ciasteczek, menu prac, baner skrótu wyszukiwania,
  pole autora w formularzu raportu).

Politykę podmieniamy w odpowiedzi przez ``page.route`` — serwer testowy
(Daphne) działa w osobnym procesie, więc zmiana ustawień w teście by go
nie dosięgła. Dotyczy to wyłącznie dokumentów (stron), nie plików.
"""

import re

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from django_bpp.csp import DOMYSLNA_POLITYKA, zaostrz_polityke
from django_bpp.playwright_util import wait_for_page_load

#: ``'report-sample'``: zdarzenie naruszenia niesie początek zablokowanego
#: kodu — komunikat błędu testu od razu pokazuje, który to skrypt.
OSTRA_POLITYKA = zaostrz_polityke(DOMYSLNA_POLITYKA).replace(
    "script-src 'self'", "script-src 'self' 'report-sample'", 1
)

NASLUCH_NARUSZEN = """
window.__naruszeniaCsp = [];
document.addEventListener("securitypolicyviolation", function (e) {
    window.__naruszeniaCsp.push(
        e.effectiveDirective + " " + (e.blockedURI || "") + " "
        + (e.sourceFile || "") + ":" + e.lineNumber + " " + (e.sample || "")
    );
}, true);
"""


#: Atrapy bibliotek z ``node_modules`` (YarnFinder). Obraz testowy CI nie ma
#: ``node_modules``, więc te pliki zwracają tam 404 — na produkcji są
#: z ``collectstatic``. Atrapa podstawiana jest tylko wtedy, gdy finders
#: pliku nie znajduje; dzięki niej test dalej sprawdza NASZ skrypt
#: (przekazanie danych, wywołanie biblioteki) pod ostrą polityką.
#: Atrapa rysuje ``<svg class="main-svg">`` z etykietami danych jak Plotly i zapamiętuje
#: wykres pod id płótna jak ``Chart.getChart``.
ATRAPA_PLOTLY = """
window.Plotly = {
    newPlot: function (el, dane) {
        var cel = typeof el === "string" ? document.getElementById(el) : el;
        if (!cel || !Array.isArray(dane)) {
            throw new Error("Plotly: brak elementu albo danych wykresu");
        }
        var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        svg.setAttribute("class", "main-svg");
        // Etykiety z danych (osie, nazwy) jako tekst — test może sprawdzić,
        // że dane z json_script dotarły do wykresu.
        dane.forEach(function (seria) {
            [seria.x, seria.y, seria.labels].forEach(function (wartosci) {
                (wartosci || []).forEach(function (w) {
                    var t = document.createElementNS(svg.namespaceURI, "text");
                    t.textContent = String(w);
                    svg.appendChild(t);
                });
            });
        });
        cel.appendChild(svg);
        // Plotly dokłada do elementu wykresu obsługę zdarzeń (plotly_click…).
        cel.on = function () { return cel; };
        return Promise.resolve(cel);
    },
    Plots: {resize: function () {}},
    setPlotConfig: function () {},
    register: function () {},
};
"""

ATRAPA_CHART_JS = """
(function () {
    var wykresy = {};
    function Chart(ctx, konfiguracja) {
        if (!konfiguracja || !konfiguracja.data) {
            throw new Error("Chart: brak danych wykresu");
        }
        wykresy[ctx.canvas.id] = this;
    }
    Chart.getChart = function (id) { return wykresy[id]; };
    window.Chart = Chart;
})();
"""

ATRAPY_BIBLIOTEK = {
    "plotly.js/dist/plotly.min.js": ATRAPA_PLOTLY,
    "plotly.js/dist/plotly-locale-pl.js": "",
    "chart.js/dist/chart.umd.min.js": ATRAPA_CHART_JS,
}


def _atrapa(tresc):
    def obsluz(route):
        route.fulfill(content_type="application/javascript", body=tresc)

    return obsluz


def _podstaw_brakujace_biblioteki(page: Page):
    for sciezka, tresc in ATRAPY_BIBLIOTEK.items():
        if not finders.find(sciezka):
            page.route(f"**/{sciezka}*", _atrapa(tresc))


def _wymus_ostra_polityke(page: Page):
    def podmien(route):
        if route.request.resource_type != "document":
            route.continue_()
            return
        odpowiedz = route.fetch()
        naglowki = {
            nazwa: wartosc
            for nazwa, wartosc in odpowiedz.headers.items()
            if not nazwa.lower().startswith("content-security-policy")
        }
        naglowki["Content-Security-Policy"] = OSTRA_POLITYKA
        route.fulfill(response=odpowiedz, headers=naglowki)

    page.route("**/*", podmien)
    _podstaw_brakujace_biblioteki(page)
    page.add_init_script(NASLUCH_NARUSZEN)
    bledy = []
    page.on("pageerror", lambda blad: bledy.append(str(blad)))
    return bledy


def _otworz(page: Page, url: str):
    page.goto(url)
    wait_for_page_load(page)
    # inicjalizacja-strony.js (po bundlu z jQuery i Foundation) zdejmuje
    # klasę bpp-js-init — znak, że łańcuch skryptów przeszedł do końca.
    # Bezpiecznik ze start-strony.js zdejmuje ją dopiero po 3 s, więc 2 s
    # odróżnia jedno od drugiego.
    page.wait_for_function(
        "() => !document.documentElement.classList.contains('bpp-js-init')",
        timeout=2000,
    )


def _sprawdz_brak_naruszen(page: Page, bledy: list):
    naruszenia = page.evaluate("window.__naruszeniaCsp")
    assert naruszenia == [], "\n".join(naruszenia)
    assert bledy == [], "\n".join(bledy)


@pytest.fixture
def dane_stron(transactional_db, uczelnia, jednostka, typy_odpowiedzialnosci):
    from bpp.models import Autor, Wydawnictwo_Ciagle, Zrodlo
    from nowe_raporty.tests.pomocnicze import seed_raporty_bez_weryfikacji

    # Bez weryfikacji (captcha): testy oglądają wynik raportu jako anonim.
    # Stronę weryfikacji sprawdza test_csp_raport_captcha.py.
    seed_raporty_bez_weryfikacji()
    autor = baker.make(Autor, nazwisko="Cspowski", imiona="Jan")
    zrodlo = baker.make(Zrodlo, nazwa="Czasopismo CSP")
    praca = baker.make(
        Wydawnictwo_Ciagle,
        tytul_oryginalny="Praca pod ostrą polityką",
        zrodlo=zrodlo,
        rok=2024,
    )
    praca.dodaj_autora(autor, jednostka)
    return {"autor": autor, "zrodlo": zrodlo, "uczelnia": uczelnia}


def test_autor_pod_ostra_polityka(channels_live_server, page: Page, dane_stron):
    bledy = _wymus_ostra_polityke(page)
    _otworz(page, channels_live_server.url + dane_stron["autor"].get_absolute_url())

    # Menu przycisku prac (menu-prac.js): otwiera się i zamyka kliknięciem obok.
    menu = page.locator("details.przycisk-prac__menu")
    menu.locator("summary").click()
    expect(menu).to_have_attribute("open", "")
    page.locator("h1").first.click()
    expect(menu).not_to_have_attribute("open", "")

    # Pasek ciasteczek (cookielaw-pasek.js, dawniej onclick=).
    page.locator("[data-cookielaw=accept]").click()
    expect(page.locator("#CookielawBanner")).to_be_hidden()

    _sprawdz_brak_naruszen(page, bledy)


def test_zrodlo_pod_ostra_polityka(channels_live_server, page: Page, dane_stron):
    bledy = _wymus_ostra_polityke(page)
    _otworz(page, channels_live_server.url + dane_stron["zrodlo"].get_absolute_url())
    page.locator("[data-cookielaw=reject]").click()
    expect(page.locator("#CookielawBanner")).to_be_hidden()
    _sprawdz_brak_naruszen(page, bledy)


def test_uczelnia_pod_ostra_polityka(channels_live_server, page: Page, dane_stron):
    bledy = _wymus_ostra_polityke(page)
    _otworz(
        page,
        channels_live_server.url + dane_stron["uczelnia"].get_absolute_url(),
    )

    # Baner skrótu „/” (search-banner.js + delegacja data-action).
    baner = page.locator("#search-shortcut-banner")
    expect(baner).to_be_visible()
    baner.locator("[data-action=close-search-banner]").click()
    expect(baner).to_have_count(0)

    _sprawdz_brak_naruszen(page, bledy)


def test_logowanie_pod_ostra_polityka(channels_live_server, page: Page, dane_stron):
    bledy = _wymus_ostra_polityke(page)
    _otworz(page, channels_live_server.url + reverse("login_form"))
    expect(page.locator("input[name=username]")).to_be_visible()
    _sprawdz_brak_naruszen(page, bledy)


def test_raport_autorow_pod_ostra_polityka(
    channels_live_server, page: Page, dane_stron
):
    bledy = _wymus_ostra_polityke(page)
    autor = dane_stron["autor"]
    url = reverse("nowe_raporty:raport_form", args=("raport-autorow",))
    _otworz(page, channels_live_server.url + url)

    # Pole autora to select2 (django-autocomplete-light) — inicjalizuje je JS.
    page.locator(".select2-selection").first.click()
    page.locator(".select2-search__field").fill("Cspowski")
    expect(
        page.locator(".select2-results__option", has_text="Cspowski")
    ).to_be_visible()

    _sprawdz_brak_naruszen(page, bledy)

    # Wynik raportu też pod ostrą polityką.
    url = reverse(
        "nowe_raporty:raport_generuj", args=("raport-autorow", autor.pk, 2024, 2024)
    )
    _otworz(page, channels_live_server.url + url)
    # To ma być raport, a nie strona weryfikacji (captcha) przed nim.
    expect(page.get_by_text("pobierz jako XLSX")).to_be_visible()
    _sprawdz_brak_naruszen(page, bledy)


def test_raport_slotow_autora_pod_ostra_polityka(
    channels_live_server, admin_page: Page, dane_stron
):
    """Strona dla zalogowanych: pole „slot” przełącza rodzaj raportu
    (raport_slotow/js/wybor-osoby.js, dawniej skrypt inline)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(admin_page, channels_live_server.url + reverse("raport_slotow:index"))

    slot = admin_page.locator("#id_slot")
    slot.fill("2")
    slot.blur()
    expect(admin_page.locator("input[name=dzialanie][value=slot]")).to_be_checked()
    slot.fill("")
    slot.blur()
    expect(admin_page.locator("input[name=dzialanie][value=wszystko]")).to_be_checked()

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_deduplikator_autorow_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    """Scalanie duplikatu działa ze skryptu w pliku
    (deduplikator_autorow/js/duplicate-authors.js, dawniej inline)."""
    from django.utils import timezone

    from bpp.models import Autor
    from deduplikator_autorow.models import DuplicateCandidate, DuplicateScanRun

    skan = DuplicateScanRun.objects.create(
        status=DuplicateScanRun.Status.COMPLETED, finished_at=timezone.now()
    )
    glowny = baker.make(Autor, nazwisko="Cspowski", imiona="Jan")
    duplikat = baker.make(Autor, nazwisko="Cspowski", imiona="Jan")
    DuplicateCandidate.objects.create(
        scan_run=skan,
        main_autor=glowny,
        duplicate_autor=duplikat,
        confidence_score=85,
        confidence_percent=0.85,
        main_autor_name=str(glowny),
        duplicate_autor_name=str(duplikat),
        scan_mode="pbn",
    )

    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url + reverse("deduplikator_autorow:duplicate_authors"),
    )
    admin_page.on("dialog", lambda dialog: dialog.accept())
    with admin_page.expect_response(lambda r: "/scal-autorow/" in r.url) as info:
        admin_page.locator(f"#merge-no-pbn-btn-{duplikat.pk}").click()
    assert info.value.json()["success"] is True

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_deduplikator_postep_skanu_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    """Skan w toku: strona odpytuje o postęp
    (deduplikator_autorow/js/skan-postep.js, dawniej inline)."""
    from deduplikator_autorow.models import DuplicateScanRun

    DuplicateScanRun.objects.create(
        status=DuplicateScanRun.Status.RUNNING,
        total_authors_to_scan=10,
        authors_scanned=3,
    )
    bledy = _wymus_ostra_polityke(admin_page)
    with admin_page.expect_response(
        lambda r: "/scan-status/" in r.url, timeout=10000
    ) as info:
        _otworz(
            admin_page,
            channels_live_server.url
            + reverse("deduplikator_autorow:duplicate_authors"),
        )
    assert info.value.status == 200

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_polityka_naprawde_blokuje(channels_live_server, page: Page, dane_stron):
    """Kontrola samego testu: podmieniony nagłówek działa, a naruszenia trafiają
    na listę — inaczej powyższe testy przechodziłyby niezależnie od stron."""
    bledy = _wymus_ostra_polityke(page)
    _otworz(page, channels_live_server.url + reverse("login_form"))
    wykonany = page.evaluate(
        """() => {
            window.__wykonany = false;
            const s = document.createElement("script");
            s.textContent = "window.__wykonany = true;";
            document.body.appendChild(s);
            return window.__wykonany;
        }"""
    )
    assert wykonany is False
    page.wait_for_function("() => window.__naruszeniaCsp.length > 0")
    assert bledy == []


def test_baner_przerwy_odlicza_pod_ostra_polityka(
    channels_live_server, page: Page, dane_stron
):
    """Licznik w banerze zapowiedzi przerwy (odliczanie-przerwy.js)."""
    from datetime import timedelta

    from django.contrib.sites.models import Site
    from django.utils import timezone

    baker.make(
        "django_countdown.SiteCountdown",
        site=Site.objects.get_current(),
        countdown_time=timezone.now() + timedelta(hours=1, minutes=5),
        maintenance_until=timezone.now() + timedelta(hours=2),
        message="Przerwa testowa",
    )
    bledy = _wymus_ostra_polityke(page)
    _otworz(page, channels_live_server.url + dane_stron["autor"].get_absolute_url())

    # Bez skryptu licznik zostałby przy napisie zastępczym z szablonu.
    expect(page.locator("#countdown-timer")).to_have_text(
        re.compile(r"^1 \S+ 4 \S+ \d+ \S+$")
    )
    _sprawdz_brak_naruszen(page, bledy)
