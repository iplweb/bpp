import pytest
from django.test import Client
from django.urls.base import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import BppUser
from bpp.models.cache import Rekord


def _login_cookie(user):
    """Zaloguj usera Clientem i zwróć ciasteczko sesji (dla kontekstu Playwright)."""
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


@pytest.mark.django_db
def test_wyrzuc(wydawnictwo_zwarte, page: Page, live_server):
    """Test that removeFromResults function works - strikes through the element."""
    page.goto(live_server.url + reverse("multiseek:index"))
    page.evaluate("Cookielaw.accept()")

    # Load results into iframe using the preview button (POSTs to
    # ./live-results/ targeting the list_frame iframe). Wait for the POST
    # response so we know the iframe is about to navigate.
    with page.expect_response(
        lambda r: "live-results" in r.url and r.request.method == "POST"
    ):
        page.click("#sendQueryButton")

    # Get the iframe and wait for the navigation triggered by the POST to
    # complete. ``domcontentloaded`` on the frame returns once the new
    # document is parsed — ``.evaluate`` would otherwise race the previous
    # execution context being torn down by the navigation.
    #
    # ``page.frame(name=...)`` transiently returns ``None`` while the POST-driven
    # navigation is committing (the frame is detached then re-attached under the
    # same name). Under parallel CI load this window is wide enough that a single
    # lookup lands on the ``None`` gap → ``AttributeError`` on ``wait_for_load_state``.
    # Poll until the frame object is available before using it.
    iframe_frame = None
    for _ in range(100):  # up to ~10s at 100ms per tick
        iframe_frame = page.frame(name="list_frame")
        if iframe_frame is not None:
            break
        page.wait_for_timeout(100)
    assert iframe_frame is not None, (
        "iframe 'list_frame' nie pojawiła się po POST do ./live-results/ "
        "(nawigacja iframe nie zdążyła się zarejestrować)."
    )
    iframe_frame.wait_for_load_state("domcontentloaded")

    # Then wait for the actual result element to render
    iframe_frame.locator(".multiseek-element").first.wait_for(timeout=15000)

    # Call removeFromResults in iframe context (element is in iframe)
    rekord_pk = Rekord.objects.all().first().js_safe_pk
    iframe_frame.evaluate(f"multiseek.removeFromResults('{rekord_pk}')")

    # Wait for element to be struck through in iframe
    iframe_frame.wait_for_function(
        """() => {
            const element = document.querySelector('.multiseek-element');
            return element && element.style.textDecoration.includes('line-through');
        }"""
    )

    # Call again to restore (toggle behavior)
    iframe_frame.evaluate(f"multiseek.removeFromResults('{rekord_pk}')")

    # Wait for element to NOT be struck through
    iframe_frame.wait_for_function(
        """() => {
            const element = document.querySelector('.multiseek-element');
            return element && !element.style.textDecoration.includes('line-through');
        }"""
    )


def test_szukaj(page: Page, live_server):
    page.goto(live_server.url + reverse("multiseek:index"))
    page.evaluate("Cookielaw.accept()")

    # #multiseek-szukaj (submit-mine) POSTs to ./results/ and navigates the
    # parent window. Use expect_navigation so we block until that nav
    # completes — without it, the assertions below could pass on the
    # pre-search page (which has no error message either).
    with page.expect_navigation(wait_until="domcontentloaded"):
        page.click("#multiseek-szukaj")

    # Check for both lowercase and uppercase error messages
    expect(page.locator("body")).not_to_contain_text("błąd serwera")
    expect(page.locator("body")).not_to_contain_text("Błąd serwera")


