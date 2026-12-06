"""„Zgłoś publikację”: plik PDF wypełnia krok „Dane” i krok „Autorzy”.

Serwer Daphne działa w osobnym procesie, więc ``settings``/``patch`` z procesu
testowego go nie dotyczą — GROBID włącza i podstawia callback
``setup_grobid_daphne`` (wzorzec z ``test_zglos_captcha_gating.py``).
"""

import os
import re
from functools import partial

import pytest
from django.urls import reverse
from playwright.sync_api import Page, expect

from bpp.models import Autor_Jednostka
from integration_tests._grobid_daphne_setup import setup_grobid_daphne
from zglos_publikacje.models import Zgloszenie_Publikacji

#: Katalog na zrzuty ekranu kroku „Autorzy” (podgląd dla człowieka);
#: bez zmiennej środowiskowej zrzuty nie są robione.
KATALOG_ZRZUTOW = os.environ.get("BPP_ZRZUTY_ZGLOS_AUTORZY")


def _zrzut(page, nazwa):
    """Zrzut formularza w trybie jasnym i ciemnym."""
    if not KATALOG_ZRZUTOW:
        return
    formularz = page.locator("#form-container")
    formularz.screenshot(path=os.path.join(KATALOG_ZRZUTOW, nazwa))
    page.evaluate("document.documentElement.dataset.trybKolorow = 'ciemny'")
    formularz.screenshot(
        path=os.path.join(KATALOG_ZRZUTOW, nazwa.replace(".png", "-ciemny.png"))
    )
    page.evaluate("delete document.documentElement.dataset.trybKolorow")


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
    typy_odpowiedzialnosci,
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
    expect(status).to_contain_text("rozpoznani w bazie: " + str(autor_jan_kowalski))
    expect(status).to_contain_text("spoza bazy: Anna Nowak")
    expect(status).to_contain_text("Pola wypełnione wcześniej")
    assert page.input_value("[name='2-tytul_oryginalny']") == "Mój tytuł"
    assert page.input_value("[name='2-rok']") == "2023"
    assert (
        page.input_value("[name='2-strona_www']")
        == "https://doi.org/10.1234/test.2023.001"
    )

    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")

    # Krok „Autorzy”: cała lista z pliku, w kolejności z pliku, tylko do
    # odczytu — autor z bazy (z jednostką) i dwie osoby spoza bazy.
    wiersze = page.locator("#lista-autorow > .wiersz-autora")
    expect(wiersze).to_have_count(3)
    expect(wiersze.nth(0)).to_have_class(re.compile("wiersz-autora--bpp"))
    expect(wiersze.nth(0).locator(".autor-plakietka--bpp")).to_be_visible()
    expect(wiersze.nth(0).locator(".autor-plakietka--spoza")).to_be_hidden()
    expect(wiersze.nth(0)).to_contain_text(str(jednostka))
    expect(wiersze.nth(1)).to_have_class(re.compile("wiersz-autora--spoza"))
    expect(wiersze.nth(1).locator(".autor-plakietka--spoza")).to_be_visible()
    expect(wiersze.nth(1)).to_contain_text("Anna Nowak")
    expect(wiersze.nth(2)).to_contain_text("Piotr Wiśniewski")
    expect(wiersze.nth(2)).to_contain_text("0000-0002-1825-0097")
    # Jedyne pole do edycji: dyscyplina autora z bazy.
    expect(page.locator("#id_3-0-dyscyplina_naukowa")).to_be_attached()
    expect(page.locator("#lista-autorow input[type=text]")).to_have_count(0)
    expect(page.locator("#dodaj-autora-z-bazy")).to_have_count(0)
    expect(page.locator(".usun-autora")).to_have_count(0)
    expect(page.locator("#porzuc-liste-pdf")).to_be_visible()
    _zrzut(page, "krok-autorzy-z-pdf.png")

    # Wysłanie: zgłoszenie ma całą listę autorów w kolejności z pliku.
    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")
    if page.locator("[name='4-opl_pub_cost_free']").count():
        page.select_option("[name='4-opl_pub_cost_free']", "true")
        page.click("#id-wizard-submit")
        page.wait_for_load_state("domcontentloaded")
    expect(page.locator("h1")).to_contain_text("Dziękujemy", timeout=10000)

    zgloszenie = Zgloszenie_Publikacji.objects.get()
    assert [
        (a.autor_id, a.nazwa_autora())
        for a in zgloszenie.zgloszenie_publikacji_autor_set.all()
    ] == [
        (autor_jan_kowalski.pk, str(autor_jan_kowalski)),
        (None, "Anna Nowak"),
        (None, "Piotr Wiśniewski"),
    ]


