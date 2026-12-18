"""„Zgłoś publikację”: plik PDF wypełnia krok „Dane” i krok „Autorzy”,
a zalogowany zaczyna zgłoszenie od pliku PDF (ekran „Sprawdź dane”).

Serwer Daphne działa w osobnym procesie, więc ``settings``/``patch`` z procesu
testowego go nie dotyczą — GROBID włącza i podstawia callback
``setup_grobid_daphne`` (wzorzec z ``test_zglos_captcha_gating.py``).
"""

import os
import re
import shutil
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


def _zrzut(page, nazwa, cala_strona=False):
    """Zrzut formularza (albo całej strony) w trybie jasnym i ciemnym."""
    if not KATALOG_ZRZUTOW:
        return

    def zrob(sciezka):
        if cala_strona:
            page.screenshot(path=sciezka, full_page=True)
        else:
            page.locator("#form-container").screenshot(path=sciezka)

    zrob(os.path.join(KATALOG_ZRZUTOW, nazwa))
    page.evaluate("document.documentElement.dataset.trybKolorow = 'ciemny'")
    page.wait_for_timeout(600)  # przejścia CSS (transition) kolorów
    zrob(os.path.join(KATALOG_ZRZUTOW, nazwa.replace(".png", "-ciemny.png")))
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

    # Bez pliku na start („Nie mam pliku PDF”) — plik wskazany w kroku „Dane”.
    page.goto(
        grobid_live_server.url
        + reverse("zglos_publikacje:nowe_zgloszenie")
        + "?bez_pdf=1"
    )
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

    # Bez pliku na start („Nie mam pliku PDF”) — plik wskazany w kroku „Dane”.
    page.goto(
        grobid_live_server.url
        + reverse("zglos_publikacje:nowe_zgloszenie")
        + "?bez_pdf=1"
    )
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


# --- Zgłoszenie zaczęte od pliku PDF -------------------------------------------


@pytest.fixture
def autor_uczelni(autor_jan_kowalski, jednostka):
    """Kowalski z pliku jest autorem uczelni (z jednostką) w bazie."""
    Autor_Jednostka.objects.get_or_create(autor=autor_jan_kowalski, jednostka=jednostka)
    autor_jan_kowalski.aktualna_jednostka = jednostka
    autor_jan_kowalski.save()
    return autor_jan_kowalski


def _plik(tmp_path, nazwa):
    """Kopia przykładowego PDF pod nazwą, po której atrapa GROBID-a
    (``_grobid_daphne_setup``) wybiera odpowiedź."""
    sciezka = tmp_path / nazwa
    shutil.copy(PDF, sciezka)
    return str(sciezka)


def _start_z_pdf(page, live_server, plik):
    page.goto(live_server.url + reverse("zglos_publikacje:nowe_zgloszenie"))
    page.evaluate("if(window.Cookielaw) Cookielaw.accept()")
    expect(page.locator("#zglos-pdf-start h3")).to_have_text("Masz plik PDF pracy?")
    expect(page.locator("#zglos-bez-pdf")).to_contain_text(
        "Nie mam pliku PDF — wypełnię ręcznie"
    )
    _zrzut(page, "ekran-pdf-start.png", cala_strona=True)
    page.set_input_files("#zglos-pdf-wybierz", plik)
    expect(page.locator("#form-container h3")).to_contain_text(
        "Sprawdź dane odczytane z pliku", timeout=15000
    )


def _wyslij_do_konca(page):
    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")
    if page.locator("[name='4-opl_pub_cost_free']").count():
        page.select_option("[name='4-opl_pub_cost_free']", "true")
        page.click("#id-wizard-submit")
        page.wait_for_load_state("domcontentloaded")
    expect(page.locator("h1")).to_contain_text("Dziękujemy", timeout=10000)


