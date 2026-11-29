"""Moduł redagowania: edytor biogramu i kadrowanie zapisanego zdjęcia."""

import io

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse
from model_bakery import baker
from PIL import Image
from playwright.sync_api import Page, expect

from bpp.models import Autor
from django_bpp.playwright_util import wait_for_page_load

EDYTOR = "tinymce.get('id_biogram')"


@pytest.fixture
def autor_ze_zdjeciem(transactional_db):
    # Lewa górna ćwiartka czerwona, reszta niebieska.
    obraz = Image.new("RGB", (400, 400), (0, 0, 255))
    obraz.paste((255, 0, 0), (0, 0, 200, 200))
    bufor = io.BytesIO()
    obraz.save(bufor, format="WEBP", lossless=True)
    autor = baker.make(Autor, biogram="**gruby** tekst", biogram_format="md")
    autor.zdjecie.save("ja.webp", ContentFile(bufor.getvalue()))
    return autor


def _otworz(page: Page, live_server, nazwa, autor):
    page.goto(live_server.url + reverse(nazwa, args=[autor.pk]))
    wait_for_page_load(page)
    page.wait_for_function(f"window.tinymce && {EDYTOR}?.initialized")


@pytest.mark.parametrize(
    "nazwa", ["admin:bpp_profilautora_change", "admin:bpp_autor_change"]
)
def test_edytor_i_suwak_w_formularzu(
    channels_live_server, admin_page: Page, autor_ze_zdjeciem, nazwa
):
    _otworz(admin_page, channels_live_server, nazwa, autor_ze_zdjeciem)
    assert (
        admin_page.evaluate(f"{EDYTOR}.getContent()")
        == "<p><strong>gruby</strong> tekst</p>"
    )
    # Grappelli zamienia pola HTML5 na tekstowe — suwak ma zostać suwakiem.
    expect(admin_page.locator("[data-kadrowanie-zoom]")).to_have_attribute(
        "type", "range"
    )


def test_zapis_bez_zmian_w_edytorze_zostawia_markdown(
    channels_live_server, admin_page: Page, autor_ze_zdjeciem
):
    nazwa = "admin:bpp_profilautora_change"
    _otworz(admin_page, channels_live_server, nazwa, autor_ze_zdjeciem)
    admin_page.locator("input[name=_save]").click()
    admin_page.wait_for_url("**" + reverse("admin:bpp_profilautora_changelist"))
    autor_ze_zdjeciem.refresh_from_db()
    assert autor_ze_zdjeciem.biogram == "**gruby** tekst"
    assert autor_ze_zdjeciem.biogram_format == "md"


def test_kadrowanie_zapisanego_zdjecia_i_podkreslenie(
    channels_live_server, admin_page: Page, autor_ze_zdjeciem
):
    nazwa = "admin:bpp_profilautora_change"
    # Serwer testowy nie podaje plików z MEDIA_ROOT.
    plik = autor_ze_zdjeciem.zdjecie
    admin_page.route(
        f"**{plik.url}",
        lambda route: route.fulfill(path=plik.path, content_type="image/webp"),
    )
    _otworz(admin_page, channels_live_server, nazwa, autor_ze_zdjeciem)

    admin_page.evaluate(
        f"() => {{ const e = {EDYTOR}; e.setContent('<p>Nowy</p>');"
        "e.selection.select(e.getBody(), true); e.execCommand('Underline'); }"
    )

    admin_page.locator("[data-zdjecie-kadruj]").click()
    expect(admin_page.locator("[data-kadrowanie-scena]")).to_be_visible()
    suwak = admin_page.locator("[data-kadrowanie-zoom]")
    expect(suwak).to_have_attribute("type", "range")
    suwak.fill("100")
    # Zdjęcie w prawo i w dół = kadr do lewego górnego rogu.
    for _ in range(12):
        admin_page.locator("[data-ruch=prawo]").click()
        admin_page.locator("[data-ruch=dol]").click()
    expect(admin_page.locator("input[name='zdjecie-kadr']")).to_have_value("0,0,200,0")

    admin_page.locator("input[name=_save]").click()
    admin_page.wait_for_url("**" + reverse("admin:bpp_profilautora_changelist"))
    autor_ze_zdjeciem.refresh_from_db()
    assert autor_ze_zdjeciem.biogram == "<p><u>Nowy</u></p>"
    with Image.open(autor_ze_zdjeciem.zdjecie) as obraz:
        r, _g, b = obraz.convert("RGB").getpixel((350, 350))
    assert r > 200 and b < 60
