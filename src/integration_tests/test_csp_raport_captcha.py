"""Weryfikacja ALTCHA przed raportem pod WYMUSZANĄ ostrą polityką CSP.

Raport z opcją „Weryfikacja (captcha) dla niezalogowanych”: niezalogowany
dostaje stronę z widgetem ALTCHA. Tu liczy się PRAWDZIWY proof-of-work
(bez mocków) — widget, jego worker i ``eksport-autora-altcha.js`` muszą
zadziałać bez ``'unsafe-inline'``/``'unsafe-eval'``, a serwer musi przyjąć
rozwiązanie i pokazać raport.
"""

from django.urls import reverse
from playwright.sync_api import Page, expect

from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
    dane_stron,  # noqa: F401 — fikstura
)


def test_captcha_raportu_pod_ostra_polityka(
    channels_live_server,
    page: Page,
    dane_stron,  # noqa: F811
):
    from nowe_raporty.models import DefinicjaRaportu

    DefinicjaRaportu.objects.filter(slug="raport-autorow").update(
        poziom_dostepu=DefinicjaRaportu.DOSTEP_WSZYSCY_CAPTCHA
    )
    bledy = _wymus_ostra_polityke(page)
    url = channels_live_server.url + reverse(
        "nowe_raporty:raport_generuj",
        args=("raport-autorow", dane_stron["autor"].pk, 2024, 2024),
    )
    _otworz(page, url)

    # Zamiast raportu — weryfikacja; przycisk pojawia się po jej zakończeniu.
    expect(page.locator("altcha-widget")).to_be_visible()
    expect(page.get_by_text("pobierz jako XLSX")).to_have_count(0)
    przycisk = page.locator("[data-czeka-na-altcha]")
    expect(przycisk).to_be_visible(timeout=30000)
    _sprawdz_brak_naruszen(page, bledy)

    przycisk.click()

    # Serwer przyjął rozwiązanie: odpowiedzią jest raport.
    expect(page.get_by_text("pobierz jako XLSX")).to_be_visible()
    expect(page.locator("altcha-widget")).to_have_count(0)
    assert page.url == url
    _sprawdz_brak_naruszen(page, bledy)

    # Eksport z raportu to nowe żądanie — znów weryfikacja, a po niej plik.
    page.get_by_text("pobierz jako XLSX").click()
    przycisk = page.locator("[data-czeka-na-altcha]")
    expect(przycisk).to_be_visible(timeout=30000)
    with page.expect_download() as pobranie:
        przycisk.click()
    assert pobranie.value.suggested_filename.endswith(".xlsx")
    _sprawdz_brak_naruszen(page, bledy)