def test_zgloszenie_od_pdf_z_doi(
    grobid_live_server,
    preauth_page: Page,
    normal_django_user,
    uczelnia,
    autor_uczelni,
    typy_odpowiedzialnosci,
    tmp_path,
):
    """PDF z DOI: CrossRef podaje typ (artykuł) i licencję CC (otwarty
    dostęp) — oba zaznaczone na ekranie „Sprawdź dane”, zgłaszający je
    potwierdza i wysyła zgłoszenie z plikiem jako załącznikiem."""
    normal_django_user.email = "autor@example.com"
    normal_django_user.save()
    page = preauth_page

    _start_z_pdf(page, grobid_live_server, _plik(tmp_path, "artykul-z-doi.pdf"))

    expect(page.locator(".tile-card[data-value='ARTYKUL']")).to_have_class(
        re.compile("selected")
    )
    expect(page.locator(".tile-card[data-value='OTWARTY']")).to_have_class(
        re.compile("selected")
    )
    expect(page.locator(".tile-card.selected")).to_have_count(2)
    expect(page.locator("#zglos-rodzaj-podpowiedz")).to_contain_text(
        "typ pracy w CrossRef: journal-article"
    )
    expect(page.locator("#zglos-forma-podpowiedz")).to_contain_text(
        "licencja Creative Commons"
    )
    expect(page.locator("#zglos-z-pdf-doi")).to_contain_text("10.1234/zglos.pdf.z.doi")
    expect(page.locator("#zglos-z-pdf-dane")).to_contain_text(
        "rozpoznani w bazie BPP: " + str(autor_uczelni)
    )
    _zrzut(page, "ekran-sprawdz-dane-z-doi.png", cala_strona=True)

    # Rodzaj da się zmienić — i wrócić do rozpoznanego.
    page.click(".tile-card[data-value='MONOGRAFIA']")
    expect(page.locator(".tile-card[data-value='ARTYKUL']")).not_to_have_class(
        re.compile("selected")
    )
    page.click(".tile-card[data-value='ARTYKUL']")

    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")
    # Od razu krok „Dane” (forma dostępu wybrana na poprzednim ekranie).
    # „main”: panel ułatwień dostępu na pasku menu też ma legendy (ukryte).
    expect(page.locator("main legend")).to_contain_text("Krok 2 z")
    assert page.input_value("[name='2-tytul_oryginalny']") == (
        "Zastosowanie metod uczenia maszynowego w bibliometrii"
    )
    assert page.input_value("[name='2-rok']") == "2023"
    assert page.input_value("[name='2-strona_www']") == (
        "https://doi.org/10.1234/zglos.pdf.z.doi"
    )
    expect(page.locator("#zglos-pdf-dane-z-pliku")).to_contain_text(
        "Plik „artykul-z-doi.pdf” jest dołączony do zgłoszenia."
    )
    _zrzut(page, "krok-dane-z-pdf.png", cala_strona=True)

    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")
    expect(page.locator("#lista-autorow > .wiersz-autora")).to_have_count(3)
    _wyslij_do_konca(page)

    zgloszenie = Zgloszenie_Publikacji.objects.get()
    assert zgloszenie.rodzaj_zglaszanej_publikacji == (
        Zgloszenie_Publikacji.Rodzaje.ARTYKUL
    )
    assert zgloszenie.forma_dostepu == Zgloszenie_Publikacji.FormyDostepu.OTWARTY
    assert [z.oryginalna_nazwa_pliku for z in zgloszenie.zalaczniki.all()] == [
        "artykul-z-doi.pdf"
    ]


def test_zgloszenie_od_pdf_bez_doi_wybor_kafelkiem(
    grobid_live_server,
    preauth_page: Page,
    normal_django_user,
    uczelnia,
    autor_uczelni,
    typy_odpowiedzialnosci,
    tmp_path,
):
    """PDF bez DOI (i bez czasopisma/ISBN): nic nie jest zaznaczone,
    zgłaszający wybiera rodzaj i formę dostępu kafelkami; tytuł i rok
    z pliku są już wpisane w kroku „Dane”."""
    normal_django_user.email = "autor@example.com"
    normal_django_user.save()
    page = preauth_page

    _start_z_pdf(page, grobid_live_server, _plik(tmp_path, "praca-bez-doi.pdf"))

    expect(page.locator(".tile-card.selected")).to_have_count(0)
    expect(page.locator("#zglos-rodzaj-podpowiedz")).to_contain_text(
        "Nie udało się rozpoznać rodzaju publikacji"
    )
    expect(page.locator("#zglos-z-pdf-doi")).to_contain_text("nie znaleziono")
    _zrzut(page, "ekran-sprawdz-dane-bez-doi.png", cala_strona=True)

    # Bez wyboru — komunikaty przy obu grupach kafelków.
    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")
    expect(page.locator("#form-container")).to_contain_text(
        "Wybierz rodzaj publikacji."
    )
    expect(page.locator("#form-container")).to_contain_text("Wybierz formę dostępu.")

    page.click(".tile-card[data-value='POZOSTALE']")
    page.click(".tile-card[data-value='OGRANICZONY']")
    expect(page.locator(".tile-card.selected")).to_have_count(2)
    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")

    assert page.input_value("[name='2-tytul_oryginalny']") == "Praca bez numeru DOI"
    assert page.input_value("[name='2-rok']") == "2023"
    # „Poprzedni krok” wraca do ekranu „Sprawdź dane” z zachowanym wyborem.
    page.click("button[name='wizard_goto_step']")
    page.wait_for_load_state("domcontentloaded")
    expect(page.locator(".tile-card[data-value='POZOSTALE']")).to_have_class(
        re.compile("selected")
    )
    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")

    # Dostęp ograniczony nie wymaga drugiego pliku — PDF już jest dołączony.
    page.click("#id-wizard-submit")
    page.wait_for_load_state("domcontentloaded")
    expect(page.locator("#lista-autorow > .wiersz-autora")).to_have_count(3)
    _wyslij_do_konca(page)

    zgloszenie = Zgloszenie_Publikacji.objects.get()
    assert zgloszenie.rodzaj_zglaszanej_publikacji == (
        Zgloszenie_Publikacji.Rodzaje.INNE
    )
    assert zgloszenie.forma_dostepu == Zgloszenie_Publikacji.FormyDostepu.OGRANICZONY
    assert zgloszenie.zalaczniki.count() == 1


