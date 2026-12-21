"""FD#746: kadr i podgląd logo uczelni na pasku menu w module redagowania."""

import io
import re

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
    glowny = admin_page.locator("#id_logo_kadr-edytor")
    expect(glowny.locator("[data-kadr-logo-edytor]")).to_be_visible()
    # Grappelli zamienia pola HTML5 na tekstowe — suwaki mają zostać suwakami.
    expect(glowny.locator("[data-krawedz=lewo]")).to_have_attribute("type", "range")
    pole = admin_page.locator("#id_logo_kadr")
    expect(pole).to_have_attribute("type", "hidden")

    glowny.locator("[data-kadr-logo-auto]").click()
    expect(pole).to_have_value("0.15,0.3,0.2,0.4")
    # Podgląd: kwadratowy wycinek na wysokość 56 px.
    podglad = glowny.locator("[data-kadr-logo-podglad=jasny]")
    assert podglad.evaluate("p => [p.width, p.height]") == [56, 56]

    admin_page.select_option("#id_logo_na_ciemnym_pasku", "sylwetka")
    expect(glowny.locator("[data-kadr-logo-podglad=ciemny]")).to_have_class(
        "bpp-kadr-logo__logo bpp-kadr-logo__logo--sylwetka"
    )

    glowny.locator("[data-kadr-logo-calosc]").click()
    expect(pole).to_have_value("")

    # Bez osobnego logo na ciemny pasek drugi edytor prosi o plik.
    ciemny = admin_page.locator("#id_logo_ciemne_kadr-edytor")
    expect(ciemny.locator("[data-kadr-logo-brak]")).to_be_visible()


def test_kadr_logo_na_ciemny_pasek(
    channels_live_server, admin_page: Page, uczelnia_z_logo
):
    uczelnia_z_logo.logo_ciemne.save("ciemne.png", uczelnia_z_logo.logo_www.open("rb"))
    admin_page.goto(
        channels_live_server.url
        + reverse("admin:bpp_uczelnia_change", args=[uczelnia_z_logo.pk])
        + "#ustawienie-logo_ciemne_kadr"
    )
    wait_for_page_load(admin_page)
    ciemny = admin_page.locator("#id_logo_ciemne_kadr-edytor")
    expect(ciemny.locator("[data-kadr-logo-edytor]")).to_be_visible()
    # Tylko podgląd na ciemnym pasku, z kształtem z pól logo na ciemny pasek.
    expect(ciemny.locator("[data-kadr-logo-podglad=jasny]")).to_have_count(0)
    ciemny.locator("[data-kadr-logo-auto]").click()
    expect(admin_page.locator("#id_logo_ciemne_kadr")).to_have_value("0.15,0.3,0.2,0.4")
    admin_page.select_option("#id_logo_ciemne_ramka", "kolo")
    expect(ciemny.locator("[data-kadr-logo-podglad=ciemny]")).to_have_class(
        "bpp-kadr-logo__logo bpp-kadr-logo__logo--ramka-kolo"
    )
    # Główne logo: na ciemnym pasku jest osobny plik — zamiast podglądu uwaga.
    glowny = admin_page.locator("#id_logo_kadr-edytor")
    expect(glowny.locator("[data-kadr-logo-ciemne]")).to_be_visible()
    expect(glowny.locator(".bpp-kadr-logo__pasek--ciemny")).to_be_hidden()


def test_konfigurator_pokazuje_obrazki_z_danych_uczelni(
    channels_live_server, admin_page: Page, uczelnia_z_logo
):
    """Konfigurator wyglądu nie wgrywa już logo, tła ani ikony — pokazuje
    miniatury i odnośniki do danych uczelni (FD#746)."""
    uczelnia_z_logo.tlo_obraz.save("tlo.png", uczelnia_z_logo.logo_www.open("rb"))
    bledy = []
    admin_page.on("pageerror", lambda e: bledy.append(str(e)))
    admin_page.goto(channels_live_server.url + reverse("bpp:konfigurator_wygladu"))
    wait_for_page_load(admin_page)
    admin_page.locator('button[data-krok="szczegoly"]').click()
    for sekcja in admin_page.locator('details.sekcja[data-sekcja^="szczegoly:"]').all():
        sekcja.evaluate("s => (s.open = true)")
    edycja = reverse("admin:bpp_uczelnia_change", args=[uczelnia_z_logo.pk])
    for klucz, kotwica in (
        ("logo_uczelni_na_pasku", "logo_kadr"),
        ("tlo_obraz_pokaz", "tlo_obraz"),
    ):
        pole = admin_page.locator(f'.pole[data-klucz="{klucz}"]')
        expect(pole.locator(".z-danych-uczelni img.miniatura")).to_be_visible()
        expect(pole.locator(".z-danych-uczelni a")).to_have_attribute(
            "href", f"{edycja}#ustawienie-{kotwica}"
        )
    sekcja_favicon = admin_page.locator('details[data-sekcja="favicon"]')
    sekcja_favicon.evaluate("s => (s.open = true)")
    expect(sekcja_favicon.locator("a")).to_have_attribute(
        "href", f"{edycja}#ustawienie-favicon_ico"
    )
    expect(admin_page.locator("#favicon-plik")).to_have_count(0)
    # Jedyny plik do wybrania to import ustawień (JSON), nie obrazek.
    expect(admin_page.locator('input[type="file"]:not(#wczytaj)')).to_have_count(0)
    assert bledy == []