@pytest.mark.django_db
def test_szukaj_i_podglad_wysylaja_token_csrf(
    wydawnictwo_zwarte, page: Page, live_server
):
    """Wyniki i podgląd na żywo przyjmują POST tylko z tokenem CSRF — JS
    wyszukiwarki musi go wysłać, a obie ścieżki muszą zwrócić wyniki."""
    page.goto(live_server.url + reverse("multiseek:index"))
    page.evaluate("Cookielaw.accept()")
    page.wait_for_selector("#sendQueryButton", state="visible")

    # Podgląd na żywo: POST do ./live-results/ w ramce list_frame.
    with page.expect_response(
        lambda r: "live-results" in r.url and r.request.method == "POST"
    ) as podglad:
        page.click("#sendQueryButton")
    assert podglad.value.status == 200
    assert "csrfmiddlewaretoken=" in (podglad.value.request.post_data or "")
    ramka = page.frame_locator("iframe[name=list_frame]")
    expect(ramka.locator(".multiseek-element").first).to_be_visible(timeout=15000)

    # Pełne wyniki: POST do ./results/ w głównym oknie.
    with page.expect_response(
        lambda r: r.url.endswith("/multiseek/results/") and r.request.method == "POST"
    ) as wyniki:
        page.click("#multiseek-szukaj")
    assert wyniki.value.status == 200
    assert "csrfmiddlewaretoken=" in (wyniki.value.request.post_data or "")
    expect(page.locator(".multiseek-element").first).to_be_visible(timeout=15000)
    expect(page.locator("body")).not_to_contain_text("CSRF")


@pytest.mark.django_db
def test_multiseek_sortowanie_wg_zrodlo_lub_nadrzedne(
    uczelnia,
    page: Page,
    wydawnictwo_zwarte,
    statusy_korekt,
    admin_client,
    rf,
    live_server,
):
    page.goto(live_server.url + reverse("multiseek:index"))
    page.evaluate("Cookielaw.accept()")
    # Wait until the form is ready instead of for networkidle.
    page.wait_for_selector("#multiseek-szukaj", state="visible")

    page.select_option("#id_ordering_0", "9")  # wyd. nadrzedne/zrodlo
    with page.expect_navigation(wait_until="domcontentloaded"):
        page.click("#multiseek-szukaj")

    expect(page.locator("body")).not_to_contain_text("Błąd serwera")
    expect(page.locator("body")).not_to_contain_text("błąd serwera")


def test_multiseek_tabelka_wyswietlanie(page: Page, live_server):
    page.goto(live_server.url + reverse("multiseek:index"))
    page.evaluate("Cookielaw.accept()")
    page.wait_for_selector("#multiseek-szukaj", state="visible")

    page.select_option("#id_report_type", "1")  # tabela
    with page.expect_navigation(wait_until="domcontentloaded"):
        page.click("#multiseek-szukaj")

    expect(page.locator("body")).not_to_contain_text("błąd serwera")
    expect(page.locator("body")).not_to_contain_text("Błąd serwera")


@pytest.mark.django_db
def test_save_form_csrf(page: Page, live_server):
    """Reprodukcja FreshDesk #378: zalogowany staff zapisuje formularz.

    saveForm() z multiseek.js czyta ``window.multiseekCSRFToken`` i POST-uje go
    jako ``csrfmiddlewaretoken`` na ``./save_form/``. Gdy szablon nie renderuje
    tego tokenu, POST konczy sie 403 (CSRF), a uzytkownik dostaje alert o bledzie
    serwera ("formularz NIE zostal zapisany"). Ten test przechodzi caly flow w
    przegladarce: prompt o nazwe -> confirm o publicznosci -> POST i sprawdza, ze
    serwer NIE odrzucil zapisu oraz ze formularz faktycznie zostal zapisany.
    """
    admin = baker.make(BppUser, is_superuser=True, is_staff=True)
    sid = _login_cookie(admin)
    page.context.add_cookies(
        [{"name": "sessionid", "value": sid, "url": live_server.url}]
    )

    # saveForm() pyta o nazwe (prompt) i o publicznosc (confirm), a na koncu
    # pokazuje alert. Obslugujemy dialogi automatycznie, zeby flow doszedl do
    # POST-a na ./save_form/.
    def handle_dialog(dialog):
        if dialog.type == "prompt":
            dialog.accept("formularz #378")
        else:
            dialog.accept()

    page.on("dialog", handle_dialog)

    page.goto(live_server.url + reverse("multiseek:index"))
    page.evaluate("Cookielaw.accept()")
    # „Zapisz formularz" siedzi w rozwijanym menu „Formularz".
    page.click("#multiseekFormularzMenu")
    page.wait_for_selector("#saveFormButton", state="visible")

    # saveForm odpala POST po dwoch setTimeout(500ms), wiec czekamy na response.
    with page.expect_response(
        lambda r: r.url.endswith("/save_form/") and r.request.method == "POST",
        timeout=15000,
    ) as resp_info:
        page.click("#saveFormButton")

    response = resp_info.value
    assert response.status != 403, (
        "POST /save_form/ zwrocil 403 — token CSRF (window.multiseekCSRFToken) "
        "nie dotarl do POST-a. Regresja FreshDesk #378."
    )
    assert "saved" in response.text(), (
        f"Zapis formularza nie powiodl sie, odpowiedz serwera: {response.text()}"
    )


