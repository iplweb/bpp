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
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Autor, Autor_Jednostka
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
    page.wait_for_timeout(600)  # przejścia CSS (transition) kolorów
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
    expect(page.locator(".usun-autora")).to_have_count(0)
    expect(page.locator("#dodaj-autora-z-bazy")).to_contain_text(
        "Dodaj autora z bazy BPP"
    )
    expect(page.locator("#dodaj-autora-spoza-bazy")).to_have_count(0)
    expect(page.locator("#brak-autora-uczelni-z-pdf")).to_have_count(0)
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


def test_pdf_bez_autora_uczelni_dodaj_autora_z_bazy(
    grobid_live_server,
    preauth_page: Page,
    normal_django_user,
    uczelnia,
    jednostka,
    typy_odpowiedzialnosci,
):
    """PDF bez autora uczelni rozpoznanego w bazie: lista z pliku zostaje,
    zgłaszający dopisuje pod nią autora z bazy BPP i wysyła zgłoszenie.
    Po drodze sprawdza „To autor z uczelni — wskaż w bazie” i cofnięcie."""
    from django_bpp.playwright_util import set_select2_value

    normal_django_user.email = "autor@example.com"
    normal_django_user.save()
    page = preauth_page
    # Autor uczelni, którego nie ma w pliku (Kowalskiego z pliku nie ma w BPP).
    autor = baker.make(Autor, imiona="Zofia", nazwisko="Uczelniana")
    Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    autor.aktualna_jednostka = jednostka
    autor.save()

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

    wiersze = page.locator("#lista-autorow > .wiersz-autora:visible")
    expect(wiersze).to_have_count(3)
    expect(page.locator("#brak-autora-uczelni-z-pdf")).to_contain_text(
        "Dodaj co najmniej jednego autora z uczelni (z bazy BPP)."
    )
    _zrzut(page, "krok-autorzy-pdf-bez-autora-uczelni.png")

    # „To autor z uczelni — wskaż w bazie” i cofnięcie przy osobie z pliku.
    nowak = wiersze.nth(1)
    nowak.locator(".przelacz-na-bpp").click()
    expect(nowak.locator(".autor-plakietka--bpp")).to_be_visible()
    expect(page.locator("#div_id_3-1-autor")).to_be_visible()
    page.keyboard.press("Escape")
    nowak.locator(".przelacz-na-spoza-bpp").click()
    expect(nowak.locator(".autor-plakietka--spoza")).to_be_visible()
    expect(page.locator("#div_id_3-1-autor")).to_be_hidden()

    # Dopisany autor z bazy BPP (na końcu listy) — da się go usunąć.
    page.click("#dodaj-autora-z-bazy")
    expect(wiersze).to_have_count(4)
    page.keyboard.press("Escape")
    wiersze.nth(3).locator(".usun-autora").click()
    expect(wiersze).to_have_count(3)
    page.click("#dodaj-autora-z-bazy")
    expect(wiersze).to_have_count(4)
    page.keyboard.press("Escape")
    expect(wiersze.nth(3).locator(".autor-plakietka--bpp")).to_be_visible()
    expect(wiersze.nth(3).locator(".przelacz-na-spoza-bpp")).to_have_count(0)
    set_select2_value(page, "id_3-4-autor", autor.pk, label=str(autor))
    set_select2_value(page, "id_3-4-jednostka", jednostka.pk, label=str(jednostka))
    _zrzut(page, "krok-autorzy-pdf-dopisany-autor.png")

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
        (None, "Jan Maria Kowalski"),
        (None, "Anna Nowak"),
        (None, "Piotr Wiśniewski"),
        (autor.pk, str(autor)),
    ]