def test_podglad_grafiki_w_tle_na_makiecie(
    channels_live_server, admin_page: Page, uczelnia_z_logo
):
    """FD#746: grafika w tle na makiecie strony — od razu po wybraniu pliku."""
    from bpp.models import MotywWlasny

    MotywWlasny.objects.create(
        uczelnia=uczelnia_z_logo,
        konfig={"tlo_obraz_pokaz": True, "tlo_pozycja": "lewy-gorny"},
    )
    admin_page.goto(
        channels_live_server.url
        + reverse("admin:bpp_uczelnia_change", args=[uczelnia_z_logo.pk])
        + "#ustawienie-tlo_obraz"
    )
    wait_for_page_load(admin_page)
    tlo = admin_page.locator("[data-grafika-tla]")
    expect(tlo.locator("[data-grafika-tla-brak]")).to_be_visible()
    expect(tlo.locator("[data-grafika-tla-podglad]")).to_be_hidden()

    with uczelnia_z_logo.logo_www.open("rb") as f:
        dane = f.read()
    admin_page.locator('input[type="file"][name="tlo_obraz"]').set_input_files(
        files=[{"name": "tlo.png", "mimeType": "image/png", "buffer": dane}]
    )
    expect(tlo.locator("[data-grafika-tla-podglad]")).to_be_visible()
    warstwy = tlo.locator("[data-grafika-tla-warstwa]")
    expect(warstwy).to_have_count(2)
    styl = warstwy.first.evaluate(
        "w => [w.style.backgroundImage, w.style.backgroundPosition, w.style.opacity]"
    )
    assert styl[0].startswith('url("blob:')
    assert styl[1] == "left top"
    assert styl[2] == "0.3"
    # Na makiecie jest logo uczelni z paska menu.
    expect(tlo.locator(".bpp-grafika-tla__logo").first).to_be_visible()


def test_konfigurator_odswieza_obrazki_po_zapisie_uczelni(
    channels_live_server, admin_page: Page, uczelnia_z_logo
):
    """FD#746: zmiana grafiki w tle w drugiej karcie (dane uczelni) — karta
    konfiguratora pokazuje nowy plik bez przeładowania strony."""
    admin_page.goto(channels_live_server.url + reverse("bpp:konfigurator_wygladu"))
    wait_for_page_load(admin_page)
    admin_page.locator('button[data-krok="szczegoly"]').click()
    for sekcja in admin_page.locator('details.sekcja[data-sekcja^="szczegoly:"]').all():
        sekcja.evaluate("s => (s.open = true)")
    pole = admin_page.locator('.pole[data-klucz="tlo_obraz_pokaz"]')
    expect(pole.locator(".z-danych-uczelni img.miniatura")).to_have_count(0)
    przyciski = admin_page.locator("[data-odswiez-obrazy-uczelni]")
    assert przyciski.count() >= 3  # logo, tło, ikona

    druga = admin_page.context.new_page()
    druga.goto(
        channels_live_server.url
        + reverse("admin:bpp_uczelnia_change", args=[uczelnia_z_logo.pk])
        + "#ustawienie-tlo_obraz"
    )
    wait_for_page_load(druga)
    with uczelnia_z_logo.logo_www.open("rb") as f:
        dane = f.read()
    druga.locator('input[type="file"][name="tlo_obraz"]').set_input_files(
        files=[{"name": "nowe-tlo.png", "mimeType": "image/png", "buffer": dane}]
    )
    druga.locator('input[name="_continue"]').click()
    wait_for_page_load(druga)

    # Komunikat przez BroadcastChannel po zapisie — bez przeładowania.
    miniatura = pole.locator(".z-danych-uczelni img.miniatura")
    expect(miniatura).to_have_attribute("src", re.compile(r"/media/tlo/nowe-tlo"))
    druga.close()
