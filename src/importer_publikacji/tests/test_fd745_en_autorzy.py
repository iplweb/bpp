"""FD#745: krok „Dopasowanie autorów” importera publikacji po angielsku.

Wersja angielska nie pokazuje polskich tekstów interfejsu, a polska
zostaje bez zmian.
"""

import re

import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from model_bakery import baker

from bpp.models import Autor, Autor_Dyscyplina, Dyscyplina_Naukowa
from importer_publikacji.dyscypliny import waliduj_dyscypliny_sesji
from importer_publikacji.models import (
    ImportedAuthor,
    ImportedAuthor_Candidate,
    ImportSession,
)
from importer_publikacji.views.authors import (
    _ustaw_pbn_uid_autora,
    skad_orcid,
    zrodla_orcid_w_przycisku,
)

TEKSTY_PL = [
    "Dopasowanie autorów",
    "autorów ogółem",
    "Autor (dane dostawcy)",
    "Źródło dyscypliny",
    "niedopasowany",
    "Nie można przejść dalej",
    "Utwórz 2",
    "Sprawdź ponownie",
    "Edytuj",
    "Usunąć autora",
    "Zapisany jako",
    "Utwórz nowego autora",
    "otwórz w module redagowania",
    "Autor nie ma przypisanej dyscypliny",
    "Edycja: ",
    "Wszystkie",
]


def _sesja(importer_user, liczba=2):
    sesja = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="CrossRef",
        identifier="10.1234/fd745",
        raw_data={},
        normalized_data={"year": 2024},
    )
    for i in range(liczba):
        ImportedAuthor.objects.create(
            session=sesja,
            order=i,
            family_name=f"Testowy{i}",
            given_name="Jan",
            match_status=ImportedAuthor.MatchStatus.UNMATCHED,
        )
    return sesja


def _bez_komentarzy_js(tresc):
    """Treść strony bez komentarzy JS (``// …``, ``/* … */``)."""
    tresc = re.sub(r"/\*.*?\*/", "", tresc, flags=re.S)
    return re.sub(r"^\s*//.*$", "", tresc, flags=re.M)


def _krok_autorow(client, sesja, jezyk):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    response = client.get(
        reverse("importer_publikacji:authors", kwargs={"session_id": sesja.pk}),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    return _bez_komentarzy_js(response.content.decode())


@pytest.mark.django_db
def test_krok_autorow_po_angielsku(
    importer_client, importer_user, uczelnia_z_obca_jednostka
):
    tresc = _krok_autorow(importer_client, _sesja(importer_user), "en")

    for tekst in TEKSTY_PL:
        assert tekst not in tresc, tekst
    assert "Author matching" in tresc
    assert "<strong>2</strong> authors in total" in tresc
    assert "Create 2 unmatched authors" in tresc
    assert "authors are still unmatched" in tresc
    assert "bpp/js/Polish" not in tresc
    assert "open in the editing module" in tresc


@pytest.mark.django_db
def test_krok_autorow_po_polsku_bez_zmian(
    importer_client, importer_user, uczelnia_z_obca_jednostka
):
    tresc = _krok_autorow(importer_client, _sesja(importer_user), "pl")

    for tekst in TEKSTY_PL:
        assert tekst in tresc, tekst
    assert "<strong>2</strong> autorów ogółem" in tresc
    assert "bpp/js/Polish" in tresc


@pytest.mark.django_db
@pytest.mark.parametrize(
    "jezyk,oczekiwane",
    [
        ("pl", "pozostał <strong>1</strong> niedopasowany autor"),
        ("en", "<strong>1</strong> author is still unmatched"),
    ],
)
def test_jeden_niedopasowany_liczba_pojedyncza(
    importer_client, importer_user, uczelnia_z_obca_jednostka, jezyk, oczekiwane
):
    tresc = _krok_autorow(importer_client, _sesja(importer_user, 1), jezyk)
    assert oczekiwane in " ".join(tresc.split())


@pytest.mark.django_db
def test_okno_kandydatow_po_angielsku(importer_user):
    sesja = _sesja(importer_user, 1)
    wiersz = sesja.authors.get()
    autor = baker.make(Autor, nazwisko="Testowy0", imiona="Jan")
    kandydat = ImportedAuthor_Candidate.objects.create(
        imported_author=wiersz, autor=autor, pewnosc=0.9, powod="nazwisko"
    )
    kontekst = {"candidates": [kandydat], "author": wiersz}
    with translation.override("en"):
        tresc = render_to_string(
            "importer_publikacji/partials/modal_candidates.html", kontekst
        )
    assert "Candidates found (1)" in tresc
    assert "Znalezieni kandydaci" not in tresc


@pytest.mark.django_db
def test_niezgodna_dyscyplina_po_angielsku(importer_user):
    sesja = _sesja(importer_user, 1)
    wiersz = sesja.authors.get()
    wiersz.matched_dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="X", kod="9.9")
    wiersz.dyscypliny_na_rok = []
    kontekst = {"session": sesja, "autorzy_niezgodna_dyscyplina": [wiersz]}
    szablon = "importer_publikacji/partials/_autorzy_niezgodna_dyscyplina.html"
    with translation.override("en"):
        tresc = render_to_string(szablon, dict(kontekst, retry_hint=True))
    assert "The work cannot be created" in tresc
    assert "<strong>Try again</strong>" in tresc
    assert "none" in tresc
    for tekst in ["Nie można utworzyć", "Możesz:", "wybrana dyscyplina", "brak"]:
        assert tekst not in tresc, tekst

    with translation.override("pl"):
        tresc = render_to_string(szablon, kontekst)
    assert "Nie można utworzyć pracy — dyscypliny autorów" in tresc
    assert "kliknąć ponownie <strong>Utwórz publikację</strong>" in tresc


