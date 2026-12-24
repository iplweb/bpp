"""2FA w prawdziwym Chromium pod WYMUSZANĄ ostrą CSP: parowanie aplikacji,
dodanie klucza (wirtualny klucz FIDO2 z CDP) i logowanie nim."""

import re
import time

import pytest
from playwright.sync_api import Page, expect

from dwuskladnikowe import logika
from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)
from integration_tests.test_minifikacja_stron import _minifikuj_dokumenty

LOGIN = "kmicic"
HASLO = "wrzos-kaktus-" + "lipa-7"


@pytest.fixture
def konto(transactional_db, django_user_model, uczelnia):
    return django_user_model.objects.create_user(
        username=LOGIN,
        password=HASLO,  # ggignore
    )


@pytest.fixture
def adres(channels_live_server):
    # WebAuthn nie działa pod adresem IP; localhost jest wyjątkiem od https.
    return re.sub(r"//[^:/]+", "//localhost", channels_live_server.url)


@pytest.fixture
def klucz_usb(page: Page):
    cdp = page.context.new_cdp_session(page)
    cdp.send("WebAuthn.enable")
    klucz = cdp.send(
        "WebAuthn.addVirtualAuthenticator",
        {
            "options": {
                "protocol": "ctap2",
                "transport": "usb",
                "automaticPresenceSimulation": True,
            }
        },
    )

    def dotykany(tak):
        """Czy ktoś dotyka klucza, gdy przeglądarka o to prosi."""
        cdp.send(
            "WebAuthn.setAutomaticPresenceSimulation",
            {"authenticatorId": klucz["authenticatorId"], "enabled": tak},
        )

    return dotykany


def _podaj_haslo(page, adres):
    _otworz(page, adres + "/accounts/login/?next=/bpp/profil/")
    page.fill("#id_username", "kmicic")
    page.fill("#id_password", HASLO)
    page.click("#id_submit")


