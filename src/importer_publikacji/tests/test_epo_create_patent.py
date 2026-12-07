"""Patent z EPO idzie istniejącą ścieżką patentową importera: wynik dostawcy
→ ``normalized_data`` sesji (jak w ``fetch_session_task``) → sesja oznaczona
jako patent → ``_create_publication`` tworzy ``bpp.Patent``."""

from datetime import date
from unittest.mock import patch

import pytest

from bpp.models import Patent, Rodzaj_Prawa_Patentowego
from importer_publikacji.models import ImportSession
from importer_publikacji.providers.epo import NAZWA, normalizuj_numer, publikacja_z_xml
from importer_publikacji.tasks import (
    _auto_match_type_and_language,
    _store_normalized_data,
    fetch_session_task,
)
from importer_publikacji.views import _create_publication

from ._epo_provider_samples import (
    XML_404,
    XML_EP_B1,
    XML_PL_Y1,
    odpowiedz,
    odpowiedz_tokenu,
)

_POST = "importer_publikacji.providers.epo.requests.post"
_GET = "importer_publikacji.providers.epo.requests.get"


@pytest.fixture
def rodzaje_prawa():
    """Słownik rodzajów prawa — nie polegamy na baseline, bo testy z
    ``TRUNCATE`` w tym samym przebiegu potrafią go wyczyścić."""
    for nazwa in ("wynalazek", "wzór użytkowy"):
        Rodzaj_Prawa_Patentowego.objects.get_or_create(nazwa=nazwa)


def _sesja_z_epo(user, xml, numer):
    result = publikacja_z_xml(xml, normalizuj_numer(numer))
    session = ImportSession(created_by=user, provider_name=NAZWA, identifier=numer)
    _store_normalized_data(session, result)
    _auto_match_type_and_language(session, result)
    session.save()
    return session


@pytest.mark.django_db
def test_epo_tworzy_patent(
    importer_user, jezyki, charaktery_formalne, typy_kbn, statusy_korekt, rodzaje_prawa
):
    session = _sesja_z_epo(importer_user, XML_EP_B1, "EP1234567B1")
    assert session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT

    record = _create_publication(session)

    assert isinstance(record, Patent)
    assert record.tytul_oryginalny == "Method for producing an active substance"
    assert record.rok == 2021
    assert record.numer_zgloszenia == "EP18765432"
    assert record.data_zgloszenia == date(2018, 3, 15)
    assert record.numer_prawa_wylacznego == "EP1234567"
    assert record.data_decyzji == date(2021, 6, 9)
    # Nazwa ze słownika w baseline.
    assert record.rodzaj_prawa.nazwa == "wynalazek"
    assert "Uniwersytet Medyczny w Lublinie" in record.uprawnieni
    assert "Europejski Urząd Patentowy (EP)" in record.informacje


@pytest.mark.django_db
def test_epo_wzor_uzytkowy_rodzaj_prawa(
    importer_user, jezyki, charaktery_formalne, typy_kbn, statusy_korekt, rodzaje_prawa
):
    session = _sesja_z_epo(importer_user, XML_PL_Y1, "PL71234Y1")

    record = _create_publication(session)

    assert isinstance(record, Patent)
    assert record.tytul_oryginalny == "Uchwyt do probówek"
    assert record.rodzaj_prawa.nazwa == "wzór użytkowy"


# --- Całe zadanie pobierania (HTTP EPO mockowany) ------------------------------


@pytest.fixture
def sesja_pobierania(db, importer_user, settings):
    settings.EPO_OPS_KEY = "klucz" + "-testowy"
    settings.EPO_OPS_SECRET = "sek" + "ret-testowy"
    return ImportSession.objects.create(
        created_by=importer_user,
        provider_name=NAZWA,
        identifier="EP1234567B1",
        status=ImportSession.Status.FETCHING,
        raw_data={},
        normalized_data={},
    )


@pytest.mark.django_db
def test_zadanie_pobierania_epo_oznacza_patent(
    sesja_pobierania, jezyki, charaktery_formalne, typy_kbn, statusy_korekt
):
    with (
        patch(_POST, return_value=odpowiedz_tokenu()),
        patch(_GET, return_value=odpowiedz(200, XML_EP_B1)),
    ):
        fetch_session_task.apply(
            args=[sesja_pobierania.pk, sesja_pobierania.created_by_id]
        ).get()

    sesja_pobierania.refresh_from_db()
    assert sesja_pobierania.status == ImportSession.Status.FETCHED
    assert sesja_pobierania.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT
    nd = sesja_pobierania.normalized_data
    assert nd["patent_number"] == "EP18765432"
    assert nd["patent_grant_number"] == "EP1234567"
    assert sesja_pobierania.authors.count() == 3


@pytest.mark.django_db
def test_zadanie_pobierania_epo_404_komunikat(sesja_pobierania):
    with (
        patch(_POST, return_value=odpowiedz_tokenu()),
        patch(_GET, return_value=odpowiedz(404, XML_404)),
    ):
        fetch_session_task.apply(
            args=[sesja_pobierania.pk, sesja_pobierania.created_by_id]
        ).get()

    sesja_pobierania.refresh_from_db()
    assert sesja_pobierania.status == ImportSession.Status.IMPORT_FAILED
    assert "nie zna publikacji EP1234567B1" in sesja_pobierania.last_error_message
