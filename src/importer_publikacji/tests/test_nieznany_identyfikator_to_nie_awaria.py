"""Źródło odpowiedziało, ale nie zna identyfikatora — to nie awaria importu.

Przypadek z APOŻ (grudzień 2026): DOI ``10.37105/iboa.338`` stoi na stronie
artykułu, ale wydawca nigdy go nie zarejestrował. Importer pokazywał „Błąd
importu” i radził szukać literówki; redaktor próbował tego samego numeru
cztery razy.
"""

from unittest.mock import Mock, patch

import pytest
import requests
from django.urls import reverse

from importer_publikacji.models import ImportSession
from importer_publikacji.providers import rejestr_doi
from importer_publikacji.tasks import fetch_session_task

NIEZNANY = ImportSession.RodzajBledu.NIEZNANY


def _pobierz(importer_user, dostawca, identyfikator, agencja=None):
    sesja = ImportSession.objects.create(
        created_by=importer_user,
        provider_name=dostawca,
        identifier=identyfikator,
        raw_data={},
        normalized_data={},
        status=ImportSession.Status.FETCHING,
    )
    with (
        patch(
            "crossref_bpp.models.CrossrefAPICacheManager.api_get_by_doi",
            return_value=None,
        ),
        patch(
            "importer_publikacji.providers.crossref.agencja_doi",
            return_value=agencja,
        ),
    ):
        fetch_session_task.apply(args=[sesja.pk, importer_user.pk])
    sesja.refresh_from_db()
    return sesja


@pytest.mark.django_db
def test_doi_spoza_rejestru(importer_user):
    sesja = _pobierz(
        importer_user, "CrossRef", "10.37105/iboa.338", rejestr_doi.NIE_ISTNIEJE
    )
    assert sesja.last_error_kind == NIEZNANY
    assert sesja.last_error_message.startswith(
        "Numer DOI „10.37105/iboa.338” nie jest zarejestrowany w systemie DOI"
    )
    assert "BibTeX" in sesja.last_error_message
    assert "brakuje ostatniego znaku" not in sesja.last_error_message
    assert len(sesja.last_error_message) < 255


@pytest.mark.django_db
def test_doi_z_datacite(importer_user):
    sesja = _pobierz(importer_user, "CrossRef", "10.99999/abc", "DataCite")
    assert sesja.last_error_kind == NIEZNANY
    assert "wybierz źródło DataCite" in sesja.last_error_message


@pytest.mark.django_db
def test_doi_z_innej_agencji(importer_user):
    sesja = _pobierz(importer_user, "CrossRef", "10.1400/abc", "mEDRA")
    assert sesja.last_error_kind == NIEZNANY
    assert "mEDRA" in sesja.last_error_message
    assert "BibTeX" in sesja.last_error_message


@pytest.mark.django_db
@pytest.mark.parametrize("agencja", [None, "Crossref"])
def test_rejestr_nic_nie_wnosi_zostaje_dotychczasowy_komunikat(importer_user, agencja):
    sesja = _pobierz(importer_user, "CrossRef", "10.3846/tede.2026.2554", agencja)
    assert sesja.last_error_kind == NIEZNANY
    assert sesja.last_error_message.startswith(
        "CrossRef nie zna numeru DOI „10.3846/tede.2026.2554”"
    )
    assert "brakuje ostatniego znaku" in sesja.last_error_message


@pytest.mark.django_db
def test_brak_pracy_w_pbn_to_nieznany_identyfikator(importer_user):
    from pbn_api.exceptions import PublicationNotFound

    brak = PublicationNotFound(422, "/api/v1/publications/id/x", "was not exists!")
    with patch("importer_publikacji.providers.pbn._get_pbn_client") as klient:
        klient.return_value.get_publication_by_id.side_effect = brak
        sesja = _pobierz(importer_user, "PBN", "5e709189878c28a04737dc6f")
    assert sesja.status == ImportSession.Status.IMPORT_FAILED
    assert sesja.last_error_kind == NIEZNANY