@pytest.mark.django_db
def test_blokada_dyscypliny_po_angielsku(importer_user, uczelnia, jednostka):
    """Komunikat walidacji w języku interfejsu (FD#623)."""
    sesja = _sesja(importer_user, 1)
    autor = baker.make(Autor, nazwisko="Testowy0", imiona="Jan")
    przypisana, wybrana = baker.make(Dyscyplina_Naukowa, _quantity=2)
    Autor_Dyscyplina.objects.create(
        autor=autor, rok=2024, dyscyplina_naukowa=przypisana
    )
    sesja.authors.update(
        match_status=ImportedAuthor.MatchStatus.MANUAL,
        matched_autor=autor,
        matched_jednostka=jednostka,
        matched_dyscyplina=wybrana,
    )
    with translation.override("en"), pytest.raises(ValidationError) as blad:
        waliduj_dyscypliny_sesji(sesja)
    assert "The work cannot be created" in blad.value.messages[0]
    assert "(chosen: " in blad.value.messages[0]


@pytest.mark.django_db
def test_blad_ustawiania_pbn_uid_po_angielsku(importer_user):
    sesja = _sesja(importer_user, 1)
    wiersz = sesja.authors.get()
    wiersz.pbn_uid = "5e709189878c28a04737dc61"
    with translation.override("en"):
        blad = _ustaw_pbn_uid_autora(wiersz, importer_user)
    assert blad.startswith("The person with identifier 5e709189878c28a04737dc61")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "dostawca,pochodzenie",
    [
        ("CrossRef", {}),
        ("Plik PDF", {}),
        ("PBN", {}),
        ("PBN", {"orcid": "CrossRef"}),
        ("PBN", {"orcid": "abc123"}),
    ],
)
def test_zrodla_orcid_w_przycisku_po_polsku_jak_dotad(
    importer_user, dostawca, pochodzenie
):
    """Po polsku napis przycisku ORCID-ów bez zmian względem ``skad_orcid``."""
    sesja = _sesja(importer_user, 1)
    sesja.provider_name = dostawca
    wiersz = sesja.authors.get()
    wiersz.session = sesja
    wiersz.pochodzenie = pochodzenie
    with translation.override("pl"):
        dotad = skad_orcid(wiersz).removeprefix("w ").removeprefix("danych ")
        assert zrodla_orcid_w_przycisku([wiersz]) == dotad


@pytest.mark.django_db
def test_zrodla_orcid_w_przycisku_po_angielsku(importer_user):
    sesja = _sesja(importer_user, 1)
    wiersz = sesja.authors.get()
    with translation.override("en"):
        assert zrodla_orcid_w_przycisku([wiersz, wiersz]) == "Crossref"
