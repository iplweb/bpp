"""FD 745: importer publikacji po angielsku — strona startowa, lista sesji,
paczki, krok pobrania danych i status zadania.

Wersja polska ma zostać bez zmian. Komunikaty zapisywane po polsku (błąd
na sesji, etykieta postępu w meta zadania Celery, wynik sprawdzenia w PBN)
tłumaczą się dopiero przy wyświetlaniu.
"""

from unittest.mock import MagicMock, patch

import pytest
import requests
from django.conf import settings
from django.urls import reverse
from django.utils import translation
from model_bakery import baker

from importer_publikacji.bledy_polaczenia import komunikat_bledu_polaczenia
from importer_publikacji.models import (
    ImportSession,
    MultipleWorksImport,
    MultipleWorksImportEntry,
)
from importer_publikacji.progress import (
    BLAD_HTTP_STATUS,
    przetlumacz_komunikat,
    przetlumacz_postep,
    user_safe_message,
)
from importer_publikacji.wiele_doi import KOMUNIKAT_NIEROZPOZNANE_DOI


def _pobierz(client, url, jezyk, **extra):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url, **extra)
    assert odpowiedz.status_code == 200, url
    return odpowiedz.content.decode("utf-8")


def _sprawdz(tresc, sa, nie_ma):
    for tekst in sa:
        assert tekst in tresc, tekst
    for tekst in nie_ma:
        assert tekst not in tresc, tekst


def _sesja(user, status, **kwargs):
    return ImportSession.objects.create(
        created_by=user,
        provider_name="CrossRef",
        identifier=kwargs.pop("identifier", "10.1/x"),
        status=status,
        raw_data={},
        normalized_data=kwargs.pop("normalized_data", {}),
        **kwargs,
    )


POLSKIE_STARTOWEJ = (
    "Wybierz źródło danych, z którego chcesz zaimportować publikację.",
    "Wklej listę numerów DOI",
    "Importy w toku / ostatnie",
)


@pytest.mark.django_db
def test_strona_startowa_po_angielsku(importer_client, importer_user):
    _sesja(importer_user, ImportSession.Status.FETCHED, identifier="10.1/a")
    _sesja(importer_user, ImportSession.Status.VERIFIED, identifier="10.1/b")

    tresc = _pobierz(importer_client, reverse("importer_publikacji:index"), "en")

    _sprawdz(
        tresc,
        (
            "Choose the data source you want to import the publication from.",
            "Multiple DOI import",
            "You have <strong>2</strong> imports in progress.",
            "Imports in progress / recent",
            'data-blad-serwera="Server error ({status}). Check the server logs."',
        ),
        POLSKIE_STARTOWEJ + ("importy w toku", "Błąd serwera"),
    )


@pytest.mark.django_db
def test_strona_startowa_po_polsku(importer_client, importer_user):
    _sesja(importer_user, ImportSession.Status.FETCHED, identifier="10.1/a")
    _sesja(importer_user, ImportSession.Status.VERIFIED, identifier="10.1/b")

    tresc = _pobierz(importer_client, reverse("importer_publikacji:index"), "pl")

    _sprawdz(
        tresc,
        POLSKIE_STARTOWEJ
        + (
            "Masz <strong>2</strong> importy w toku.",
            "Błąd serwera ({status}). Sprawdź logi serwera.",
        ),
        ("Choose the data source", "imports in progress"),
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "liczba,tekst",
    [(1, "import w toku."), (5, "importów w toku."), (22, "importy w toku.")],
)
def test_strona_startowa_odmiana_po_polsku(
    importer_client, importer_user, liczba, tekst
):
    for i in range(liczba):
        _sesja(importer_user, ImportSession.Status.FETCHED, identifier=f"10.1/{i}")

    tresc = _pobierz(importer_client, reverse("importer_publikacji:index"), "pl")

    assert f"Masz <strong>{liczba}</strong> {tekst}" in tresc


# Nazwy w komentarzach skryptu listy (np. „Zmodyfikował”) zostają po polsku —
# sprawdzamy tekst w znacznikach.
POLSKIE_LISTY_SESJI = (
    "<h5>Sesje importu</h5>",
    ">Zmodyfikował</th>",
    ">DOI / Identyfikator</th>",
    "pobieranie danych",
    # Plik języka DataTables tylko w wersji polskiej.
    "bpp/js/Polish.",
)