@pytest.mark.django_db
def test_niepoprawny_identyfikator_to_nadal_zwykly_blad(importer_user):
    """Strażnik: odmowa bez pytania źródła (numer arXiv wpisany jako DOI)
    nie udaje „nie znaleziono”."""
    sesja = _pobierz(importer_user, "CrossRef", "arXiv:2401.12345")
    assert sesja.status == ImportSession.Status.IMPORT_FAILED
    assert sesja.last_error_kind == ImportSession.RodzajBledu.INNY


@pytest.mark.django_db
def test_lacze_zrodel_nie_pyta_rejestru(importer_user):
    """CrossRef jako dodatek do innego źródła (krótki limit czasu) nie
    dokłada zapytania do rejestru DOI."""
    from importer_publikacji.providers.crossref import CrossRefProvider

    dostawca = CrossRefProvider()
    dostawca.timeout = (3, 5)
    with (
        patch(
            "crossref_bpp.models.CrossrefAPICacheManager.api_get_by_doi",
            return_value=None,
        ),
        patch("importer_publikacji.providers.crossref.agencja_doi") as rejestr,
    ):
        assert dostawca.fetch("10.37105/iboa.338") is None
    rejestr.assert_not_called()


@pytest.mark.django_db
def test_strona_i_lista_nie_mowia_o_bledzie(importer_client, importer_user):
    sesja = _pobierz(
        importer_user, "CrossRef", "10.37105/iboa.338", rejestr_doi.NIE_ISTNIEJE
    )
    assert sesja.status_badge_class == "secondary"
    assert sesja.etykieta_statusu == "Nie znaleziono w źródle"

    tresc = importer_client.get(
        reverse("importer_publikacji:task-status", args=[sesja.pk])
    ).content.decode()
    assert "Źródło nie zna tego identyfikatora" in tresc
    assert "Import publikacji nie powiódł się" not in tresc
    assert "Wystąpił błąd" not in tresc
    assert "Popraw i pobierz ponownie" in tresc

    lista = importer_client.get(
        reverse("importer_publikacji:sessions")
    ).content.decode()
    assert "Nie znaleziono w źródle" in lista


@pytest.mark.django_db
def test_zwykly_blad_wyglada_jak_dotad(importer_client, importer_user):
    """Strażnik: awaria pobierania zostaje czerwonym „Błędem importu”."""
    sesja = _pobierz(importer_user, "CrossRef", "arXiv:2401.12345")
    assert sesja.status_badge_class == "alert"
    assert sesja.etykieta_statusu == "Błąd importu"
    tresc = importer_client.get(
        reverse("importer_publikacji:task-status", args=[sesja.pk])
    ).content.decode()
    assert "Import publikacji nie powiódł się" in tresc


def _odpowiedz(dane):
    resp = Mock()
    resp.json.return_value = dane
    resp.raise_for_status.return_value = None
    return resp


@pytest.mark.parametrize(
    "dane,oczekiwane",
    [
        (
            [{"DOI": "10.1234/x", "status": "DOI does not exist"}],
            rejestr_doi.NIE_ISTNIEJE,
        ),
        ([{"DOI": "10.1234/x", "RA": "DataCite"}], "DataCite"),
        ([{"DOI": "10.1234/x", "status": "Invalid DOI"}], None),
        ([], None),
        ({"cos": "innego"}, None),
        ([["lista"]], None),
    ],
)
def test_agencja_doi_czyta_odpowiedz_rejestru(dane, oczekiwane):
    with patch(
        "importer_publikacji.providers.rejestr_doi.bezpieczny_http.get",
        return_value=_odpowiedz(dane),
    ):
        assert rejestr_doi.agencja_doi("10.1234/x") == oczekiwane


def test_agencja_doi_rejestr_nie_odpowiada():
    with patch(
        "importer_publikacji.providers.rejestr_doi.bezpieczny_http.get",
        side_effect=requests.ConnectionError("brak sieci"),
    ):
        assert rejestr_doi.agencja_doi("10.1234/x") is None


def test_agencja_doi_nie_pyta_o_niebezpieczny_numer():
    with patch("importer_publikacji.providers.rejestr_doi.bezpieczny_http.get") as get:
        assert rejestr_doi.agencja_doi("10.1234/../x") is None
    get.assert_not_called()
