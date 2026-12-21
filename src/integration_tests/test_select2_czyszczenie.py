"""Select2: przycisk „×” (czyszczenie wartości) jest odsunięty od strzałki
rozwijania i każde z nich robi swoje (bpp/css/select2-czyszczenie.css).

Zgłoszenie: w module redagowania nie dało się wyczyścić dyscypliny autora,
bo „×” i strzałka zachodziły na siebie — klik w „×” często rozwijał pole.
"""

import re

import pytest
from django.urls import reverse
from playwright.sync_api import Page, expect

from bpp.models import Autor_Dyscyplina
from django_bpp.playwright_util import przejdz_do_zakladki, wait_for_page_load

MIN_ODSTEP_PX = 5
MIN_ROZMIAR_X_PX = 20


def _otworz_rekord(page: Page, live_server, wydawnictwo_ciagle):
    page.goto(
        live_server.url
        + reverse("admin:bpp_wydawnictwo_ciagle_change", args=(wydawnictwo_ciagle.pk,))
    )
    wait_for_page_load(page)
    przejdz_do_zakladki(page, "autorzy")
    kontener = page.locator(
        "select[name$='-dyscyplina_naukowa'] + span.select2-container"
    ).first
    kontener.scroll_into_view_if_needed()
    return kontener


@pytest.fixture
def rekord_z_dyscyplina(wydawnictwo_ciagle, autor_jan_kowalski, jednostka, dyscyplina1):
    Autor_Dyscyplina.objects.create(
        autor=autor_jan_kowalski,
        rok=wydawnictwo_ciagle.rok,
        dyscyplina_naukowa=dyscyplina1,
    )
    wydawnictwo_ciagle.dodaj_autora(
        autor_jan_kowalski, jednostka, dyscyplina_naukowa=dyscyplina1
    )
    return wydawnictwo_ciagle


def test_select2_x_odsuniety_od_strzalki_i_czysci_pole(
    channels_live_server, admin_page: Page, rekord_z_dyscyplina
):
    kontener = _otworz_rekord(admin_page, channels_live_server, rekord_z_dyscyplina)
    wybrana = kontener.locator(".select2-selection__rendered")
    expect(wybrana).to_contain_text("memetyka stosowana")

    x = kontener.locator(".select2-selection__clear")
    ramka_x = x.bounding_box()
    ramka_strzalki = kontener.locator(".select2-selection__arrow").bounding_box()
    assert ramka_x["width"] >= MIN_ROZMIAR_X_PX
    assert ramka_x["height"] >= MIN_ROZMIAR_X_PX
    assert ramka_strzalki["x"] - (ramka_x["x"] + ramka_x["width"]) >= MIN_ODSTEP_PX
    assert x.evaluate("e => getComputedStyle(e).cursor") == "pointer"

    x.click()
    expect(kontener.locator(".select2-selection__clear")).to_have_count(0)
    expect(wybrana).not_to_contain_text("memetyka stosowana")
    assert (
        admin_page.locator("select[name$='-dyscyplina_naukowa']").first.input_value()
        == ""
    )


def test_select2_strzalka_rozwija_liste(
    channels_live_server, admin_page: Page, rekord_z_dyscyplina
):
    kontener = _otworz_rekord(admin_page, channels_live_server, rekord_z_dyscyplina)
    kontener.locator(".select2-selection__arrow").click()
    expect(kontener).to_have_class(re.compile("select2-container--open"))
    # Strzałka nie czyści wartości.
    assert (
        admin_page.locator("select[name$='-dyscyplina_naukowa']").first.input_value()
        != ""
    )
