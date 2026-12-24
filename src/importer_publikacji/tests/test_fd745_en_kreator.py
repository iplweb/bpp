"""FD#745: kreator importera publikacji po angielsku — komunikaty widoków,
błędy formularzy i krok „Sprawdź w innych źródłach” z ramką „Źródła danych”.

Dane źródeł zapisane w sesji zostają po polsku; tłumaczy je dopiero
szablon. Wersja polska nie zmienia się (poza liczbą pojedynczą „autorowi”).
"""

import pytest
from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation

from importer_publikacji.forms import FetchForm, WieleDoiForm
from importer_publikacji.models import ImportSession
from importer_publikacji.providers import get_providers_metadata
from importer_publikacji.zrodla import (
    KLUCZ_ZRODEL,
    STAN_NIE_SPRAWDZONO,
    STAN_NIEJEDNOZNACZNE,
    STAN_ZNALEZIONO,
    ZRODLO_DSPACE,
    ZRODLO_PBN,
    ZRODLO_PROFIL,
    _komunikat,
)

UID = "5e7099a246e3b2194410ee03"


def _wpisy():
    return [
        {
            "zrodlo": ZRODLO_PBN,
            "stan": STAN_ZNALEZIONO,
            "po": "DOI",
            "identyfikator": UID,
            "url": f"https://pbn.example/publication/{UID}",
            "pola": ["streszczenie", "licencja"],
            "autorzy": {"pbn_uid": 2, "orcid": 1, "dodani": 0},
        },
        {
            "zrodlo": ZRODLO_PROFIL,
            "stan": STAN_ZNALEZIONO,
            "dyscypliny": 1,
            "pominiete": 3,
            "oswiadczenia": "pobrane z PBN",
        },
        {
            "zrodlo": ZRODLO_DSPACE,
            "stan": STAN_NIEJEDNOZNACZNE,
            **_komunikat(
                "W repozytorium jest %(liczba)s rekordów z tym DOI — "
                "odpowiednik trzeba wskazać ręcznie w formularzu pracy.",
                liczba=3,
            ),
        },
        {
            # Wpis sprzed ``komunikat_i18n``: sam tekst po polsku.
            "zrodlo": "CrossRef",
            "stan": STAN_NIE_SPRAWDZONO,
            "komunikat": "Nieoczekiwany błąd podczas sprawdzania tego źródła.",
        },
    ]


def _sesja(importer_user, **kw):
    kw.setdefault("matched_data", {"pbn_mongo_id": UID})
    return ImportSession.objects.create(
        created_by=importer_user,
        provider_name="Pozostałe strony WWW",
        identifier="https://example.edu.pl/praca",
        status=ImportSession.Status.FETCHED,
        raw_data={},
        normalized_data={
            "title": "Praca testowa",
            "doi": "10.1234/fd745",
            KLUCZ_ZRODEL: _wpisy(),
        },
        **kw,
    )


def _ramka(sesja, jezyk):
    with translation.override(jezyk):
        return " ".join(
            render_to_string(
                "importer_publikacji/partials/_zrodla_danych.html",
                {"session": sesja},
            ).split()
        )


@pytest.mark.django_db
def test_ramka_zrodel_po_angielsku(importer_user):
    tresc = _ramka(_sesja(importer_user), "en")

    assert "Data sources" in tresc
    assert "<strong>Other web pages</strong>" in tresc
    assert "the work is in PBN (found by DOI)" in tresc
    assert "Filled in: abstract, licence." in tresc
    assert "PBN person identifiers filled in for 2 authors." in tresc
    assert "ORCID iDs filled in for 1 author." in tresc
    assert "Institution profile in PBN" in tresc
    assert "set for 1 author (statements fetched from PBN)" in tresc
    assert "The statements of 3 authors were not accepted" in tresc
    assert "DSpace repository" in tresc
    assert "The repository has 3 records with this DOI" in tresc
    assert "not checked. Unexpected error while checking this source." in tresc
    for polskie in (
        "Źródła danych",
        "Uzupełniono",
        "streszczenie",
        "znaleziona po",
        "autorom",
        "repozytorium",
        "Nieoczekiwany",
        "Pozostałe strony WWW",
    ):
        assert polskie not in tresc, polskie


