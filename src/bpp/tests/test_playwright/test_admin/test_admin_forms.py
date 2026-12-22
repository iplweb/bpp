import time

import pytest
from django.db import transaction
from django.urls import reverse
from playwright.sync_api import Page

from bpp.models.zrodlo import Punktacja_Zrodla
from bpp.tests import any_autor, any_jednostka
from bpp.tests.util import CURRENT_YEAR, any_zrodlo
from django_bpp.playwright_util import (
    przejdz_do_zakladki,
    select_select2_autocomplete,
    set_select2_value,
)


def _wait_until(predicate, page=None, timeout: float = 5.0, interval_ms: int = 50):
    """Poll ``predicate`` until truthy or ``timeout`` (s) elapses.

    When polling depends on Playwright-side events (dialog handlers,
    page-driven state), pass ``page`` so the loop pumps Playwright's event
    loop via ``page.wait_for_timeout``. A plain ``time.sleep`` blocks the
    main thread and can starve user-registered callbacks like dialog
    handlers. For pure Python state (e.g. DB queries) ``page`` can be
    omitted.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        if page is not None:
            page.wait_for_timeout(interval_ms)
        else:
            time.sleep(interval_ms / 1000)
    return predicate()


@pytest.mark.django_db(transaction=True)
def test_automatycznie_uzupelnij_punkty(admin_page: Page, channels_live_server):
    """Test automatic points population button without selecting source first."""
    url = reverse("admin:bpp_wydawnictwo_ciagle_add")

    admin_page.goto(channels_live_server.url + url)

    zrodlo = any_zrodlo(nazwa="FOO BAR")

    przejdz_do_zakladki(admin_page, "punktacja-i-ewaluacja")

    # Wait for the button to appear
    admin_page.wait_for_selector("#id_wypelnij_pola_punktacji_button", state="visible")

    # Setup dialog handler to capture first message
    dialog_messages = []

    def handle_dialog(dialog):
        dialog_messages.append(dialog.message)
        dialog.accept()

    admin_page.on("dialog", handle_dialog)

    # Click button without selecting source
    admin_page.click("#id_wypelnij_pola_punktacji_button")

    # Wait for dialog to be handled (pump Playwright event loop so the
    # ``handle_dialog`` callback can fire)
    _wait_until(lambda: len(dialog_messages) > 0, page=admin_page)
    assert len(dialog_messages) > 0
    assert "Najpierw wybierz jakie" in dialog_messages[0]

    # Po komunikacie formularz sam przechodzi na zakładkę „Opis” z polem
    # „Źródło” (``window.bpp.pokazPole``).
    admin_page.wait_for_selector(
        '[data-grp-tab-panel="opis"].grp-tab-active', state="visible"
    )

    set_select2_value(
        admin_page,
        "id_zrodlo",
        zrodlo.pk,
        label=zrodlo.nazwa,
        timeout=30000,
    )

    # Click button again
    przejdz_do_zakladki(admin_page, "punktacja-i-ewaluacja")
    admin_page.click("#id_wypelnij_pola_punktacji_button")

    # Wait for second dialog
    _wait_until(lambda: len(dialog_messages) > 1, page=admin_page)
    assert len(dialog_messages) > 1
    assert "Uzupełnij pole" in dialog_messages[1]

    # Disable onbeforeunload handler
    admin_page.evaluate("window.onbeforeunload = function(e) {};")


@pytest.mark.django_db(transaction=True)
def test_liczba_znakow_wydawniczych_liczba_arkuszy_wydawniczych(
    admin_page: Page, channels_live_server
):
    """Test automatic calculation between character count and sheet count."""
    url = reverse("admin:bpp_wydawnictwo_zwarte_add")
    admin_page.goto(channels_live_server.url + url)

    # Wait for liczba_arkuszy_wydawniczych field to be present
    admin_page.wait_for_selector(
        "#id_liczba_arkuszy_wydawniczych", state="attached", timeout=10000
    )

    # Set liczba_znakow_wydawniczych to 40000 and verify automatic calculation
    admin_page.evaluate(
        "django.jQuery('#id_liczba_znakow_wydawniczych').val('40000').change()"
    )
    assert admin_page.locator("#id_liczba_arkuszy_wydawniczych").input_value() == "1.00"

    # Set liczba_arkuszy_wydawniczych to 0.5 and verify automatic calculation
    admin_page.evaluate(
        "django.jQuery('#id_liczba_arkuszy_wydawniczych').val('0.5').change()"
    )
    assert admin_page.locator("#id_liczba_znakow_wydawniczych").input_value() == "20000"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("url", ["wydawnictwo_ciagle", "wydawnictwo_zwarte"])
def test_uzupelnij_strona_tom_nr_zeszytu(url, admin_page: Page, channels_live_server):
    """Test automatic population of page, volume, and issue number fields."""
    url_path = reverse(f"admin:bpp_{url}_add")
    admin_page.goto(channels_live_server.url + url_path)
    admin_page.wait_for_load_state("domcontentloaded")

    # Wait for form fields to be present
    admin_page.wait_for_selector('textarea[name="informacje"]', state="attached")
    admin_page.wait_for_selector("#id_strony_get", state="attached")

    # Fill in the informacje and szczegoly fields
    # informacje is TextField (textarea), szczegoly is CharField (input)
    admin_page.fill('textarea[name="informacje"]', "1993 vol. 5 z. 1")
    admin_page.fill('input[name="szczegoly"]', "s. 4-3")

    # Scroll element into view and click
    admin_page.evaluate(
        """
        const elem = document.getElementById('id_strony_get');
        elem.scrollIntoView();
    """
    )
    admin_page.click("#id_strony_get")

    # Wait for tom field to be populated
    admin_page.wait_for_function(
        """() => {
            const tom = document.querySelector('input[name="tom"]');
            return tom && tom.value !== '';
        }"""
    )

    # Verify extracted values
    assert admin_page.locator('input[name="strony"]').input_value() == "4-3"
    assert admin_page.locator('input[name="tom"]').input_value() == "5"

    if url == "wydawnictwo_ciagle":
        assert admin_page.locator('input[name="nr_zeszytu"]').input_value() == "1"


@pytest.mark.django_db(transaction=True)
def test_admin_wydawnictwo_ciagle_dowolnie_zapisane_nazwisko(
    admin_page: Page, channels_live_server, autor_jan_kowalski
):
    """Test entering a custom author name in the zapisany_jako field."""
    admin_page.goto(
        channels_live_server.url + reverse("admin:bpp_wydawnictwo_ciagle_add")
    )
    admin_page.wait_for_load_state("domcontentloaded")

    # Click the "add author" button (grp-add-handler)
    przejdz_do_zakladki(admin_page, "autorzy")
    admin_page.locator(".grp-add-handler").first.click()

    # Wait for the autor field to appear
    admin_page.wait_for_selector("#id_autorzy_set-0-autor", state="visible")

    # Author selection only prepares the tested field. Its change handler still
    # runs and finishes before we type the custom name character by character.
    set_select2_value(
        admin_page,
        "id_autorzy_set-0-autor",
        autor_jan_kowalski.pk,
        label=str(autor_jan_kowalski),
        timeout=30000,
    )

    # NIE ZASTĘPOWAĆ przez set_select2_value: wpisywanie dowolnej wartości
    # znak po znaku oraz utworzenie jej przez Select2 są przedmiotem testu.
    select_select2_autocomplete(
        admin_page,
        "id_autorzy_set-0-zapisany_jako",
        "Dowolny tekst",
        timeout=30000,
    )

    # Verify the value was set correctly
    assert (
        admin_page.locator("#id_autorzy_set-0-zapisany_jako").input_value()
        == "Dowolny tekst"
    )


@pytest.mark.django_db(transaction=True)
def test_zrodlo_select2_autocomplete_dziala(admin_page: Page, channels_live_server):
    """Prawdziwy autocomplete pola „Źródło" — okablowanie widget → endpoint.

    NIE ZASTĘPOWAĆ przez set_select2_value: to JEDYNY test przeglądarkowy
    przechodzący przez autocomplete `id_zrodlo`. Pozostałe testy ustawiają to
    pole przez DOM, bo Select2 jest tam poboczny — ale gdyby nikt nie wpisywał
    tu nic naprawdę, zerwanie połączenia widgetu z `bpp:admin-zrodlo-autocomplete`
    (zmiana `url=` w formularzu, forward, uprawnienia, format odpowiedzi)
    przeszłoby przez CI niezauważone.

    Dowód jest mocny, bo `<select id_zrodlo>` startuje BEZ opcji: jedyną drogą,
    żeby opcja o właściwym PK w ogóle powstała, jest odpowiedź AJAX-a. Sama
    logika filtrowania queryset-u `ZrodloAutocomplete` ma osobne, tańsze testy
    w `src/bpp/tests/test_autocomplete/` — tutaj sprawdzamy warstwę przeglądarki.
    """
    szukane = any_zrodlo(nazwa="Kwartalnik Ortopedyczny", skrot="Kwart. Ortop.")
    # Wabik: w bazie jest więcej niż jedno źródło, więc trafienie we właściwe
    # PK nie może być dziełem przypadku „jedyny wiersz w tabeli".
    any_zrodlo(nazwa="Rocznik Kardiologiczny", skrot="Rocz. Kardiol.")

    url = reverse("admin:bpp_wydawnictwo_ciagle_add")
    admin_page.goto(channels_live_server.url + url)
    admin_page.wait_for_selector("#id_zrodlo", state="attached")

    select_select2_autocomplete(
        admin_page,
        "id_zrodlo",
        "Kwartalnik Ortopedyczny",
        wait_for_new_value=True,
        timeout=30000,
    )

    assert admin_page.locator("#id_zrodlo").input_value() == str(szukane.pk)


@pytest.mark.django_db(transaction=True)
def test_upload_punkty(admin_page: Page, channels_live_server):
    """Test uploading points to source scoring data."""
    zrodlo = any_zrodlo(nazwa="WTF LOL")

    url = reverse("admin:bpp_wydawnictwo_ciagle_add")
    admin_page.goto(channels_live_server.url + url)

    set_select2_value(
        admin_page,
        "id_zrodlo",
        zrodlo.pk,
        label=zrodlo.nazwa,
        timeout=30000,
    )

    rok = admin_page.locator("#id_rok")
    rok.scroll_into_view_if_needed()
    admin_page.fill("#id_rok", str(CURRENT_YEAR))

    przejdz_do_zakladki(admin_page, "punktacja-i-ewaluacja")
    impact_factor = admin_page.locator("#id_impact_factor")
    impact_factor.scroll_into_view_if_needed()
    admin_page.fill("#id_impact_factor", "1")

    elem = admin_page.locator("#id_dodaj_punktacje_do_zrodla_button")
    elem.scroll_into_view_if_needed()
    elem.click()

    # Wait for Punktacja_Zrodla to be created (button does an AJAX POST)
    _wait_until(lambda: Punktacja_Zrodla.objects.count() == 1)
    assert Punktacja_Zrodla.objects.count() == 1
    assert Punktacja_Zrodla.objects.all()[0].impact_factor == 1

    admin_page.fill("#id_impact_factor", "2")

    # Setup dialog handler for the alert
    dialog_messages = []

    def handle_dialog(dialog):
        dialog_messages.append(dialog.message)
        dialog.accept()

    admin_page.on("dialog", handle_dialog)

    admin_page.click("#id_dodaj_punktacje_do_zrodla_button")

    # Wait for dialog to appear (pump Playwright event loop)
    _wait_until(lambda: len(dialog_messages) > 0, page=admin_page)
    assert len(dialog_messages) > 0
    assert "Punktacja dla tego roku już istnieje" in dialog_messages[0]

    # Wait for the punktacja to be updated (re-fetch each iteration to bypass
    # the ORM-level cache)
    _wait_until(lambda: Punktacja_Zrodla.objects.all()[0].impact_factor == 2)
    assert Punktacja_Zrodla.objects.all()[0].impact_factor == 2

    admin_page.evaluate("window.onbeforeunload = function(e) {};")


@pytest.mark.django_db(transaction=True)
def test_admin_uzupelnij_punkty(admin_page: Page, channels_live_server):
    """Test automatic points population from source scoring data."""
    from bpp.tests.util import any_ciagle, any_zrodlo

    z = any_zrodlo(nazwa="WTF LOL")

    kw = dict(zrodlo=z)
    f = Punktacja_Zrodla.objects.create
    f(impact_factor=10.1, punkty_kbn=10.2, rok=CURRENT_YEAR, **kw)
    f(impact_factor=11.1, punkty_kbn=11.2, rok=CURRENT_YEAR + 1, **kw)

    c = any_ciagle(zrodlo=z, impact_factor=5, punkty_kbn=5)

    url = reverse("admin:bpp_wydawnictwo_ciagle_change", args=(c.pk,))
    admin_page.goto(channels_live_server.url + url)
    admin_page.wait_for_load_state("domcontentloaded")

    # Wait for fields to be visible
    admin_page.wait_for_selector("#id_rok", state="visible")

    # Verify initial values
    assert admin_page.locator("#id_rok").input_value() == str(CURRENT_YEAR)

    przejdz_do_zakladki(admin_page, "punktacja-i-ewaluacja")
    admin_page.wait_for_selector("#id_punkty_kbn", state="visible")
    assert admin_page.locator("#id_punkty_kbn").input_value() == "5.00"

    # Click button to auto-fill points
    button = admin_page.locator("#id_wypelnij_pola_punktacji_button")
    button.click()

    # Wait for punkty_kbn to be updated (this proves the AJAX call completed)
    admin_page.wait_for_function(
        "() => document.getElementById('id_punkty_kbn').value === '10.20'",
        timeout=10000,
    )

    # Now verify the button text changed to "Wypełniona!"
    # Note: The button may not always update immediately, so we use a longer timeout
    admin_page.wait_for_function(
        "() => document.getElementById('id_wypelnij_pola_punktacji_button').value === 'Wypełniona!'",
        timeout=15000,
    )

    # Trigger change event on rok field
    admin_page.evaluate("django.jQuery('#id_rok').trigger('change')")

    # Wait for button to reset
    admin_page.wait_for_function(
        "() => document.getElementById('id_wypelnij_pola_punktacji_button').value === 'Wypełnij pola punktacji'",
        timeout=10000,
    )

    # Change year to CURRENT_YEAR + 1
    przejdz_do_zakladki(admin_page, "opis")
    admin_page.fill("#id_rok", str(CURRENT_YEAR + 1))

    # Click button again
    przejdz_do_zakladki(admin_page, "punktacja-i-ewaluacja")
    button.click()

    # Wait for punkty_kbn to update to 11.20
    admin_page.wait_for_function(
        "() => document.getElementById('id_punkty_kbn').value === '11.20'",
        timeout=10000,
    )

    # Verify button shows "Wypełniona!"
    assert button.input_value() == "Wypełniona!"

    # Clear zrodlo selection
    admin_page.evaluate(
        """
        django.jQuery('#id_zrodlo').val(null).trigger('change');
    """
    )

    # Wait for button to reset
    admin_page.wait_for_function(
        "() => document.getElementById('id_wypelnij_pola_punktacji_button').value === 'Wypełnij pola punktacji'",
        timeout=10000,
    )

    admin_page.evaluate("window.onbeforeunload = function(e) {};")


@pytest.fixture
def autorform_autor_i_jednostka(db):
    """Create an author with a unit for autorform tests."""
    with transaction.atomic():
        a = any_autor(nazwisko="KOWALSKI", imiona="Jan Sebastian")
        j = any_jednostka(nazwa="WTF LOL")
        j.dodaj_autora(a)
    return a, j


@pytest.mark.django_db(transaction=True)
def test_autorform_uzupelnianie_jednostki(
    admin_page: Page, channels_live_server, autorform_autor_i_jednostka
):
    """Test automatic unit population when selecting an author."""
    url = reverse("admin:bpp_wydawnictwo_ciagle_add")
    admin_page.goto(channels_live_server.url + url)
    admin_page.wait_for_load_state("domcontentloaded")

    # Disable onbeforeunload handler early
    admin_page.evaluate("window.onbeforeunload = function(e) {};")

    # Click the "add author" button (grp-add-handler)
    przejdz_do_zakladki(admin_page, "autorzy")
    admin_page.locator(".grp-add-handler").first.click()

    # Wait for the autor field to appear
    admin_page.wait_for_selector("#id_autorzy_set-0-autor", state="visible")

    autor, jednostka = autorform_autor_i_jednostka
    set_select2_value(
        admin_page,
        "id_autorzy_set-0-autor",
        autor.pk,
        label=str(autor),
        timeout=30000,
    )

    # Wait for jednostka field to be auto-populated
    admin_page.wait_for_function(
        f"() => document.getElementById('id_autorzy_set-0-jednostka').value === "
        f"'{jednostka.pk}'",
        timeout=10000,
    )


@pytest.mark.django_db(transaction=True)
def test_autorform_kasowanie_autora(
    admin_page: Page, channels_live_server, autorform_autor_i_jednostka
):
    """Test that clearing author also clears unit selection."""
    url = reverse("admin:bpp_wydawnictwo_ciagle_add")
    admin_page.goto(channels_live_server.url + url)
    admin_page.wait_for_load_state("domcontentloaded")

    # Disable onbeforeunload handler early
    admin_page.evaluate("window.onbeforeunload = function(e) {};")

    # Click the "add author" button (grp-add-handler)
    przejdz_do_zakladki(admin_page, "autorzy")
    admin_page.locator(".grp-add-handler").first.click()

    # Wait for the autor field to appear
    admin_page.wait_for_selector("#id_autorzy_set-0-autor", state="visible")

    autor, jednostka = autorform_autor_i_jednostka
    set_select2_value(
        admin_page,
        "id_autorzy_set-0-autor",
        autor.pk,
        label=str(autor),
        timeout=30000,
    )

    # Wait for jednostka field to be auto-populated
    admin_page.wait_for_function(
        f"() => document.getElementById('id_autorzy_set-0-jednostka').value === "
        f"'{jednostka.pk}'",
        timeout=10000,
    )

    # Clear the autor selection using select2 clear
    admin_page.evaluate(
        "django.jQuery('#id_autorzy_set-0-autor').val(null).trigger('change');"
    )

    # Wait for jednostka field to be cleared (value should contain newline or be empty)
    admin_page.wait_for_function(
        """() => {
            const jed = document.getElementById('id_autorzy_set-0-jednostka');
            return jed.value === '' || jed.value.indexOf('\\n') !== -1;
        }""",
        timeout=10000,
    )