@pytest.fixture
def sesje_na_liscie(importer_user):
    _sesja(
        importer_user,
        ImportSession.Status.IMPORT_FAILED,
        identifier="10.1/blad",
        last_failed_stage="fetch",
        last_error_message=user_safe_message(RuntimeError(), task_kind="fetch"),
    )
    _sesja(
        importer_user,
        ImportSession.Status.FETCHED,
        identifier="10.1/ok",
        normalized_data={"title": "Praca testowa"},
    )


@pytest.mark.django_db
def test_lista_sesji_po_angielsku(importer_client, sesje_na_liscie):
    tresc = _pobierz(importer_client, reverse("importer_publikacji:sessions"), "en")

    _sprawdz(
        tresc,
        (
            "Import sessions",
            "Import errors only",
            "Modified by",
            "DOI / Identifier",
            "Continue",
            "stage:",
            "fetching data",
        ),
        POLSKIE_LISTY_SESJI,
    )


@pytest.mark.django_db
def test_lista_sesji_po_polsku(importer_client, sesje_na_liscie):
    tresc = _pobierz(importer_client, reverse("importer_publikacji:sessions"), "pl")

    _sprawdz(
        tresc,
        POLSKIE_LISTY_SESJI + ("Tylko błędy importu",),
        ("Import sessions", "Import errors only", "Modified by"),
    )


@pytest.mark.django_db
def test_krok_pobrania_po_angielsku(importer_client):
    url = reverse("importer_publikacji:index") + "?provider=CrossRef"

    tresc = _pobierz(importer_client, url, "en")

    _sprawdz(
        tresc,
        (
            "Enter the publication details",
            "Choose another source",
            "Import multiple DOIs at once",
            "Fetch data",
            "Other sources",
            "Classification",
        ),
        ("Podaj dane publikacji", "Wybierz inne źródło", "Inne źródła"),
    )


@pytest.mark.django_db
def test_krok_pobrania_po_polsku(importer_client):
    url = reverse("importer_publikacji:index") + "?provider=CrossRef"

    tresc = _pobierz(importer_client, url, "pl")

    _sprawdz(
        tresc,
        ("Podaj dane publikacji", "Wybierz inne źródło", "Inne źródła"),
        ("Enter the publication details", "Other sources"),
    )


@pytest.fixture
def paczka_doi(importer_user):
    batch = MultipleWorksImport.objects.create(
        created_by=importer_user, provider_name="CrossRef", raw_input="x"
    )
    MultipleWorksImportEntry.objects.create(
        parent=batch,
        order=0,
        raw_bibtex="to nie jest DOI",
        parse_error=KOMUNIKAT_NIEROZPOZNANE_DOI,
    )
    return batch


@pytest.mark.django_db
def test_paczka_doi_po_angielsku(importer_client, paczka_doi):
    url = reverse(
        "importer_publikacji:batch-detail", kwargs={"batch_id": paczka_doi.pk}
    )

    tresc = _pobierz(importer_client, url, "en")

    _sprawdz(
        tresc,
        (
            f"Multiple DOI import — batch no. {paczka_doi.pk}",
            "Items:",
            "DOI not recognised",
            "No DOI number was recognised in this line.",
            "New DOI list",
        ),
        (KOMUNIKAT_NIEROZPOZNANE_DOI, "Nie rozpoznano DOI", "Pozycji:"),
    )


@pytest.mark.django_db
def test_paczka_doi_po_polsku(importer_client, paczka_doi):
    url = reverse(
        "importer_publikacji:batch-detail", kwargs={"batch_id": paczka_doi.pk}
    )

    tresc = _pobierz(importer_client, url, "pl")

    _sprawdz(
        tresc,
        (KOMUNIKAT_NIEROZPOZNANE_DOI, "Nie rozpoznano DOI", "Pozycji:"),
        ("DOI not recognised", "Items:"),
    )


@pytest.mark.django_db
def test_formularz_wielu_doi_po_angielsku(importer_client):
    tresc = _pobierz(importer_client, reverse("importer_publikacji:wiele-doi"), "en")

    _sprawdz(
        tresc,
        ("Paste DOI numbers — one per line", "Fetch data"),
        ("Wklej numery DOI", "Pobierz dane"),
    )


