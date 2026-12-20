"""Moduł redagowania: autor spoza BPP ze zgłoszenia → „➕ Dodaj jako nowego
autora” (formularz autora w oknie popup) wiąże wiersz z nowym autorem."""

import os

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Autor
from zglos_publikacje.models import Zgloszenie_Publikacji, Zgloszenie_Publikacji_Autor


@pytest.mark.django_db(transaction=True)
def test_dodaj_jako_nowego_autora_w_popupie(
    admin_page: Page,
    channels_live_server,
    typy_odpowiedzialnosci,
    uczelnia,
    obca_jednostka,
):
    zgloszenie = baker.make(
        Zgloszenie_Publikacji,
        tytul_oryginalny="Praca zbiorowa",
        email="zglaszajacy@example.com",
        rok=2023,
        rodzaj_zglaszanej_publikacji=Zgloszenie_Publikacji.Rodzaje.ARTYKUL,
        strona_www="https://example.com/praca",
    )
    zpa = Zgloszenie_Publikacji_Autor.objects.create(
        rekord=zgloszenie,
        typ_odpowiedzialnosci=typy_odpowiedzialnosci["aut."],
        kolejnosc=0,
        rok=2023,
        imiona="Anna",
        nazwisko="Popupowa",
        orcid="0000-0002-1825-0097",
    )
    # Bez jednostki autora dopasowanie bierze obcą jednostkę uczelni.
    uczelnia.obca_jednostka = obca_jednostka
    uczelnia.save()

    page = admin_page
    page.goto(
        channels_live_server.url
        + reverse(
            "admin:zglos_publikacje_zgloszenie_publikacji_change",
            args=[zgloszenie.pk],
        )
    )
    page.click("a.autor-spoza-bpp-link")
    page.wait_for_load_state("domcontentloaded")
    expect(page.locator("fieldset[id^=dopasuj-wiersz] h2")).to_contain_text("Anna Popupowa")

    if katalog := os.environ.get("BPP_ZRZUTY_ZGLOS_AUTORZY"):
        page.screenshot(path=os.path.join(katalog, "admin-dopasuj-wiersz.png"))

    with page.expect_popup() as okno:
        page.click("a.dodaj-nowego-autora")
    popup = okno.value
    popup.wait_for_load_state("domcontentloaded")
    expect(popup.locator("[name=imiona]")).to_have_value("Anna")
    expect(popup.locator("[name=nazwisko]")).to_have_value("Popupowa")
    expect(popup.locator("[name=orcid]")).to_have_value("0000-0002-1825-0097")
    popup.click("[name=_save]")

    # Popup się zamyka, strona sama zapisuje dopasowanie i wraca do zgłoszenia.
    page.wait_for_url("**/change/", timeout=20000)
    expect(page.locator("body")).to_contain_text("Dopasowano autorów spoza BPP: 1")

    nowy = Autor.objects.get(nazwisko="Popupowa")
    assert nowy.orcid == "0000-0002-1825-0097"
    zpa.refresh_from_db()
    assert zpa.autor == nowy
    assert zpa.jednostka == obca_jednostka
