"""Moduły importów pod WYMUSZANĄ ostrą polityką CSP w prawdziwym Chromium.

Kroki kreatora importu publikacji przychodzą jako fragmenty HTMX. Pod CSP
bez ``'unsafe-inline'`` skrypt inline we fragmencie się nie wykona, więc ich
kod siedzi w plikach ładowanych na stronie głównej (``kreator.js`` i inne,
``importerNaFragmencie``). Testy przechodzą kroki podmianą HTMX i sprawdzają,
że przeglądarka nie zgłosiła naruszenia, nie poleciał błąd JS, a funkcje
przeniesionych skryptów działają (filtry DataTables, modal autora, pola
zależne od rodzaju rekordu, filtry listy sesji).
"""

import re

import pytest
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

from bpp.models import Autor
from import_polon.models import ImportPlikuPolon, WierszImportuPlikuPolon
from importer_publikacji.models import ImportedAuthor, ImportSession
from integration_tests.test_csp_ostra_w_przegladarce import (
    _otworz,
    _sprawdz_brak_naruszen,
    _wymus_ostra_polityke,
)

S = ImportSession.Status


def _przejdz_zakladka(page: Page, krok: str):
    """Klik w zakładkę kroku (hx-get) i czekanie na koniec podmiany HTMX."""
    page.evaluate(
        "() => { window.bppPodmiana = new Promise(r =>"
        " document.addEventListener('htmx:afterSettle', r, {once: true})); }"
    )
    page.locator(f".importer-kroki__krok[data-krok='{krok}'] a").click()
    page.evaluate("() => window.bppPodmiana")


@pytest.fixture
def sesja_do_przegladu(transactional_db, admin_user, uczelnia, jednostka):
    autor = baker.make(
        Autor, nazwisko="Cspowski", imiona="Jan", aktualna_jednostka=jednostka
    )
    sesja = ImportSession.objects.create(
        created_by=admin_user,
        provider_name="CrossRef",
        identifier="10.1/csp",
        raw_data={},
        normalized_data={"title": "Praca CSP", "year": 2024, "authors": []},
        status=S.REVIEW,
    )
    importowany = baker.make(
        ImportedAuthor,
        session=sesja,
        order=0,
        family_name="Cspowski",
        given_name="Jan",
        match_status=ImportedAuthor.MatchStatus.MANUAL,
        matched_autor=autor,
        matched_jednostka=jednostka,
        zapisany_jako="Cspowski Jan",
    )
    return sesja, importowany


@pytest.mark.django_db(transaction=True)
def test_kreator_kroki_htmx_pod_ostra_polityka(
    channels_live_server, admin_page: Page, sesja_do_przegladu
):
    sesja, importowany = sesja_do_przegladu
    page = admin_page
    bledy = _wymus_ostra_polityke(page)

    # Pełna strona kroku „Przegląd”: filtry tabeli autorów (kroki.js).
    _otworz(
        page,
        channels_live_server.url
        + reverse("importer_publikacji:review", args=(sesja.pk,)),
    )
    expect(
        page.locator("#review-authors-table select[data-col='3'] option")
    ).to_have_count(2)

    # Podmiana HTMX na krok „Autorzy”: tabela i modal z krok_autorzy.js.
    _przejdz_zakladka(page, "authors")
    expect(page.locator("#authors-table select[data-col='5'] option")).to_have_count(2)
    page.locator(f"#author-row-{importowany.pk} .btn-edit-author").click()
    expect(page.locator("#author-edit-modal")).to_be_visible()
    expect(page.locator("#modal-author-title")).to_have_text(
        re.compile(r"^Edycja: .*Cspowski")
    )
    expect(page.locator("#modal-author-links a")).not_to_have_count(0)
    # Esc zamiast krzyżyka — krzyżyk zasłania przyklejony pasek menu.
    page.keyboard.press("Escape")
    expect(page.locator("#author-edit-modal")).to_be_hidden()

    # Drugi raz ten sam krok: bez zdublowanego wiersza filtrów i modala.
    _przejdz_zakladka(page, "review")
    _przejdz_zakladka(page, "authors")
    expect(page.locator("#authors-table thead tr.dt-column-filters")).to_have_count(1)
    expect(page.locator("#author-edit-modal")).to_have_count(1)

    # Krok „Klasyfikacja”: pola patentu ukryte, pokazują się po wyborze.
    _przejdz_zakladka(page, "klasyfikacja")
    expect(page.locator("#verify-patent-fields")).to_be_hidden()
    page.locator("input[name='rodzaj_rekordu'][value='patent']").check()
    expect(page.locator("#verify-patent-fields")).to_be_visible()
    expect(page.locator("#verify-standard-fields")).to_be_hidden()

    _sprawdz_brak_naruszen(page, bledy)


