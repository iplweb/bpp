"""Strony BPP dla zalogowanych pod WYMUSZANĄ ostrą polityką CSP (Chromium).

Skrypty „Szukaj zapytaniem” (historia, klikalne przykłady), edycji profilu
(podgląd biogramu) i wyróżnionych publikacji były inline — teraz są
w plikach ``bpp/static/bpp/js/``. Tu sprawdzamy, że pod polityką bez
``'unsafe-inline'`` przeglądarka niczego nie blokuje, nie ma błędów JS,
a przeniesione funkcje działają.
"""

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)


@pytest.fixture
def admin_z_autorem(admin_user):
    from bpp.models import Autor

    autor = baker.make(Autor, nazwisko="Cspowski", imiona="Jan")
    admin_user.autor = autor
    admin_user.autor_potwierdzony = True
    admin_user.save(update_fields=["autor", "autor_potwierdzony"])
    return admin_user


def test_zapytanie_pod_ostra_polityka(channels_live_server, admin_page: Page, uczelnia):
    bledy = _wymus_ostra_polityke(admin_page)
    url = reverse("bpp:zapytanie") + "?model=rekord&query=rok+%3E+1900"
    _otworz(admin_page, channels_live_server.url + url)

    # Historia (zapytanie-historia.js): wykonane zapytanie trafia na listę.
    expect(admin_page.locator("#zapytanie-history-tbody tr")).to_have_count(1)

    # Klikalne przykłady (zapytanie-przyklady.js): wstawiają zapytanie do pola.
    # Przykłady leżą w zwiniętym panelu pomocy — zdarzenie wprost na elemencie.
    przyklad = admin_page.locator("code[data-model]").first
    tekst = przyklad.text_content().strip()
    przyklad.dispatch_event("click")
    expect(admin_page.locator("#id_query")).to_have_value(tekst)

    _sprawdz_brak_naruszen(admin_page, bledy)


def test_profil_edycja_pod_ostra_polityka(
    channels_live_server, admin_page: Page, admin_z_autorem, uczelnia
):
    bledy = _wymus_ostra_polityke(admin_page)
    with admin_page.expect_response(
        lambda r: reverse("bpp:profil-biogram-podglad") in r.url
    ) as info:
        _otworz(admin_page, channels_live_server.url + reverse("bpp:profil-edycja"))
    # Podgląd biogramu (profil-biogram.js) odpytuje serwer od razu po wejściu.
    assert info.value.status == 200
    _sprawdz_brak_naruszen(admin_page, bledy)


def test_wybrane_publikacje_pod_ostra_polityka(
    channels_live_server, admin_page: Page, admin_z_autorem, uczelnia
):
    bledy = _wymus_ostra_polityke(admin_page)
    _otworz(
        admin_page,
        channels_live_server.url + reverse("bpp:profil-wybrane-publikacje"),
    )
    expect(admin_page.locator("#wpa-lista")).to_be_attached()
    _sprawdz_brak_naruszen(admin_page, bledy)
