"""FD#746: kadr i podgląd logo uczelni na pasku menu w module redagowania."""

import io

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse
from PIL import Image
from playwright.sync_api import Page, expect

from django_bpp.playwright_util import wait_for_page_load


@pytest.fixture
def uczelnia_z_logo(transactional_db, uczelnia):
    # Białe tło 200×100, czerwony kwadrat w lewej połowie.
    obraz = Image.new("RGB", (200, 100), (255, 255, 255))
    obraz.paste((200, 0, 0), (30, 30, 70, 70))
    bufor = io.BytesIO()
    obraz.save(bufor, format="PNG")
    uczelnia.logo_www.save("logo.png", ContentFile(bufor.getvalue()))
    return uczelnia


def test_kadr_logo_obcina_marginesy_i_pokazuje_podglad(
    channels_live_server, admin_page: Page, uczelnia_z_logo
):
    admin_page.goto(
        channels_live_server.url
        + reverse("admin:bpp_uczelnia_change", args=[uczelnia_z_logo.pk])
        # Ten adres daje odnośnik z konfiguratora wyglądu — otwiera zakładkę.
        + "#ustawienie-logo_kadr"
    )
    wait_for_page_load(admin_page)
    edytor = admin_page.locator("[data-kadr-logo-edytor]")
    expect(edytor).to_be_visible()
    # Grappelli zamienia pola HTML5 na tekstowe — suwaki mają zostać suwakami.
    expect(admin_page.locator("[data-krawedz=lewo]")).to_have_attribute("type", "range")
    pole = admin_page.locator("#id_logo_kadr")
    expect(pole).to_have_attribute("type", "hidden")

    admin_page.locator("[data-kadr-logo-auto]").click()
    expect(pole).to_have_value("0.15,0.3,0.2,0.4")
    # Podgląd: kwadratowy wycinek na wysokość 56 px.
    podglad = admin_page.locator("[data-kadr-logo-podglad=jasny]")
    assert podglad.evaluate("p => [p.width, p.height]") == [56, 56]

    admin_page.select_option("#id_logo_na_ciemnym_pasku", "sylwetka")
    expect(admin_page.locator("[data-kadr-logo-podglad=ciemny]")).to_have_class(
        "bpp-kadr-logo__logo bpp-kadr-logo__logo--sylwetka"
    )

    admin_page.locator("[data-kadr-logo-calosc]").click()
    expect(pole).to_have_value("")