@pytest.mark.django_db(transaction=True)
def test_lista_sesji_htmx_pod_ostra_polityka(
    channels_live_server, admin_page: Page, admin_user, uczelnia
):
    for status, tytul in ((S.COMPLETED, "zakonczona"), (S.IMPORT_FAILED, "blad")):
        ImportSession.objects.create(
            created_by=admin_user,
            provider_name="CrossRef",
            identifier=f"10.1/{tytul}",
            raw_data={},
            normalized_data={"title": tytul, "doi": f"10.1/{tytul}"},
            status=status,
        )
    page = admin_page
    bledy = _wymus_ostra_polityke(page)

    # Kafelki importera, potem lista sesji jako fragment HTMX (lista_sesji.js).
    _otworz(page, channels_live_server.url + reverse("importer_publikacji:index"))
    page.locator("#import-sessions-link").click()
    wiersze = page.locator("#sessions-table tbody tr")
    expect(wiersze).to_have_count(2)
    expect(page.locator("#session-list-container .table-scroll")).to_have_count(1)

    # Szybki filtr podmienia listę; nowa lista znów dostaje obsługę.
    page.locator("#session-filter-tylko-bledy").click()
    expect(page).to_have_url(re.compile(r"status=import_failed"))
    expect(wiersze).to_have_count(1)
    expect(page.locator("#session-filter-tylko-bledy")).to_have_attribute(
        "aria-pressed", "true"
    )
    expect(page.locator("#session-list-container .table-scroll")).to_have_count(1)
    page.locator("#session-filter-tylko-bledy").click()
    expect(wiersze).to_have_count(2)

    _sprawdz_brak_naruszen(page, bledy)


@pytest.mark.django_db(transaction=True)
def test_import_pracownikow_potwierdzenie_pod_ostra_polityka(
    channels_live_server, admin_page: Page, uczelnia
):
    page = admin_page
    bledy = _wymus_ostra_polityke(page)
    _otworz(page, channels_live_server.url + reverse("import_pracownikow:new"))

    # Groźna opcja z szuflady: anulowanie pytania cofa zaznaczenie
    # (potwierdz-opcje.js).
    pytania = []

    def odpowiedz(dialog):
        pytania.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", odpowiedz)
    page.evaluate(
        "() => document.getElementById('id_przepnij_wszystkie_prace').click()"
    )
    assert pytania and "PRZEPIĘCIE WSZYSTKICH PRAC" in pytania[0]
    assert not page.locator("#id_przepnij_wszystkie_prace").is_checked()

    _sprawdz_brak_naruszen(page, bledy)


@pytest.mark.django_db(transaction=True)
def test_wyniki_importu_polon_pod_ostra_polityka(
    channels_live_server, admin_page: Page, admin_user, uczelnia
):
    """Zakładki, filtr rodzaju zmiany i lista dyscyplin wysyłana po zmianie."""
    imp = baker.make(
        ImportPlikuPolon, owner=admin_user, rok=2025, finished_successfully=True
    )
    for nr, (nazwisko, dyscyplina, rodzaj) in enumerate(
        [("Etatowy", "historia", "etat"), ("Nowacki", "filozofia", "nowy_wpis")], 1
    ):
        WierszImportuPlikuPolon.objects.create(
            parent=imp,
            nr_wiersza=nr,
            dane_z_xls={"NAZWISKO": nazwisko, "DYSCYPLINA_N": dyscyplina},
            stan=WierszImportuPlikuPolon.Stan.ZMIANA,
            zmiany=[{"rodzaj": rodzaj, "pole": "Pole", "przed": "a", "po": "b"}],
            rodzaje_zmian=[rodzaj],
        )
    page = admin_page
    bledy = _wymus_ostra_polityke(page)
    _otworz(
        page,
        channels_live_server.url
        + reverse("import_polon:importplikupolon-results", args=(imp.pk,)),
    )
    wiersze = page.locator("table.compact-table tbody tr")
    expect(wiersze).to_have_count(2)

    page.get_by_label("nowy wpis (1)").check()
    page.get_by_role("button", name="Filtruj").click()
    expect(wiersze).to_have_count(1)
    expect(wiersze).to_contain_text("Nowacki")

    page.get_by_role("link", name="Wyczyść filtry").click()
    expect(wiersze).to_have_count(2)
    page.locator("select[name=dyscyplina]").select_option("historia")
    expect(wiersze).to_have_count(1)
    expect(wiersze).to_contain_text("Etatowy")

    page.get_by_role("link", name="Do sprawdzenia (0)").click()
    expect(page.get_by_text("Żaden wiersz nie pasuje do filtrów.")).to_be_visible()
    _sprawdz_brak_naruszen(page, bledy)


