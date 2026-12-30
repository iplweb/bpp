"""FD#749: autor dopasowany, ale bez jednostki, znikał z utworzonej pracy.

W kroku „Autorzy” wiersz z autorem dopasowanym do osoby w BPP, której system
nie umiał podpowiedzieć jednostki (czerwony znacznik „wybierz jednostkę”),
nie blokował przejścia dalej. Przy tworzeniu rekordu taki autor był pomijany
bez żadnego komunikatu — praca powstawała z niepełną listą autorów. Teraz
krok „Autorzy” i „Utwórz” nie przepuszczają takiej listy, a samo tworzenie
rekordu odmawia zamiast gubić autora.
"""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Jednostka, Wydawnictwo_Ciagle
from importer_publikacji.kroki import _problem_autorow
from importer_publikacji.models import ImportedAuthor, ImportSession
from importer_publikacji.views import _create_publication

from .test_views_create_publication import _make_session_for_publication

AUTO_EXACT = ImportedAuthor.MatchStatus.AUTO_EXACT


def _pozycja(session, order, autor, jednostka, nazwisko, imie):
    return baker.make(
        ImportedAuthor,
        session=session,
        order=order,
        family_name=nazwisko,
        given_name=imie,
        zapisany_jako=f"{nazwisko} {imie}",
        match_status=AUTO_EXACT,
        matched_autor=autor,
        matched_jednostka=jednostka,
    )


@pytest.fixture
def lista_z_fd749(db):
    """Trzech autorów jak w zgłoszeniu: środkowy dopasowany bez jednostki."""

    def _zbuduj(session):
        jednostka = baker.make(Jednostka)
        orysiak = baker.make(Autor, nazwisko="Orysiak", imiona="Joanna")
        piec = baker.make(Autor, nazwisko="Piec", imiona="Robert")
        kowalczyk = baker.make(Autor, nazwisko="Kowalczyk", imiona="Przemysław")
        return [
            _pozycja(session, 0, orysiak, jednostka, "Orysiak", "Joanna"),
            _pozycja(session, 1, piec, None, "Piec", "Robert"),
            _pozycja(session, 2, kowalczyk, jednostka, "Kowalczyk", "Przemysław"),
        ]

    return _zbuduj


def _sesja(importer_user, status):
    return ImportSession.objects.create(
        created_by=importer_user,
        provider_name="CrossRef",
        identifier="10.1234/fd749",
        raw_data={},
        normalized_data={"year": 2024, "title": "Praca"},
        status=status,
    )


@pytest.mark.django_db
def test_krok_autorow_nie_przepuszcza_autora_bez_jednostki(
    importer_client, importer_user, lista_z_fd749
):
    session = _sesja(importer_user, ImportSession.Status.SOURCE_MATCHED)
    lista_z_fd749(session)

    tresc = importer_client.post(
        reverse("importer_publikacji:authors-confirm", args=[session.pk])
    ).content.decode()

    session.refresh_from_db()
    assert session.status == ImportSession.Status.SOURCE_MATCHED
    assert "bez jednostki" in tresc
    assert "Piec Robert (pozycja 2)" in tresc


@pytest.mark.django_db
def test_utworz_nie_tworzy_pracy_z_autorem_bez_jednostki(
    importer_client, importer_user, lista_z_fd749
):
    """Jednostka zdjęta po kroku „Autorzy” — „Utwórz” też odmawia."""
    session = _sesja(importer_user, ImportSession.Status.AUTHORS_MATCHED)
    lista_z_fd749(session)

    tresc = importer_client.post(
        reverse("importer_publikacji:create", args=[session.pk])
    ).content.decode()

    session.refresh_from_db()
    assert session.status == ImportSession.Status.AUTHORS_MATCHED
    assert "Piec Robert (pozycja 2)" in tresc


@pytest.mark.django_db
def test_create_publication_nie_gubi_autora_bez_jednostki(
    importer_user,
    jezyki,
    charaktery_formalne,
    typy_kbn,
    statusy_korekt,
    typy_odpowiedzialnosci,
    lista_z_fd749,
):
    """Ponowienie albo sesja zatwierdzona przed poprawką: odmowa z nazwiskiem
    zamiast rekordu bez autora."""
    session = _make_session_for_publication(
        importer_user,
        jezyki,
        charaktery_formalne,
        typy_kbn,
        statusy_korekt,
        typy_odpowiedzialnosci,
    )
    lista_z_fd749(session)

    with pytest.raises(ValidationError) as blad:
        _create_publication(session, importer_user)

    assert "Piec Robert (pozycja 2)" in " ".join(blad.value.messages)
    assert not Wydawnictwo_Ciagle.objects.exists()


@pytest.mark.django_db
def test_zakladka_autorzy_oznacza_brak_jednostki(importer_user, lista_z_fd749):
    session = _sesja(importer_user, ImportSession.Status.SOURCE_MATCHED)
    lista_z_fd749(session)

    assert "bez jednostki" in str(_problem_autorow(session))


# --- strażnicy: zachowanie, które ma się nie zmienić ---


@pytest.mark.django_db
def test_komplet_jednostek_przechodzi_dalej(
    importer_client, importer_user, lista_z_fd749
):
    session = _sesja(importer_user, ImportSession.Status.SOURCE_MATCHED)
    wiersze = lista_z_fd749(session)
    wiersze[1].matched_jednostka = wiersze[0].matched_jednostka
    wiersze[1].save()

    importer_client.post(
        reverse("importer_publikacji:authors-confirm", args=[session.pk])
    )

    session.refresh_from_db()
    assert session.status == ImportSession.Status.AUTHORS_MATCHED


@pytest.mark.django_db
def test_create_publication_z_kompletem_jednostek_dodaje_wszystkich(
    importer_user,
    jezyki,
    charaktery_formalne,
    typy_kbn,
    statusy_korekt,
    typy_odpowiedzialnosci,
    lista_z_fd749,
):
    session = _make_session_for_publication(
        importer_user,
        jezyki,
        charaktery_formalne,
        typy_kbn,
        statusy_korekt,
        typy_odpowiedzialnosci,
    )
    wiersze = lista_z_fd749(session)
    wiersze[1].matched_jednostka = wiersze[0].matched_jednostka
    wiersze[1].save()

    rekord = _create_publication(session, importer_user)

    nazwiska = [w.autor.nazwisko for w in rekord.autorzy_set.order_by("kolejnosc")]
    assert nazwiska == ["Orysiak", "Piec", "Kowalczyk"]
