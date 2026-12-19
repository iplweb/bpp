"""Optymalizacja ewaluacji i rozbieżności pod WYMUSZANĄ ostrą polityką CSP.

Skrypty tych stron przeniesiono z szablonów do plików
``ewaluacja_optymalizacja/js/*.js`` i ``rozbieznosci/js/filtry.js``; dane
z szablonu idą przez ``data-*`` i ``json_script``. Testy sprawdzają, że
w prawdziwym Chromium pod ostrą polityką nie ma naruszeń CSP ani błędów JS,
a przeniesiony kod nadal działa.
"""

import re

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)


@pytest.fixture
def okresy(transactional_db):
    # Live server to osobny proces, a TRUNCATE po poprzednim teście
    # ``transactional_db`` czyści tabelę okresów — odtwarzamy oba.
    from ewaluacja_common.models import OkresEwaluacji

    for rok_od, rok_do in ((2022, 2025), (2026, 2030)):
        OkresEwaluacji.objects.get_or_create(rok_od=rok_od, defaults={"rok_do": rok_do})


@pytest.fixture
def przebieg(okresy, uczelnia):
    from bpp.models import Dyscyplina_Naukowa
    from ewaluacja_common.okres import okres_domyslny
    from ewaluacja_optymalizacja.models import OptimizationRun

    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Nauki o CSP", kod="9.9")
    return baker.make(
        OptimizationRun,
        uczelnia=uczelnia,
        dyscyplina_naukowa=dyscyplina,
        okres=okres_domyslny(),
        status="completed",
        total_points=100,
        total_publications=10,
        low_mono_count=2,
    )


def test_index_pod_ostra_polityka(
    channels_live_server, admin_page: Page, okresy, uczelnia
):
    """Postęp przeliczania (htmx) odblokowuje przyciski i ustawia teksty
    potwierdzeń z data-* kontenera (index.js, dawniej inline)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url + reverse("ewaluacja_optymalizacja:index"),
    )
    expect(
        admin_page.locator("#denorm-progress-container div[data-dirty-count]")
    ).to_be_attached()
    # enableButtons() podmienia potwierdzenia na teksty z data-potwierdzenie-*
    # (bez polskich znaków — tym różnią się od tych z szablonu).
    expect(admin_page.locator("#bulk-optimization-btn")).to_have_attribute(
        "data-confirm", re.compile(r"^Czy na pewno chcesz uruchomic optymalizacje")
    )
    expect(admin_page.locator("#optimize-unpin-btn")).to_have_attribute(
        "data-confirm", re.compile(r"Ta operacja:\n\n1\. Sprawdzi")
    )
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_przegladarka_ewaluacji_pod_ostra_polityka(
    channels_live_server, admin_page: Page, okresy, uczelnia
):
    """Filtr liczbowy wysyła formularz htmx po Enterze, a żądanie niesie
    nagłówek CSRF (evaluation-browser.js, dawniej inline)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url
        + reverse("ewaluacja_optymalizacja:evaluation-browser"),
    )
    pole = admin_page.locator("#filter-form input[name=punkty_od]")
    with admin_page.expect_request(
        lambda r: reverse("ewaluacja_optymalizacja:browser-table") in r.url
    ) as zadanie:
        pole.fill("5")
        pole.press("Enter")
    assert "punkty_od=5" in zadanie.value.url
    assert zadanie.value.headers.get("x-csrftoken")
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_porownanie_dyscyplin_pod_ostra_polityka(
    channels_live_server, admin_page: Page, przebieg
):
    """Wykresy Plotly z danymi z json_script (discipline-comparison.js)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url
        + reverse("ewaluacja_optymalizacja:discipline-comparison"),
    )
    for wykres in ("comparisonChart", "pointsChart", "lowMonoChart"):
        expect(admin_page.locator(f"#{wykres} .main-svg").first).to_be_attached()
    expect(admin_page.locator("#comparisonChart")).to_contain_text("Nauki o CSP")
    _sprawdz_brak_naruszen(admin_page, bledy)


CHART_JS = "chart.js/dist/chart.umd.min.js"

# Minimalna atrapa Chart.js: zapamiętuje wykres pod id płótna, jak getChart().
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


def test_wyniki_optymalizacji_pod_ostra_polityka(
    channels_live_server, admin_page: Page, przebieg
):
    """Wykresy Chart.js z danymi z json_script (run-detail.js)."""
    bledy = _wymus_ostra_polityke(admin_page)
    if not finders.find(CHART_JS):
        # Obraz testowy CI nie ma node_modules, więc YarnFinder nie poda
        # Chart.js (na produkcji jest z collectstatic). Atrapa biblioteki
        # pozwala i tak sprawdzić run-detail.js pod ostrą polityką.
        admin_page.route(
            f"**/{CHART_JS}",
            lambda route: route.fulfill(
                content_type="application/javascript", body=ATRAPA_CHART_JS
            ),
        )
    _otworz(
        admin_page,
        channels_live_server.url
        + reverse("ewaluacja_optymalizacja:run-detail", args=[przebieg.pk]),
    )
    for wykres in ("pointsChart", "slotsChart", "lowMonoChart"):
        admin_page.wait_for_function(
            "(id) => window.Chart && Chart.getChart(id) !== undefined",
            arg=wykres,
        )
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_zamiany_dyscyplin_pod_ostra_polityka(
    channels_live_server, admin_page: Page, okresy, uczelnia
):
    """Zmiana filtra wysyła formularz (data-submit-on-change, dawniej inline)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url
        + reverse("ewaluacja_optymalizacja:discipline-swap-list"),
    )
    _sprawdz_brak_naruszen(admin_page, bledy)
    with admin_page.expect_navigation():
        admin_page.locator("#filterForm input[name=only_sensible]").click()
    assert "only_sensible=1" in admin_page.url
    _otworz(admin_page, admin_page.url)
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_rozbieznosci_pod_ostra_polityka(
    channels_live_server, admin_page: Page, okresy, uczelnia
):
    """Zmiana pola filtra wysyła formularz (rozbieznosci/js/filtry.js)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url + reverse("rozbieznosci:index", args=["if"]),
    )
    radio = admin_page.locator(
        "#rozb-filtry input[name=tryb_zrodla]:not(:checked)"
    ).first
    wartosc = radio.get_attribute("value")
    _sprawdz_brak_naruszen(admin_page, bledy)
    with admin_page.expect_navigation():
        radio.check()
    assert f"tryb_zrodla={wartosc}" in admin_page.url
    _otworz(admin_page, admin_page.url)
    _sprawdz_brak_naruszen(admin_page, bledy)