@pytest.mark.django_db(transaction=True)
def test_zapis_zaznaczonych_z_api_polon_pod_ostra_polityka(
    channels_live_server, admin_page: Page, admin_user, uczelnia
):
    """Licznik przy przycisku, „Zaznacz wszystkie widoczne” i potwierdzenie."""
    imp = baker.make(
        ImportPlikuPolon,
        owner=admin_user,
        rok=2025,
        zrodlo=ImportPlikuPolon.Zrodlo.API,
        finished_successfully=True,
    )
    for nr, (nazwisko, rodzaj) in enumerate(
        [("Etatowy", "etat"), ("Nowacki", "nowy_wpis"), ("Usuwany", "usuniecie")], 1
    ):
        WierszImportuPlikuPolon.objects.create(
            parent=imp,
            nr_wiersza=nr,
            autor=baker.make(Autor, nazwisko=nazwisko, imiona="Jan"),
            dane_z_xls={"NAZWISKO": nazwisko, "IMIE": "Jan"},
            stan=WierszImportuPlikuPolon.Stan.ZMIANA,
            zmiany=[{"rodzaj": rodzaj, "pole": "Pole", "przed": "a", "po": "b"}],
            rodzaje_zmian=[rodzaj],
        )
    page = admin_page
    bledy = _wymus_ostra_polityke(page)
    _otworz(
        page,
        channels_live_server.url
        + reverse("import_polon:importplikupolon-results", args=(imp.pk,)),
    )
    zapisz = page.locator("#zapisz-zaznaczone")
    expect(zapisz).to_be_disabled()
    page.get_by_role("button", name="Zaznacz wszystkie widoczne").click()
    expect(zapisz).to_contain_text("Zapisz zaznaczone (2)")
    expect(page.get_by_label("Zapisz: Usuwany Jan")).not_to_be_checked()
    page.get_by_label("Zapisz: Etatowy Jan").uncheck()
    expect(zapisz).to_contain_text("(1)")
    zapisz.click()
    expect(
        page.get_by_role("heading", name="Zapisać zaznaczone osoby (1)?")
    ).to_be_visible()
    expect(page.locator("table")).to_contain_text("Nowacki")
    expect(page.locator("table")).not_to_contain_text("Etatowy")
    _sprawdz_brak_naruszen(page, bledy)


@pytest.mark.django_db(transaction=True)
def test_osoby_spoza_polon_pod_ostra_polityka(
    channels_live_server, admin_page: Page, admin_user, uczelnia
):
    """Przyciski działają dopiero po zaznaczeniu osoby; „zostaw bez zmian”."""
    imp = baker.make(
        ImportPlikuPolon,
        owner=admin_user,
        uczelnia=uczelnia,
        rok=2025,
        zrodlo=ImportPlikuPolon.Zrodlo.API,
        finished_successfully=True,
    )
    autor = baker.make(Autor, nazwisko="Odeszły", imiona="Jan")
    baker.make(
        "bpp.Autor_Jednostka",
        autor=autor,
        jednostka=baker.make(
            "bpp.Jednostka", uczelnia=uczelnia, skupia_pracownikow=True
        ),
    )
    baker.make("bpp.Autor_Dyscyplina", autor=autor, rok=2025)
    page = admin_page
    bledy = _wymus_ostra_polityke(page)
    _otworz(
        page,
        channels_live_server.url
        + reverse("import_polon:importplikupolon-results", args=(imp.pk,))
        + "?widok=spoza",
    )
    zostaw = page.get_by_role("button", name="Sprawdzone, zostaw bez zmian")
    expect(zostaw).to_be_disabled()
    page.get_by_label("Zaznacz: Odeszły Jan").check()
    expect(page.get_by_text("Zaznaczono osób: 1")).to_be_visible()
    page.locator("select[name=powod]").select_option("emerytura")
    zostaw.click()
    expect(page.locator("#osoby-zalatwione")).to_contain_text("Odeszły")
    _sprawdz_brak_naruszen(page, bledy)