@pytest.mark.django_db
def test_ramka_zrodel_po_polsku_bez_zmian(importer_user):
    tresc = _ramka(_sesja(importer_user), "pl")

    assert "Źródła danych" in tresc
    assert "<strong>Pozostałe strony WWW</strong>" in tresc
    assert "praca jest w PBN (znaleziona po DOI)" in tresc
    assert "Uzupełniono: streszczenie, licencja." in tresc
    assert "Identyfikatory osób w PBN uzupełniono 2 autorom." in tresc
    # Liczba pojedyncza: „1 autorowi” (wcześniej „1 autorom”).
    assert "Numery ORCID uzupełniono 1 autorowi." in tresc
    assert "(oświadczenia pobrane z PBN)" in tresc
    assert "Nie przyjęto oświadczeń 3 autorów" in tresc
    assert "W repozytorium jest 3 rekordów z tym DOI" in tresc
    assert "nie sprawdzono. Nieoczekiwany błąd podczas sprawdzania" in tresc


@pytest.mark.django_db
def test_wpis_w_bazie_zostaje_po_polsku():
    with translation.override("en"):
        wpis = _komunikat("Dostęp do PBN nie jest skonfigurowany.")
    assert wpis["komunikat"] == "Dostęp do PBN nie jest skonfigurowany."


def _en(client):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    return client


def _url(nazwa, sesja):
    return reverse(f"importer_publikacji:{nazwa}", kwargs={"session_id": sesja.pk})


@pytest.mark.django_db
def test_krok_zrodel_i_blad_wyboru_po_angielsku(importer_client, importer_user):
    sesja = _sesja(importer_user, matched_data={})
    tresc = _en(importer_client).post(
        _url("pbn-select", sesja),
        {"pbn_reczny": "to nie jest uid"},
        HTTP_HX_REQUEST="true",
    )
    tresc = " ".join(tresc.content.decode().split())

    assert "Check other sources" in tresc
    assert "No PBN UID recognised in “to nie jest uid”." in tresc
    assert "Data sources" in tresc
    for polskie in ("Sprawdź w innych źródłach", "Nie rozpoznano PBN UID", "Dalej"):
        assert polskie not in tresc, polskie


@pytest.mark.django_db
def test_krok_zrodel_po_polsku(importer_client, importer_user):
    sesja = _sesja(importer_user, matched_data={})
    tresc = importer_client.post(
        _url("pbn-select", sesja),
        {"pbn_reczny": "zle"},
        HTTP_HX_REQUEST="true",
    ).content.decode()
    tresc = " ".join(tresc.split())

    assert "Sprawdź w innych źródłach" in tresc
    assert "Nie rozpoznano PBN UID w „zle”." in tresc


@pytest.mark.django_db
def test_niepoprawny_identyfikator_po_angielsku(importer_client):
    tresc = (
        _en(importer_client)
        .post(
            reverse("importer_publikacji:fetch"),
            {"provider": "PBN", "identifier": "garbage"},
        )
        .content.decode()
    )

    assert "Format not recognised for the provider “PBN”." in tresc
    assert "Expected format: Enter the PBN UID of the publication" in tresc
    assert "Example: e.g. 5e709189878c28a04737dc6f" in tresc
    for polskie in ("Nie rozpoznano formatu", "Oczekiwany format", "Przykład"):
        assert polskie not in tresc, polskie


@pytest.mark.django_db
def test_niepoprawny_identyfikator_po_polsku(importer_client):
    tresc = importer_client.post(
        reverse("importer_publikacji:fetch"),
        {"provider": "PBN", "identifier": "garbage"},
    ).content.decode()

    assert "Nie rozpoznano formatu dla dostawcy „PBN”." in tresc
    assert "Oczekiwany format: Podaj PBN UID publikacji" in tresc


@pytest.mark.django_db
def test_bledy_formularzy_po_angielsku():
    with translation.override("en"):
        form = FetchForm({"provider": "CrossRef", "identifier": " "})
        assert not form.is_valid()
        assert form.errors["identifier"] == ["This field is required."]

        doi = WieleDoiForm({"lista_doi": "nic tu nie ma"})
        assert not doi.is_valid()
        assert doi.errors["lista_doi"][0].startswith("No DOI was recognised.")

        assert str(ImportSession.Status.IMPORT_FAILED.label) == "Import error"
        meta = get_providers_metadata()["CrossRef"]
        assert meta["choice_label"] == "CrossRef — search by DOI"


@pytest.mark.django_db
def test_bledy_formularzy_po_polsku():
    with translation.override("pl"):
        form = FetchForm({"provider": "CrossRef", "identifier": " "})
        assert not form.is_valid()
        assert form.errors["identifier"] == ["To pole jest wymagane."]
        assert str(ImportSession.Status.IMPORT_FAILED.label) == "Błąd importu"
