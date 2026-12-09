"""Test weryfikujący naprawę błędu podwójnego potwierdzenia dla data-confirm.

Ten test sprawdza, czy kliknięcie przycisku z atrybutem data-confirm
wyświetla tylko JEDEN dialog potwierdzenia (a nie dwa, jak było przed naprawą).
"""

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Uczelnia


@pytest.mark.django_db
def test_data_confirm_shows_single_dialog(
    admin_page: Page,
    channels_live_server,
    okresy_ewaluacji,
):
    """Test sprawdzający, że data-confirm wyświetla tylko jeden dialog.

    Przed naprawą, kliknięcie przycisku z data-confirm powodowało wyświetlenie
    dwóch dialogów potwierdzenia (jeden z globalnego handlera w event-handlers.js,
    drugi z lokalnego handlera w szablonie). Po naprawie powinien być tylko jeden.
    """
    # Utwórz uczelnię wymaganą przez widok
    baker.make(Uczelnia, nazwa="Testowa Uczelnia")

    dialog_count = 0
    dialog_messages = []

    def handle_dialog(dialog):
        nonlocal dialog_count
        dialog_count += 1
        dialog_messages.append(dialog.message)
        # Odrzuć dialog żeby nie wysyłać formularza
        dialog.dismiss()

    # Zarejestruj handler dialogów
    admin_page.on("dialog", handle_dialog)

    # Przejdź do strony ewaluacja_optymalizacja
    url = channels_live_server.url + reverse("ewaluacja_optymalizacja:index")
    admin_page.goto(url)
    # Brak networkidle — strona ewaluacji ma stale otwarte połączenie
    # WebSocket, więc czekanie do bezczynności sieci nigdy się nie kończy
    # i marnowało domyślny 30 s timeout. Następujący `expect(...).to_be_visible()`
    # i tak ma własny auto-wait na element przycisku.

    # Zamknij banner cookie, jeśli istnieje (blokuje kliknięcia)
    admin_page.evaluate("if(window.Cookielaw) Cookielaw.accept()")

    # Znajdź przycisk z data-confirm - MUSI istnieć
    confirm_button = admin_page.locator("[data-confirm]").first
    expect(confirm_button).to_be_visible(
        timeout=5000,
    )

    # Kliknij przycisk
    confirm_button.click()

    # Poczekaj chwilę na ewentualne dodatkowe dialogi
    admin_page.wait_for_timeout(500)

    # Sprawdź że pojawił się dokładnie JEDEN dialog
    assert dialog_count == 1, (
        f"Oczekiwano 1 dialogu potwierdzenia, otrzymano {dialog_count}. "
        f"Komunikaty: {dialog_messages}"
    )


@pytest.mark.django_db
def test_data_confirm_cancel_prevents_action(
    admin_page: Page,
    channels_live_server,
    okresy_ewaluacji,
):
    """Test sprawdzający, że anulowanie dialogu data-confirm blokuje akcję.

    Po kliknięciu 'Anuluj' w dialogu potwierdzenia, formularz nie powinien
    zostać wysłany (nie powinno być żadnych requestów POST).
    """
    # Utwórz uczelnię wymaganą przez widok
    baker.make(Uczelnia, nazwa="Testowa Uczelnia")

    dialog_appeared = False
    form_submitted = False

    def handle_dialog(dialog):
        nonlocal dialog_appeared
        dialog_appeared = True
        # Odrzuć dialog (kliknij Anuluj)
        dialog.dismiss()

    def handle_request(request):
        nonlocal form_submitted
        # Sprawdź czy to request POST do bulk-start
        if "bulk/start" in request.url and request.method == "POST":
            form_submitted = True

    # Zarejestruj handlery
    admin_page.on("dialog", handle_dialog)
    admin_page.on("request", handle_request)

    # Przejdź do strony
    url = channels_live_server.url + reverse("ewaluacja_optymalizacja:index")
    admin_page.goto(url)
    # Brak networkidle — strona ewaluacji ma stale otwarte połączenie
    # WebSocket, więc czekanie do bezczynności sieci nigdy się nie kończy
    # i marnowało domyślny 30 s timeout. Następujący `expect(...).to_be_visible()`
    # i tak ma własny auto-wait na element przycisku.

    # Zamknij banner cookie, jeśli istnieje (blokuje kliknięcia)
    admin_page.evaluate("if(window.Cookielaw) Cookielaw.accept()")

    # Znajdź przycisk z data-confirm - MUSI istnieć
    confirm_button = admin_page.locator("[data-confirm]").first
    expect(confirm_button).to_be_visible(timeout=5000)

    # Kliknij przycisk
    confirm_button.click()

    # Poczekaj na potencjalne requesty
    admin_page.wait_for_timeout(500)

    # Sprawdź że dialog się pojawił
    assert dialog_appeared, "Dialog potwierdzenia nie pojawił się"

    # Sprawdź że formularz NIE został wysłany
    assert not form_submitted, (
        "Formularz został wysłany mimo anulowania dialogu potwierdzenia"
    )


@pytest.mark.django_db
@pytest.mark.parametrize("akceptuj", [True, False], ids=["akceptacja", "anulowanie"])
def test_przycisk_optymalizacji_z_odpinaniem_wysyla_post(
    admin_page: Page,
    channels_live_server,
    okresy_ewaluacji,
    akceptuj,
):
    """Przycisk „Optymalizuj, odpinając sloty” (dawniej link GET) wysyła
    formularz POST z tokenem CSRF — po potwierdzeniu, a po anulowaniu nic."""
    baker.make(Uczelnia, nazwa="Testowa Uczelnia")

    def handle_dialog(dialog):
        if akceptuj:
            dialog.accept()
        else:
            dialog.dismiss()

    wyslane = []

    def handle_request(request):
        if "optimize-unpin/" in request.url and "status" not in request.url:
            wyslane.append((request.method, request.post_data or ""))

    admin_page.on("dialog", handle_dialog)
    admin_page.on("request", handle_request)

    admin_page.goto(channels_live_server.url + reverse("ewaluacja_optymalizacja:index"))
    admin_page.evaluate("if(window.Cookielaw) Cookielaw.accept()")

    przycisk = admin_page.locator("#optimize-unpin-btn")
    expect(przycisk).to_be_visible(timeout=5000)
    przycisk.click()
    admin_page.wait_for_timeout(1000)

    if akceptuj:
        assert len(wyslane) == 1
        metoda, dane = wyslane[0]
        assert metoda == "POST"
        assert "csrfmiddlewaretoken" in dane
        # Widok przyjął żądanie (bez danych do optymalizacji odsyła na
        # stronę główną z komunikatem) — nie 405 ani 403.
        expect(admin_page.locator("body")).not_to_contain_text("CSRF")
    else:
        assert wyslane == []