def test_aplikacja_klucz_i_logowanie_kluczem(page: Page, adres, konto, klucz_usb):
    page.set_default_timeout(10_000)
    bledy = _wymus_ostra_polityke(page)
    _podaj_haslo(page, adres)
    page.get_by_role("link", name="Włącz logowanie dwuskładnikowe").click()
    page.fill("#id_password", HASLO)
    page.get_by_role("button", name="Dalej").click()

    # Aplikacja: obrazek QR faktycznie się wyświetla.
    page.get_by_role("link", name="Sparuj aplikację").click()
    qr = page.get_by_alt_text("Kod QR do sparowania aplikacji")
    expect(qr).to_be_visible()
    assert qr.evaluate("el => el.complete && el.naturalWidth > 100")
    sekret = (
        page.locator("code")
        .filter(has_text=re.compile(r"^([A-Z2-7]{4} ?){8}$"))
        .inner_text()
        .replace(" ", "")
    )
    page.fill("#id_kod", logika.kod_totp(sekret, int(time.time()) // 30))
    page.get_by_role("button", name="Sparuj", exact=True).click()
    expect(page.locator("ul.no-bullet li code")).to_have_count(10)
    page.get_by_role("link", name="Kody zapisane, dalej").click()

    # Klucz sprzętowy.
    page.get_by_role("link", name="Dodaj klucz").click()
    page.fill("#id_nazwa", "YubiKey")
    page.get_by_role("button", name="Dodaj klucz").click()
    expect(page.get_by_role("cell", name="YubiKey")).to_be_visible()

    # Ten sam klucz drugi raz: przeglądarka odmawia, strona mówi dlaczego.
    page.get_by_role("link", name="Dodaj klucz").click()
    page.fill("#id_nazwa", "Drugi")
    page.get_by_role("button", name="Dodaj klucz").click()
    expect(page.locator("[data-klucz-blad]")).to_contain_text("już dodany")
    _sprawdz_brak_naruszen(page, bledy)

    # Ponowne logowanie: hasło + dotknięcie klucza, bez klikania.
    page.context.clear_cookies()
    _podaj_haslo(page, adres)
    expect(page.get_by_role("heading", name="Mój profil")).to_be_visible()
    expect(page.get_by_text("klucze sprzętowe: 1")).to_be_visible()
    _sprawdz_brak_naruszen(page, bledy)


def test_admin_drugi_krok_i_pole_wylaczenia(
    page: Page, adres, konto, admin_user, klucz_usb
):
    """Logowanie kluczem w wyglądzie panelu, z zachowaniem ``next``; potem
    wyłączenie 2FA innemu kontu polem w jego formularzu.

    Bez sprawdzania adresów: ``_wymus_ostra_polityke`` sam podąża za
    przekierowaniami, więc ``page.url`` zostaje sprzed przekierowania."""
    page.set_default_timeout(10_000)
    bledy = _wymus_ostra_polityke(page)
    sekret = logika.nowy_sekret()
    logika.zapisz_aplikacje(admin_user, sekret, krok=0)
    logika.zapisz_aplikacje(konto, logika.nowy_sekret(), krok=0)
    formularz = f"/admin/bpp/bppuser/{konto.pk}/change/"

    def podaj_haslo():
        _otworz(page, adres + formularz)
        page.fill("#id_username", "admin")
        page.fill("#id_password", "password")
        page.locator("input[type=submit]").click()

    podaj_haslo()
    expect(page.locator("#id_kod")).to_be_focused()
    page.fill("#id_kod", logika.kod_totp(sekret, int(time.time()) // 30))
    expect(page.locator("#bppuser_form")).to_be_visible()

    # Klucz dodany w profilu działa też w drugim kroku panelu.
    _otworz(page, adres + "/bpp/profil/2fa/klucz/")
    page.fill("#id_nazwa", "YubiKey")
    page.get_by_role("button", name="Dodaj klucz").click()
    expect(page.get_by_role("heading", name="Kody zapasowe")).to_be_visible()
    page.context.clear_cookies()
    podaj_haslo()
    expect(page.locator("#bppuser_form")).to_be_visible()

    # Świeże wejście: formularz bez „action” wysyła się pod adres strony.
    page.goto(adres + formularz)
    page.locator("#id_wylacz_2fa").check()
    page.locator("input[name=_continue]").click()
    expect(
        page.get_by_text("Wyłączono logowanie dwuskładnikowe.").first
    ).to_be_visible()
    expect(page.locator("#id_wylacz_2fa")).to_have_count(0)
    assert not logika.ma_drugi_skladnik(konto)
    _sprawdz_brak_naruszen(page, bledy)


def test_wymuszone_2fa_kluczem_po_minifikacji(page: Page, adres, konto, klucz_usb):
    """Administrator wymaga 2FA; użytkownik dodaje klucz i loguje się nim.

    Strony są zminifikowane jak na produkcji: znika tam ``type="submit"``
    przycisków, na czym wykładał się ``klucz.js``."""
    page.set_default_timeout(10_000)
    bledy, _rozmiary = _minifikuj_dokumenty(page)
    konto.wymagaj_2fa = True
    konto.save()

    def podaj_haslo():
        page.goto(adres + "/accounts/login/?next=/bpp/profil/")
        page.fill("#id_username", LOGIN)
        page.fill("#id_password", HASLO)
        page.click("#id_submit")

    podaj_haslo()
    expect(page.get_by_text("Administrator BPP wymaga")).to_be_visible()
    page.get_by_role("link", name="Dodaj klucz").click()
    page.fill("#id_nazwa", "YubiKey")
    page.get_by_role("button", name="Dodaj klucz").click()
    page.get_by_role("link", name="Kody zapisane, dalej").click()
    expect(page.get_by_role("heading", name="Mój profil")).to_be_visible()

    page.context.clear_cookies()
    podaj_haslo()
    expect(page.get_by_role("heading", name="Mój profil")).to_be_visible()
    assert bledy == []


@pytest.mark.parametrize("panel", [False, True])
def test_klucz_i_aplikacja_przejscie_do_kodu(
    page: Page, adres, konto, klucz_usb, panel
):
    """Konto z kluczem i aplikacją, klucza nie ma pod ręką: link rozwija pole
    kodu. Po błędzie nic nie dzieje się samo, przycisk pyta o klucz od nowa."""
    page.set_default_timeout(10_000)
    bledy = _wymus_ostra_polityke(page)
    konto.is_staff = konto.is_superuser = True
    konto.save()
    _podaj_haslo(page, adres)
    page.get_by_role("link", name="Włącz logowanie dwuskładnikowe").click()
    page.fill("#id_password", HASLO)
    page.get_by_role("button", name="Dalej").click()
    page.get_by_role("link", name="Dodaj klucz").click()
    page.fill("#id_nazwa", "YubiKey")
    page.get_by_role("button", name="Dodaj klucz").click()
    expect(page.get_by_role("heading", name="Kody zapasowe")).to_be_visible()
    sekret = logika.nowy_sekret()
    logika.zapisz_aplikacje(konto, sekret, krok=0)
    klucz_usb(False)

    def do_drugiego_kroku():
        # Przerwane wczytywanie poprzedniej strony dałoby „$ is not defined”.
        page.wait_for_load_state("load")
        page.context.clear_cookies()
        if panel:
            _otworz(page, adres + "/admin/bpp/bppuser/")
            page.fill("#id_username", LOGIN)
            page.fill("#id_password", HASLO)
            page.locator("input[type=submit]").click()
        else:
            _podaj_haslo(page, adres)
        expect(page.locator("#id_kod")).to_be_hidden()
        page.wait_for_load_state("load")
        page.get_by_text("Użyj kodu z aplikacji albo kodu zapasowego").click()
        expect(page.locator("#id_kod")).to_be_focused()
        expect(page.locator("[data-klucz-blad]")).to_be_hidden()

    zalogowany = (
        page.get_by_role("heading", name="Użytkownicy")
        if panel
        else page.get_by_role("heading", name="Mój profil")
    )

    # Zły kod wysyła się sam, ale poprawiony już nie. Klucz: przyciskiem.
    do_drugiego_kroku()
    dobry = logika.kod_totp(sekret, int(time.time()) // 30)
    page.fill("#id_kod", f"{(int(dobry) + 1) % 10**6:06d}")
    expect(page.get_by_text("Niepoprawny kod.")).to_be_visible()
    expect(page.locator("#id_kod")).to_be_focused()
    klucz_usb(True)
    page.fill("#id_kod", "000000")
    page.wait_for_timeout(500)
    expect(page.locator("#id_kod")).to_have_value("000000")
    expect(page.locator(".kod-kratka--pelna")).to_have_text(["0"] * 6)
    _sprawdz_brak_naruszen(page, bledy)
    page.get_by_role("button", name="Użyj klucza sprzętowego").click()
    expect(zalogowany).to_be_visible()

    # Dobry kod: bez klikania.
    klucz_usb(False)
    do_drugiego_kroku()
    page.fill("#id_kod", logika.kod_totp(sekret, int(time.time()) // 30))
    expect(zalogowany).to_be_visible()
    _sprawdz_brak_naruszen(page, bledy)

    # Kod zapasowy: wklejony w kratki sam zamienia je na zwykłe pole.
    zapasowy = logika.nowe_kody(konto)[0]
    do_drugiego_kroku()
    page.keyboard.type("12a")
    expect(page.locator(".kod-kratka")).to_have_count(0)
    expect(page.locator("#id_kod")).to_have_value("12a")
    page.get_by_role("button", name="Mam kod z aplikacji").click()
    expect(page.locator(".kod-kratka")).to_have_count(6)
    page.keyboard.type("1 2")
    expect(page.locator("#id_kod")).to_have_value("12")
    page.get_by_role("button", name="Mam kod zapasowy").click()
    expect(page.get_by_label("Kod zapasowy")).to_be_focused()
    page.fill("#id_kod", zapasowy)
    page.get_by_role("button", name="Potwierdź kod").click()
    expect(zalogowany).to_be_visible()
    _sprawdz_brak_naruszen(page, bledy)