def test_pdf_lista_od_nowa_recznie(
    grobid_live_server,
    preauth_page: Page,
    normal_django_user,
    uczelnia,
    autor_jan_kowalski,
    jednostka,
    typy_odpowiedzialnosci,
):
    """„Zacznij listę od nowa ręcznie” porzuca listę z pliku; w trybie
    ręcznym zgłaszający dodaje autorów z bazy i spoza bazy, przełącza rodzaj
    wiersza i usuwa wiersze."""
    from django_bpp.playwright_util import set_select2_value

    normal_django_user.email = "autor@example.com"
    normal_django_user.save()
    page = preauth_page
    Autor_Jednostka.objects.get_or_create(autor=autor_jan_kowalski, jednostka=jednostka)

    page.goto(grobid_live_server.url + reverse("zglos_publikacje:nowe_zgloszenie"))
    page.evaluate("if(window.Cookielaw) Cookielaw.accept()")
    page.click(".tile-card[data-value='ARTYKUL']")
    page.wait_for_load_state("domcontentloaded")
    page.click(".tile-card[data-value='OGRANICZONY']")
    page.wait_for_load_state("domcontentloaded")
    page.set_input_files("[name='2-pliki']", os.path.abspath(PDF))
    expect(page.locator("#zglos-pdf-status")).to_contain_text("spoza bazy")
    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")

    page.click("#porzuc-liste-pdf")
    page.wait_for_load_state("domcontentloaded")
    wiersze = page.locator("#lista-autorow > .wiersz-autora:visible")
    expect(wiersze).to_have_count(1)
    expect(page.locator("#dodaj-autora-z-bazy")).to_be_visible()

    # Wiersz 1: autor z bazy.
    set_select2_value(
        page, "id_3-0-autor", autor_jan_kowalski.pk, label=str(autor_jan_kowalski)
    )
    set_select2_value(page, "id_3-0-jednostka", jednostka.pk, label=str(jednostka))

    # Wiersz 2: autor spoza bazy — plakietka „spoza bazy”, bez wyszukiwarki.
    page.click("#dodaj-autora-spoza-bazy")
    expect(wiersze).to_have_count(2)
    expect(wiersze.nth(1).locator(".autor-plakietka--spoza")).to_be_visible()
    expect(page.locator("#div_id_3-1-autor")).to_be_hidden()
    page.fill("#id_3-1-imiona", "Ewa")
    page.fill("#id_3-1-nazwisko", "Ręczna")

    # Wiersz 3: dodany i usunięty — znika z numeracji i z zapisu.
    page.click("#dodaj-autora-spoza-bazy")
    page.fill("#id_3-2-nazwisko", "Usunięta")
    wiersze.nth(2).locator(".usun-autora").click()
    expect(wiersze).to_have_count(2)

    # Przełączanie rodzaju: zawsze widać tylko jeden wariant pól.
    wiersz = wiersze.nth(1)
    wiersz.locator(".przelacz-na-bpp").click()
    expect(page.locator("#div_id_3-1-autor")).to_be_visible()
    expect(page.locator("#id_3-1-nazwisko")).to_be_hidden()
    expect(wiersz.locator(".autor-plakietka--bpp")).to_be_visible()
    wiersz.locator(".przelacz-na-spoza-bpp").click()
    expect(page.locator("#id_3-1-nazwisko")).to_have_value("Ręczna")
    _zrzut(page, "krok-autorzy-recznie.png")

    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")
    if page.locator("[name='4-opl_pub_cost_free']").count():
        page.select_option("[name='4-opl_pub_cost_free']", "true")
        page.click("#id-wizard-submit")
        page.wait_for_load_state("domcontentloaded")
    expect(page.locator("h1")).to_contain_text("Dziękujemy", timeout=10000)

    zgloszenie = Zgloszenie_Publikacji.objects.get()
    assert [
        (a.autor_id, a.nazwa_autora())
        for a in zgloszenie.zgloszenie_publikacji_autor_set.all()
    ] == [
        (autor_jan_kowalski.pk, str(autor_jan_kowalski)),
        (None, "Ewa Ręczna"),
    ]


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