@pytest.mark.django_db
def test_multiseek_pusty_formularz_z_sesji_ma_domyslne_pole(
    page: Page, live_server, uczelnia
):
    """„Przeglądaj najnowsze prace" przy małej bazie nie wysyła żadnego
    warunku, więc w sesji ląduje formularz bez pól. Strona multiseeka ma
    wtedy pokazać domyślne puste pole (jak świeży formularz), a nie samą
    ramkę z przyciskami „dodaj pole/dodaj ramkę"."""
    page.goto(live_server.url + reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    page.evaluate("Cookielaw.accept()")
    page.get_by_text("Przeglądaj najnowsze prace").click()
    page.wait_for_url("**/multiseek/")

    # ``#field-list`` to kontener pól ramki — liczymy tylko pola ``field-N``.
    pola = page.locator("#frame-0 [id^=field-]:not(#field-list)")
    expect(pola).to_have_count(1)
    expect(page.locator("#id_report_type option:checked")).to_have_text("lista")
    expect(page.locator("#id_ordering_0 option:checked")).to_have_text("utworzono")
    expect(page.locator("#order_0_dir")).to_be_checked()


@pytest.mark.django_db
def test_multiseek_edycja_tytulu(wydawnictwo_zwarte, page: Page, live_server):
    """Klik w tytuł wyników otwiera pole z „Zapisz”; zapisany tytuł zostaje
    w sesji (widać go po przeładowaniu), a „Anuluj” przywraca poprzedni."""
    page.goto(live_server.url + reverse("multiseek:index"))
    page.evaluate("Cookielaw.accept()")
    page.wait_for_selector("#multiseek-szukaj", state="visible")
    with page.expect_navigation(wait_until="domcontentloaded"):
        page.click("#multiseek-szukaj")

    tytul = page.locator("h1.bpp-multiseek-title")
    expect(tytul).to_have_text("Rezultat wyszukiwania")

    tytul.click()
    page.fill("textarea.multiseek-tytul-pole", "Publikacje wydziału 2024")
    with page.expect_response(lambda r: "update-multiseek-title" in r.url) as zapis:
        page.click(".jip-ok-button")
    # Zmiana tytułu przyjmuje tylko POST z tokenem CSRF.
    assert zapis.value.status == 200
    assert "csrfmiddlewaretoken=" in (zapis.value.request.post_data or "")
    expect(tytul).to_have_text("Publikacje wydziału 2024")

    page.reload()
    expect(tytul).to_have_text("Publikacje wydziału 2024")

    # Ołówek też otwiera edycję; Anuluj nie zmienia tytułu.
    page.click("#edit-activator")
    page.fill("textarea.multiseek-tytul-pole", "Nie zapisuj")
    page.click(".jip-cancel-button")
    expect(tytul).to_have_text("Publikacje wydziału 2024")


@pytest.mark.django_db
def test_multiseek_reset_formularza_czysci_tytul_z_tokenem(page: Page, live_server):
    """„Wyczyść” na formularzu wyszukiwarki zeruje tytuł raportu POST-em
    z tokenem CSRF (bez tokenu serwer odpowiada 403)."""
    page.goto(live_server.url + reverse("multiseek:index"))
    page.evaluate("Cookielaw.accept()")
    page.wait_for_selector("#resetFormButton", state="visible")
    page.on("dialog", lambda dialog: dialog.accept())

    with page.expect_response(lambda r: "update-multiseek-title" in r.url) as reset:
        page.click("#resetFormButton")
    assert reset.value.status == 200
    assert "csrfmiddlewaretoken=" in (reset.value.request.post_data or "")
