"""Edycja profilu autora: wybór kadru wgrywanego zdjęcia w przeglądarce."""

import io
import re

import pytest
from django.urls import reverse
from model_bakery import baker
from PIL import Image
from playwright.sync_api import Page, expect

from bpp.models import Autor
from django_bpp.playwright_util import wait_for_page_load

SCENA = "[data-kadrowanie-scena]"
PODGLAD = "[data-kadrowanie-podglad]"
KADR = "input[name='zdjecie-kadr']"


def _zdjecie():
    """1200x400: trzy kwadraty — czerwony, zielony, niebieski."""
    obraz = Image.new("RGB", (1200, 400), (0, 255, 0))
    obraz.paste((255, 0, 0), (0, 0, 400, 400))
    obraz.paste((0, 0, 255), (800, 0, 1200, 400))
    bufor = io.BytesIO()
    obraz.save(bufor, format="PNG")
    return {"name": "ja.png", "mimeType": "image/png", "buffer": bufor.getvalue()}


@pytest.fixture
def autor_admina(admin_user, transactional_db):
    admin_user.autor = baker.make(Autor)
    admin_user.save()
    return admin_user.autor


@pytest.fixture
def strona_edycji(channels_live_server, admin_page: Page, autor_admina):
    admin_page.goto(channels_live_server.url + reverse("bpp:profil-edycja"))
    wait_for_page_load(admin_page)
    expect(admin_page.locator(SCENA)).to_be_hidden()
    expect(admin_page.locator(PODGLAD)).to_be_hidden()
    admin_page.locator("input[type=file][name=zdjecie]").set_input_files(_zdjecie())
    expect(admin_page.locator(SCENA)).to_be_visible()
    expect(admin_page.locator(KADR)).to_have_value("400,0,400,0")
    return admin_page


def _zapisz_i_sprawdz_kolor(page: Page, autor, kanal):
    expect(page.locator(PODGLAD)).to_be_visible()
    page.locator("#zdjecie button.primary").click()
    expect(page.locator("#zdjecie [role=status]", has_text="Zapisano.")).to_be_visible()
    autor.refresh_from_db()
    with Image.open(autor.zdjecie) as obraz:
        assert obraz.size == (400, 400)
        piksel = obraz.getpixel((200, 200))
    assert piksel.index(max(piksel)) == kanal


def test_przeciagniecie_zdjecia_wybiera_kadr(strona_edycji, autor_admina):
    ramka = strona_edycji.locator(SCENA)
    ramka.scroll_into_view_if_needed()
    box = ramka.bounding_box()
    y = box["y"] + box["height"] / 2
    strona_edycji.mouse.move(box["x"] + 20, y)
    strona_edycji.mouse.down()
    # Zdjęcie w prawo o ponad szerokość ramki → kadr przy lewej krawędzi.
    strona_edycji.mouse.move(box["x"] + box["width"] + 100, y, steps=5)
    strona_edycji.mouse.up()
    expect(strona_edycji.locator(KADR)).to_have_value("0,0,400,0")
    _zapisz_i_sprawdz_kolor(strona_edycji, autor_admina, kanal=0)


def test_klawiatura_zoom_i_obrot(strona_edycji, autor_admina):
    kadr = strona_edycji.locator(KADR)
    ramka = strona_edycji.locator(SCENA)
    ramka.focus()
    ramka.press("ArrowLeft")
    expect(kadr).to_have_value("420,0,400,0")
    for _ in range(25):
        ramka.press("+")
    expect(kadr).to_have_value("520,100,200,0")
    strona_edycji.locator("[data-kadrowanie-obrot]").click()
    expect(kadr).to_have_value("100,520,200,90")
    _zapisz_i_sprawdz_kolor(strona_edycji, autor_admina, kanal=1)


def test_kadrowanie_automatyczne_i_powrot(strona_edycji, autor_admina):
    strona_edycji.locator("[data-kadrowanie-automat]").click()
    expect(strona_edycji.locator(SCENA)).to_be_hidden()
    expect(strona_edycji.locator(KADR)).to_have_value("")
    strona_edycji.locator("[data-kadrowanie-recznie]").click()
    expect(strona_edycji.locator(SCENA)).to_be_visible()
    strona_edycji.locator("[data-kadrowanie-automat]").click()
    _zapisz_i_sprawdz_kolor(strona_edycji, autor_admina, kanal=1)


def _wpisz_biogram(page: Page, tekst):
    page.wait_for_function("window.tinymce?.get('id_biogram')?.initialized")
    tresc = page.frame_locator("#biogram .tox-edit-area iframe").locator("body")
    tresc.click()
    page.keyboard.type(tekst)
    expect(page.locator("#biogram textarea")).to_have_value(f"<p>{tekst}</p>")


def test_ostrzezenie_o_niezapisanej_innej_sekcji(strona_edycji):
    _wpisz_biogram(strona_edycji, "Niezapisane")
    okna = []
    strona_edycji.on("dialog", lambda d: (okna.append(d.type), d.dismiss()))
    strona_edycji.locator("#zdjecie button.primary").click()
    strona_edycji.wait_for_timeout(500)
    assert okna == ["beforeunload"]
    # Odmowa opuszczenia strony zostawia wpisany tekst.
    expect(strona_edycji.locator("#biogram textarea")).to_have_value(
        "<p>Niezapisane</p>"
    )


def test_podglad_w_nowym_oknie_nie_gubi_zmian(strona_edycji, autor_admina):
    _wpisz_biogram(strona_edycji, "Roboczy biogram")
    expect(strona_edycji.locator("#biogram-podglad")).to_have_text("Roboczy biogram")
    with strona_edycji.context.expect_page() as okno:
        strona_edycji.locator("#zdjecie [data-podglad-strony]").click()
    podglad = okno.value
    expect(podglad.get_by_text("To jest podgląd Twojej strony")).to_be_visible()
    expect(podglad.locator("img.autor-page__avatar")).to_have_attribute(
        "src", re.compile("^data:image/webp")
    )
    expect(podglad.locator(".autor-page__biogram-tresc")).to_have_text(
        "Roboczy biogram"
    )
    expect(strona_edycji.locator(KADR)).to_have_value("400,0,400,0")
    with podglad.expect_event("close"):
        podglad.get_by_role("button", name="Zamknij podgląd").click()
    strona_edycji.on("dialog", lambda d: d.accept())
    _zapisz_i_sprawdz_kolor(strona_edycji, autor_admina, kanal=1)


def test_poprawa_kadru_zapisanego_zdjecia(strona_edycji, autor_admina):
    ramka = strona_edycji.locator(SCENA)
    ramka.press("ArrowRight")
    _zapisz_i_sprawdz_kolor(strona_edycji, autor_admina, kanal=1)

    # Edytor otwiera oryginał w ostatnio zapisanym kadrze…
    strona_edycji.locator("[data-kadrowanie-zapisane]").click()
    expect(strona_edycji.locator(KADR)).to_have_value("380,0,400,0")
    # …a „Anuluj” niczego nie zmienia.
    strona_edycji.locator("[data-kadrowanie-anuluj]").click()
    expect(ramka).to_be_hidden()
    expect(strona_edycji.locator(KADR)).to_have_value("")

    strona_edycji.locator("[data-kadrowanie-zapisane]").click()
    expect(strona_edycji.locator(KADR)).to_have_value("380,0,400,0")
    for _ in range(30):
        ramka.press("ArrowRight")
    expect(strona_edycji.locator(KADR)).to_have_value("0,0,400,0")
    _zapisz_i_sprawdz_kolor(strona_edycji, autor_admina, kanal=0)