def test_nie_mam_pliku_pdf(
    grobid_live_server, preauth_page: Page, normal_django_user, uczelnia
):
    """„Nie mam pliku PDF — wypełnię ręcznie” prowadzi do zwykłego kreatora."""
    page = preauth_page
    page.goto(grobid_live_server.url + reverse("zglos_publikacje:nowe_zgloszenie"))
    page.evaluate("if(window.Cookielaw) Cookielaw.accept()")
    page.click("#zglos-bez-pdf")
    page.wait_for_load_state("domcontentloaded")

    expect(page.locator("#form-container h3")).to_contain_text(
        "Wybierz rodzaj publikacji"
    )
    page.click(".tile-card[data-value='ARTYKUL']")
    page.wait_for_load_state("domcontentloaded")
    expect(page.locator("#form-container h3")).to_contain_text("Wybierz formę dostępu")


# --- Postęp wysyłania pliku i stan „analizuję” (pdf_postep.js) -----------------

#: Zapisuje kolejne stany kontenera postępu: wartości paska (aria-valuenow,
#: „nieokreslony” bez wartości) i tekst. Pasek bywa widoczny ułamek sekundy
#: (mały plik, lokalny serwer), więc sprawdzamy historię, nie chwilę.
_OBSERWUJ_POSTEP = """
document.addEventListener("DOMContentLoaded", () => {
    window.__postep = [];
    const kontener = document.querySelector("%s");
    if (!kontener) return;
    new MutationObserver(() => {
        const pasek = kontener.querySelector("[role=progressbar]");
        if (pasek) {
            window.__postep.push(
                "pasek:" + (pasek.getAttribute("aria-valuenow") || "nieokreslony")
            );
        }
        window.__postep.push("tekst:" + kontener.textContent);
    }).observe(kontener, {
        childList: true, subtree: true, attributes: true, characterData: true,
    });
});
"""


def _obserwuj_postep(page, selektor):
    """Obserwator stanu postępu — jako init script, bo zgoda na cookies
    przeładowuje stronę."""
    page.add_init_script(_OBSERWUJ_POSTEP % selektor)


def _sprawdz_historie_postepu(page, nazwa):
    stany = page.evaluate("window.__postep")
    assert "tekst:Wysyłam plik „" + nazwa + "”… " in stany, stany
    assert "pasek:100" in stany, stany


def test_pdf_start_pokazuje_postep_i_analize(
    grobid_live_server,
    preauth_page: Page,
    normal_django_user,
    uczelnia,
    autor_uczelni,
    typy_odpowiedzialnosci,
    tmp_path,
):
    """Ekran „Masz plik PDF pracy?”: pasek wysyłania z procentem, potem
    „Plik wysłany — analizuję…” aż do odpowiedzi; dalej „Sprawdź dane”."""
    normal_django_user.email = "autor@example.com"
    normal_django_user.save()
    page = preauth_page
    _obserwuj_postep(page, "#zglos-pdf-status")
    page.goto(grobid_live_server.url + reverse("zglos_publikacje:nowe_zgloszenie"))
    page.evaluate("if(window.Cookielaw) Cookielaw.accept()")
    expect(page.locator("#zglos-pdf-wskaz")).to_be_visible()

    page.set_input_files("#zglos-pdf-wybierz", _plik(tmp_path, "wolny-z-doi.pdf"))

    status = page.locator("#zglos-pdf-status")
    expect(status).to_contain_text(
        "Plik wysłany — analizuję dane z pliku „wolny-z-doi.pdf”…"
    )
    expect(status.locator(".zglos-pdf-kolko")).to_be_visible()
    expect(status.locator("[role=progressbar]")).to_have_count(0)
    _sprawdz_historie_postepu(page, "wolny-z-doi.pdf")

    expect(page.locator("#form-container h3")).to_contain_text(
        "Sprawdź dane odczytane z pliku", timeout=15000
    )
    expect(page.locator("#zglos-z-pdf-doi")).to_contain_text("10.1234/zglos.pdf.z.doi")


