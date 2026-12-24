"""Edycja profilu autora: wybór kadru wgrywanego zdjęcia w przeglądarce."""

import io
import re

import pytest
from django.urls import reverse
from model_bakery import baker
from PIL import Image
from playwright.sync_api import Page, expect

from bpp.models import Autor, Typ_Identyfikatora_Autora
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
    admin_user.autor_potwierdzony = True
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


@pytest.fixture(autouse=True)
def bez_okien_przegladarki(page: Page):
    """Żadnych pytań przeglądarki („czy opuścić stronę?”) przy edycji profilu."""
    okna = []
    page.on("dialog", lambda d: (okna.append(d.type), d.accept()))
    yield
    assert okna == []


def _zapisz(page: Page, sekcja):
    # Zapis przeładowuje stronę; na wolnej maszynie trwa to dłużej niż 5 s,
    # które `expect` daje na pojawienie się komunikatu.
    with page.expect_navigation():
        page.locator(f"#{sekcja} button.primary").click()
    expect(
        page.locator(f"#{sekcja} [role=status]", has_text="Zapisano.")
    ).to_be_visible()


def _zapisz_i_sprawdz_kolor(
    page: Page, autor, kanal, sekcja="zdjecie", rozmiar=(400, 400)
):
    expect(page.locator(PODGLAD)).to_be_visible()
    _zapisz(page, sekcja)
    autor.refresh_from_db()
    with Image.open(autor.zdjecie) as obraz:
        assert obraz.size == rozmiar
        piksel = obraz.getpixel((rozmiar[0] // 2, rozmiar[1] // 2))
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


def test_kadr_portretowy(strona_edycji, autor_admina):
    portret = strona_edycji.locator("[data-kadrowanie-proporcja=portret]")
    portret.click()
    expect(portret).to_have_attribute("aria-pressed", "true")
    # Zdjęcie ma 400 px wysokości → portret 300x400, na środku (zielony).
    expect(strona_edycji.locator(KADR)).to_have_value("450,0,300,400,0")
    # Płótna edytora i podglądu przyjmują kształt kadru.
    expect(strona_edycji.locator(SCENA)).to_have_attribute("height", "853")
    expect(strona_edycji.locator(PODGLAD)).to_have_attribute("height", "587")
    _zapisz_i_sprawdz_kolor(strona_edycji, autor_admina, kanal=1, rozmiar=(400, 533))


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


def test_przycisk_pod_biogramem_zapisuje_tez_zdjecie(strona_edycji, autor_admina):
    _wpisz_biogram(strona_edycji, "Nowy biogram")
    _zapisz_i_sprawdz_kolor(strona_edycji, autor_admina, kanal=1, sekcja="biogram")
    assert autor_admina.biogram == "<p>Nowy biogram</p>"


@pytest.fixture
def typ_scopus(transactional_db):
    """Scopus to typ ze słownika identyfikatorów (FD#708). Test z serwerem na
    żywo czyści bazę między testami — wpis z migracji mógł zniknąć. Musi
    powstać przed otwarciem strony edycji (pole formularza na typ)."""
    typ, _ = Typ_Identyfikatora_Autora.objects.get_or_create(
        nazwa="Scopus Author ID",
        defaults={
            "szablon_url": "https://www.scopus.com/authid/detail.uri?authorId={id}",
            "wzorzec": r"\d{6,15}",
            "podpowiedz": "Sam ciąg cyfr, np. 7004212771.",
        },
    )
    return typ


def test_blad_nie_gubi_zdjecia_ani_biogramu(typ_scopus, strona_edycji, autor_admina):
    _wpisz_biogram(strona_edycji, "Nowy biogram")
    pole = f"identyfikator_{typ_scopus.pk}"
    scopus = strona_edycji.locator(f"[name={pole}]")
    scopus.fill("abc")
    strona_edycji.locator("#profile button.primary").click()

    expect(strona_edycji.locator("[data-bledy-podsumowanie]")).to_contain_text(
        "Nie zapisano zmian"
    )
    expect(strona_edycji.locator(f"[data-bledy={pole}]")).to_contain_text(
        "Sam ciąg cyfr"
    )
    expect(scopus).to_have_attribute("aria-invalid", "true")
    expect(strona_edycji.locator(KADR)).to_have_value("400,0,400,0")

    scopus.fill("7004212771")
    _zapisz_i_sprawdz_kolor(strona_edycji, autor_admina, kanal=1, sekcja="profile")
    assert autor_admina.biogram == "<p>Nowy biogram</p>"
    assert autor_admina.identyfikatory.get(typ=typ_scopus).wartosc == "7004212771"


def test_podglad_w_okienku_na_stronie(strona_edycji, autor_admina):
    _wpisz_biogram(strona_edycji, "Roboczy biogram")
    expect(strona_edycji.locator("#biogram-podglad")).to_have_text("Roboczy biogram")
    okno = strona_edycji.locator("#podglad-okno")
    strona_edycji.locator("#biogram [data-podglad-strony]").click()
    expect(okno).to_be_visible()

    podglad = strona_edycji.frame_locator("iframe[name=podglad-profilu]")
    expect(podglad.get_by_text("To jest podgląd Twojej strony")).to_be_visible()
    expect(podglad.locator("img.autor-page__avatar")).to_have_attribute(
        "src", re.compile("^data:image/webp")
    )
    expect(podglad.locator(".autor-page__biogram-tresc")).to_have_text(
        "Roboczy biogram"
    )
    expect(podglad.locator(".sticky-header")).to_be_hidden()
    # Nie otworzyło się żadne nowe okno ani karta.
    assert len(strona_edycji.context.pages) == 1

    okno.get_by_role("button", name="Zamknij podgląd").click()
    expect(okno).to_be_hidden()
    expect(strona_edycji.locator(KADR)).to_have_value("400,0,400,0")

    strona_edycji.locator("#zdjecie [data-podglad-strony]").click()
    expect(okno).to_be_visible()
    expect(podglad.get_by_text("To jest podgląd Twojej strony")).to_be_visible()
    strona_edycji.locator("[data-podglad-zamknij]").focus()
    strona_edycji.keyboard.press("Escape")
    expect(okno).to_be_hidden()
    _zapisz_i_sprawdz_kolor(strona_edycji, autor_admina, kanal=1)


def test_podglad_z_mojego_profilu(channels_live_server, admin_page: Page, autor_admina):
    admin_page.goto(channels_live_server.url + reverse("bpp:profil-uzytkownika"))
    wait_for_page_load(admin_page)
    admin_page.locator("[data-podglad-strony]").click()
    expect(admin_page.locator("#podglad-okno")).to_be_visible()
    podglad = admin_page.frame_locator("iframe[name=podglad-profilu]")
    expect(podglad.get_by_text("ostatnio zapisaną wersję")).to_be_visible()
    assert len(admin_page.context.pages) == 1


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
