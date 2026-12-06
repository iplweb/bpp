"""„Zgłoś publikację”: plik PDF wypełnia krok „Dane” i krok „Autorzy”.

Serwer Daphne działa w osobnym procesie, więc ``settings``/``patch`` z procesu
testowego go nie dotyczą — GROBID włącza i podstawia callback
``setup_grobid_daphne`` (wzorzec z ``test_zglos_captcha_gating.py``).
"""

import os
from functools import partial

import pytest
from django.urls import reverse
from playwright.sync_api import Page, expect

from bpp.models import Autor_Jednostka
from integration_tests._grobid_daphne_setup import setup_grobid_daphne

PDF = os.path.join(
    os.path.dirname(__file__), "..", "zglos_publikacje", "tests", "example.pdf"
)


@pytest.fixture
def grobid_live_server(transactional_db):
    """Per-test Daphne z GROBID-em — kopia ``captcha_live_server``
    (``test_zglos_captcha_gating.py``) z innym callbackiem ``setup``."""
    from channels.testing.live import make_application
    from daphne.testing import DaphneProcess
    from django.contrib.staticfiles.handlers import ASGIStaticFilesHandler
    from django.test.utils import modify_settings

    from channels_live_server import _ChannelsLiveServer

    host = "localhost"
    modified_settings = modify_settings(ALLOWED_HOSTS={"append": host})
    modified_settings.enable()

    get_application = partial(make_application, static_wrapper=ASGIStaticFilesHandler)
    server_process = DaphneProcess(host, get_application, setup=setup_grobid_daphne)
    server_process.start()
    while not server_process.ready.wait(timeout=1):
        if not server_process.is_alive():
            raise RuntimeError("Server stopped")

    try:
        yield _ChannelsLiveServer(host, server_process.port.value)
    finally:
        server_process.terminate()
        server_process.join()
        modified_settings.disable()


def test_pdf_uzupelnia_dane_i_autorow(
    grobid_live_server,
    preauth_page: Page,
    normal_django_user,
    uczelnia,
    autor_jan_kowalski,
    jednostka,
):
    # Odczyt PDF jest tylko dla zalogowanych; zalogowanemu kreator bierze
    # e-mail z konta (pole jest wtedy nieedytowalne).
    normal_django_user.email = "autor@example.com"
    normal_django_user.save()
    page = preauth_page
    Autor_Jednostka.objects.get_or_create(autor=autor_jan_kowalski, jednostka=jednostka)
    autor_jan_kowalski.aktualna_jednostka = jednostka
    autor_jan_kowalski.save()

    page.goto(grobid_live_server.url + reverse("zglos_publikacje:nowe_zgloszenie"))
    page.evaluate("if(window.Cookielaw) Cookielaw.accept()")
    page.click(".tile-card[data-value='ARTYKUL']")
    page.wait_for_load_state("domcontentloaded")
    page.click(".tile-card[data-value='OGRANICZONY']")
    page.wait_for_load_state("domcontentloaded")

    # Tytuł wpisany przez zgłaszającego zostaje — PDF wypełnia puste pola.
    page.fill("[name='2-tytul_oryginalny']", "Mój tytuł")
    page.set_input_files("[name='2-pliki']", os.path.abspath(PDF))

    status = page.locator("#zglos-pdf-status")
    expect(status).to_contain_text("Autorzy z uczelni rozpoznani w pliku")
    expect(status).to_contain_text(str(autor_jan_kowalski))
    expect(status).to_contain_text("Pola wypełnione wcześniej")
    assert page.input_value("[name='2-tytul_oryginalny']") == "Mój tytuł"
    assert page.input_value("[name='2-rok']") == "2023"
    assert (
        page.input_value("[name='2-strona_www']")
        == "https://doi.org/10.1234/test.2023.001"
    )

    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")

    # Krok „Autorzy”: rozpoznany autor uczelni już wpisany, z jednostką.
    expect(page.locator("#id_3-0-autor")).to_have_value(str(autor_jan_kowalski.pk))
    expect(page.locator("#id_3-0-jednostka")).to_have_value(str(jednostka.pk))


def test_przycisk_wskaz_plik_pdf_przy_otwartym_dostepie(
    grobid_live_server, preauth_page: Page, normal_django_user, uczelnia
):
    """Plik wskazany przyciskiem „Wskaż plik PDF” wypełnia dane i — także
    przy otwartym dostępie — dołącza się do zgłoszenia jako oryginał."""
    normal_django_user.email = "autor@example.com"
    normal_django_user.save()
    page = preauth_page

    page.goto(grobid_live_server.url + reverse("zglos_publikacje:nowe_zgloszenie"))
    page.evaluate("if(window.Cookielaw) Cookielaw.accept()")
    page.click(".tile-card[data-value='ARTYKUL']")
    page.wait_for_load_state("domcontentloaded")
    page.click(".tile-card[data-value='OTWARTY']")
    page.wait_for_load_state("domcontentloaded")

    with page.expect_file_chooser() as wybor:
        page.click("#zglos-pdf-wskaz")
    wybor.value.set_files(os.path.abspath(PDF))

    status = page.locator("#zglos-pdf-status")
    expect(status).to_contain_text("Uzupełniono z pliku")
    expect(status).to_contain_text("Plik dołączono do zgłoszenia")
    assert page.input_value("[name='2-rok']") == "2023"
    assert page.evaluate(
        "document.querySelector(\"[name='2-pliki']\").files[0].name"
    ) == os.path.basename(PDF)