def test_krok_dane_pokazuje_postep_i_analize(
    grobid_live_server,
    preauth_page: Page,
    normal_django_user,
    uczelnia,
    typy_odpowiedzialnosci,
    tmp_path,
):
    """Krok „Dane”: ten sam pasek i stan „analizuję”, potem pola wypełnione
    danymi z pliku, a stan postępu znika."""
    normal_django_user.email = "autor@example.com"
    normal_django_user.save()
    page = preauth_page
    _obserwuj_postep(page, "#zglos-pdf-status")
    page.goto(
        grobid_live_server.url
        + reverse("zglos_publikacje:nowe_zgloszenie")
        + "?bez_pdf=1"
    )
    page.evaluate("if(window.Cookielaw) Cookielaw.accept()")
    page.click(".tile-card[data-value='ARTYKUL']")
    page.wait_for_load_state("domcontentloaded")
    page.click(".tile-card[data-value='OGRANICZONY']")
    page.wait_for_load_state("domcontentloaded")

    page.set_input_files("[name='2-pliki']", _plik(tmp_path, "wolny.pdf"))

    status = page.locator("#zglos-pdf-status")
    expect(status).to_contain_text("Plik wysłany — analizuję dane z pliku „wolny.pdf”")
    _sprawdz_historie_postepu(page, "wolny.pdf")
    assert page.input_value("[name='2-rok']") == ""

    expect(status).to_contain_text("Uzupełniono z pliku", timeout=15000)
    expect(status).not_to_contain_text("analizuję")
    expect(status.locator(".bpp-pdf-postep")).to_have_count(0)
    assert page.input_value("[name='2-rok']") == "2023"


def test_importer_pdf_pokazuje_postep_i_analize(
    grobid_live_server,
    preauth_page: Page,
    wprowadzanie_danych_user,
    uczelnia,
    tmp_path,
):
    """Importer publikacji, kafelek „Plik PDF”: pasek nad kreatorem, potem
    „analizuję…”; po odpowiedzi pasek znika, a kreator idzie dalej."""
    from importer_publikacji.providers.pdf import NAZWA

    page = preauth_page
    _obserwuj_postep(page, "#importer-pdf-postep")
    page.goto(
        grobid_live_server.url
        + reverse("importer_publikacji:index")
        + "?provider="
        + NAZWA
    )
    page.evaluate("if(window.Cookielaw) Cookielaw.accept()")
    expect(page.locator("#importer-pdf-form")).to_be_visible()
    postep = page.locator("#importer-pdf-postep")
    expect(postep).to_be_hidden()

    page.set_input_files(
        "#importer-pdf-form input[name='plik']", _plik(tmp_path, "wolny-importer.pdf")
    )
    page.click("#importer-pdf-form button[type=submit]")

    expect(postep).to_contain_text(
        "Plik wysłany — analizuję dane z pliku „wolny-importer.pdf”"
    )
    expect(page.locator("#wizard-kolko")).to_be_hidden()
    _sprawdz_historie_postepu(page, "wolny-importer.pdf")

    expect(postep).to_be_hidden(timeout=15000)
    expect(page.locator("#importer-wizard h4")).to_contain_text(
        "Sprawdź w innych źródłach", timeout=15000
    )


def test_importer_pdf_upuszczony_pokazuje_postep(
    grobid_live_server,
    preauth_page: Page,
    wprowadzanie_danych_user,
    uczelnia,
):
    """Importer publikacji: PDF upuszczony na stronę z kafelkami też
    pokazuje pasek i „analizuję…” (ukryty formularz #importer-pdf-drop-form)."""
    page = preauth_page
    _obserwuj_postep(page, "#importer-pdf-postep")
    page.goto(grobid_live_server.url + reverse("importer_publikacji:index"))
    page.evaluate("if(window.Cookielaw) Cookielaw.accept()")
    expect(page.locator("#importer-podpowiedz-pdf")).to_be_visible()

    with open(PDF, "rb") as f:
        bajty = list(f.read())
    page.evaluate(
        """(bajty) => {
            const dt = new DataTransfer();
            dt.items.add(new File([new Uint8Array(bajty)], "wolny-upuszczony.pdf",
                                  {type: "application/pdf"}));
            window.dispatchEvent(new DragEvent("drop", {
                dataTransfer: dt, bubbles: true, cancelable: true,
            }));
        }""",
        bajty,
    )

    postep = page.locator("#importer-pdf-postep")
    expect(postep).to_contain_text(
        "Plik wysłany — analizuję dane z pliku „wolny-upuszczony.pdf”"
    )
    _sprawdz_historie_postepu(page, "wolny-upuszczony.pdf")
    expect(postep).to_be_hidden(timeout=15000)
    expect(page.locator("#importer-wizard h4")).to_contain_text(
        "Sprawdź w innych źródłach", timeout=15000
    )