@pytest.fixture
def sesja_z_bledem(importer_user):
    return _sesja(
        importer_user,
        ImportSession.Status.IMPORT_FAILED,
        last_failed_stage="fetch",
        last_error_message=BLAD_HTTP_STATUS % {"status": 503},
    )


def _url_statusu(sesja):
    return reverse("importer_publikacji:task-status", kwargs={"session_id": sesja.pk})


@pytest.mark.django_db
def test_blad_zadania_po_angielsku(importer_client, sesja_z_bledem):
    tresc = _pobierz(importer_client, _url_statusu(sesja_z_bledem), "en")

    _sprawdz(
        tresc,
        (
            "Publication import failed",
            "Provider problem: the server returned HTTP error 503.",
            "Correct and fetch again",
            "Back to the start",
        ),
        ("Problem dostawcy", "Wróć do początku", "nie powiódł się"),
    )


@pytest.mark.django_db
def test_blad_zadania_po_polsku(importer_client, sesja_z_bledem):
    tresc = _pobierz(importer_client, _url_statusu(sesja_z_bledem), "pl")

    _sprawdz(
        tresc,
        (
            "Import publikacji nie powiódł się",
            "Problem dostawcy: serwer zwrócił błąd HTTP 503.",
            "Wróć do początku",
        ),
        ("Provider problem", "Back to the start"),
    )


@pytest.mark.django_db
def test_postep_zadania_po_angielsku(importer_client, importer_user):
    sesja = _sesja(
        importer_user, ImportSession.Status.FETCHING, celery_task_id="zadanie-1"
    )
    meta = {
        "stage_code": "match_authors",
        "label": "Dopasowuję autorów (5/50)...",
        "current": 5,
        "total": 50,
        "counter_display": "5/50",
        "progress": 30,
    }
    with patch("importer_publikacji.views.task_status.AsyncResult") as wynik:
        wynik.return_value = MagicMock(info=meta)
        tresc = _pobierz(
            importer_client, _url_statusu(sesja), "en", HTTP_HX_REQUEST="true"
        )

    _sprawdz(
        tresc,
        ("Matching authors (5/50)...", "stage:", "The status refreshes every"),
        ("Dopasowuję", "etap:"),
    )


def test_przetlumacz_postep_bez_licznika_i_nieznany_etap():
    with translation.override("en"):
        assert (
            przetlumacz_postep({"stage_code": "match_authors", "label": "x"})["label"]
            == "Matching authors..."
        )
        assert przetlumacz_postep({"stage_code": "inny", "label": "Bez zmian"}) == {
            "stage_code": "inny",
            "label": "Bez zmian",
        }
        assert przetlumacz_postep(None) is None


def test_przetlumacz_komunikat():
    polaczenie = komunikat_bledu_polaczenia("CrossRef", requests.ConnectionError())
    with translation.override("en"):
        assert przetlumacz_komunikat(polaczenie) == (
            "Could not connect to CrossRef (ConnectionError). Try again later; "
            "if the problem persists, report it to the administrator."
        )
        assert przetlumacz_komunikat("Problem dostawcy: brak w bazie") == (
            "Provider problem: brak w bazie"
        )
        # Tekst spoza wzorów i pusty zostają bez zmian.
        assert przetlumacz_komunikat("Coś innego") == "Coś innego"
        assert przetlumacz_komunikat("") == ""
    with translation.override("pl"):
        assert przetlumacz_komunikat(polaczenie) == polaczenie


@pytest.mark.django_db
def test_zgloszenie_na_banerze_po_angielsku(importer_client, importer_user):
    zgloszenie = baker.make(
        "zglos_publikacje.Zgloszenie_Publikacji", tytul_oryginalny="Praca", rok=2025
    )
    sesja = _sesja(
        importer_user,
        ImportSession.Status.VERIFIED,
        zgloszenie=zgloszenie,
        normalized_data={"title": "Praca"},
    )
    url = reverse("importer_publikacji:verify", kwargs={"session_id": sesja.pk})

    tresc = _pobierz(importer_client, url, "en")

    _sprawdz(
        tresc,
        ("This import will close publication submission", "Unlink"),
        ("Ten import domknie", "Odepnij"),
    )
