"""Panel ``/admin/`` pod WYMUSZANĄ ostrą polityką CSP w prawdziwym Chromium.

Skrypty panelu siedziały inline w szablonach (``admin/base.html``,
``base_site.html``, ``change_form.html``, ``change_list.html``, szablony
modeli). Teraz ``admin/base.html`` rozszerza szablon z grappelli (fork bez
skryptów inline), a kod BPP jest w plikach ``bpp/js/admin-*.js``; dane
z szablonu (adresy, token CSRF, ustawienia sesji) dostaje przez ``data-*``.

Testy sprawdzają, że kluczowe strony nie zgłaszają naruszeń CSP ani błędów
JS i że przeniesiony kod nadal działa. Pełny przegląd wszystkich stron
admina robi ``make csp-admin`` (``test_csp_skan_admin.py``).
"""

import pytest
from django.urls import reverse
from playwright.sync_api import Page, expect

from django_bpp.playwright_util import przejdz_do_zakladki
from integration_tests.test_csp_ostra_w_przegladarce import (
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)


def _otworz_admin(page: Page, url: str):
    page.goto(url)
    page.wait_for_load_state("load")
    # admin-pokaz-strone.js zdejmuje anti-FOUC (html ukryty do DOMContentLoaded).
    page.wait_for_function(
        "() => getComputedStyle(document.documentElement).visibility === 'visible'"
    )


@pytest.mark.parametrize(
    "adres",
    [
        "admin:index",
        "admin:bpp_wydawnictwo_ciagle_changelist",
        "admin:bpp_wydawnictwo_ciagle_add",
        "admin:bpp_wydawnictwo_zwarte_add",
        "admin:bpp_patent_add",
        "admin:bpp_autor_changelist",
        "admin:constance_config_changelist",
    ],
)
def test_strona_admina_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia, adres
):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(admin_page, channels_live_server.url + reverse(adres))

    # grp_globals.js (fork grappelli) ustawił zmienne globalne z data-*.
    assert admin_page.evaluate(
        "typeof grappelli === 'object' && typeof ADMIN_URL === 'string'"
    )
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_formularz_wydawnictwa_ciaglego_pod_ostra_polityka(
    channels_live_server,
    admin_page: Page,
    uczelnia,
    wydawnictwo_ciagle,
    autor_jan_kowalski,
    jednostka,
):
    """Przyciski dokładane przez skrypty formularza działają, a AJAX POST
    niesie token CSRF (admin-baza.js, $.ajaxSetup)."""
    wydawnictwo_ciagle.dodaj_autora(autor_jan_kowalski, jednostka)
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(
        admin_page,
        channels_live_server.url
        + reverse("admin:bpp_wydawnictwo_ciagle_change", args=[wydawnictwo_ciagle.pk]),
    )

    for selektor in (
        "#id_strony_get",
        "#id_pobierz_z_pbn",
        "#id_liczba_arkuszy_wydawniczych",
        "#id_wypelnij_pola_punktacji_button",
        "#tamze",
        "#toz",
    ):
        expect(admin_page.locator(selektor)).to_have_count(1)

    with admin_page.expect_response(
        lambda r: "uzupelnij_rok_wydawnictwo_ciagle" in r.url
    ) as info:
        admin_page.locator("#id_rok_button").click()
    assert info.value.status == 200  # 403 = brak nagłówka X-CSRFToken
    expect(admin_page.locator("#id_rok_button")).not_to_have_value("Czekaj...")

    # „Pobierz z PBN” czyta adres i pola z data-* swojego <script>.
    przejdz_do_zakladki(admin_page, "identyfikatory-i-linki")
    with admin_page.expect_request(lambda r: "pobierz-z-pbn" in r.url) as info:
        admin_page.locator("#id_pobierz_z_pbn").click()
    assert info.value.method == "POST"
    expect(admin_page.locator("#id_pobierz_z_pbn_komunikat")).not_to_be_empty()

    # Ostrzeżenie django-session-security (admin-session-security.js).
    assert admin_page.evaluate(
        "window.sessionSecurity.warnAfter > 0 && !!window.sessionSecurity.pingUrl"
    )
    admin_page.evaluate("window.sessionSecurity.showWarning()")
    expect(admin_page.locator(".session_security_modal")).to_be_visible()

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_komunikat_zamyka_sie_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia, autor_jan_kowalski
):
    """„×” przy komunikacie (a.close, admin-baza.js) ukrywa go."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(
        admin_page,
        channels_live_server.url
        + reverse("admin:bpp_autor_change", args=[autor_jan_kowalski.pk]),
    )
    admin_page.locator("input[name=_continue]").first.click()
    admin_page.wait_for_load_state("load")

    komunikat = admin_page.locator(".grp-messagelist li").first
    expect(komunikat).to_be_visible()
    komunikat.locator("a.close").click()
    expect(komunikat).to_be_hidden()

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_wylogowanie_i_logowanie_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    """„Wyloguj” w menu wysyła ukryty #logout-form; strona logowania
    ustawia fokus na polu loginu (admin-logowanie-fokus.js)."""
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz_admin(admin_page, channels_live_server.url + reverse("admin:index"))

    with admin_page.expect_navigation():
        admin_page.evaluate(
            "document.querySelector(\"#menu-container a[href='#wyloguj']\").click()"
        )
    assert "/logout/" in admin_page.url

    _otworz_admin(admin_page, channels_live_server.url + reverse("admin:login"))
    expect(admin_page.locator("#id_username")).to_be_focused()

    _sprawdz_brak_naruszen(admin_page, bledy)
