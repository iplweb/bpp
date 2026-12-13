"""BPP-3V: ta sama osoba dopasowana do dwóch pozycji listy autorów.

Dwie pozycje importu dopasowane do jednego autora BPP z tym samym typem
odpowiedzialności wywracały zadanie ``create_publication_task`` błędem
walidacji z ``dodaj_autora`` („Ten autor z tym typem odpowiedzialności jest
już przypisany do rekordu”) — publikacja nie powstawała. Teraz krok
„Autorzy” nie przepuszcza takiej listy, a tworzenie rekordu pomija
powtórzenie (zostaje pierwsza pozycja) i zapisuje ostrzeżenie.
"""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp import const
from bpp.models import Autor, Jednostka, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte
from importer_publikacji.models import ImportedAuthor, ImportSession
from importer_publikacji.views import _create_publication
from importer_publikacji.views.publikacja import (
    KLUCZ_POMINIETYCH_AUTOROW,
    _add_authors_to_record,
    zdublowani_autorzy,
)

from .test_views_create_publication import _make_session_for_publication

MANUAL = ImportedAuthor.MatchStatus.MANUAL


def _pozycja(session, order, autor, jednostka, nazwisko, typ=const.TO_AUTOR):
    return baker.make(
        ImportedAuthor,
        session=session,
        order=order,
        family_name=nazwisko,
        given_name="Jan",
        zapisany_jako=f"{nazwisko} Jan",
        match_status=MANUAL,
        matched_autor=autor,
        matched_jednostka=jednostka,
        typ_ogolny=typ,
    )


@pytest.fixture
def osoba(db):
    return baker.make(Autor, nazwisko="Kowalski", imiona="Jan")


@pytest.fixture
def jednostka_importu(db):
    return baker.make(Jednostka)


@pytest.mark.django_db
def test_add_authors_pomija_powtorzona_osobe(
    typy_odpowiedzialnosci, osoba, jednostka_importu
):
    session = baker.make(ImportSession)
    _pozycja(session, 0, osoba, jednostka_importu, "Kowalski")
    _pozycja(session, 1, baker.make(Autor), jednostka_importu, "Nowak")
    _pozycja(session, 2, osoba, jednostka_importu, "Kowalsky")
    rekord = baker.make(Wydawnictwo_Ciagle)

    pominieci = _add_authors_to_record(session, rekord)

    wiersze = list(rekord.autorzy_set.order_by("kolejnosc"))
    assert len(wiersze) == 2
    assert [w.autor for w in wiersze].count(osoba) == 1
    # Zostaje pierwsza pozycja (z jej zapisem nazwiska).
    assert wiersze[0].zapisany_jako == "Kowalski Jan"
    assert len(pominieci) == 1
    assert "pozycja 3" in pominieci[0]
    assert "Kowalsky Jan" in pominieci[0]


@pytest.mark.django_db
def test_add_authors_ta_sama_osoba_jako_autor_i_redaktor(
    typy_odpowiedzialnosci, osoba, jednostka_importu
):
    """Autor i redaktor tej samej pracy to dozwolone połączenie."""
    session = baker.make(ImportSession)
    _pozycja(session, 0, osoba, jednostka_importu, "Kowalski")
    _pozycja(session, 1, osoba, jednostka_importu, "Kowalski", const.TO_REDAKTOR)
    rekord = baker.make(Wydawnictwo_Zwarte)

    assert _add_authors_to_record(session, rekord) == []
    assert rekord.autorzy_set.count() == 2
    assert zdublowani_autorzy(session) == []


@pytest.mark.django_db
def test_create_publication_tworzy_rekord_z_ostrzezeniem(
    importer_user,
    jezyki,
    charaktery_formalne,
    typy_kbn,
    statusy_korekt,
    typy_odpowiedzialnosci,
    osoba,
    jednostka_importu,
):
    session = _make_session_for_publication(
        importer_user,
        jezyki,
        charaktery_formalne,
        typy_kbn,
        statusy_korekt,
        typy_odpowiedzialnosci,
    )
    _pozycja(session, 0, osoba, jednostka_importu, "Kowalski")
    _pozycja(session, 1, osoba, jednostka_importu, "Kowalsky")

    rekord = _create_publication(session, importer_user)

    assert rekord.autorzy_set.get().autor == osoba
    session.refresh_from_db()
    ostrzezenia = session.matched_data[KLUCZ_POMINIETYCH_AUTOROW]
    assert len(ostrzezenia) == 1
    assert "pozycja 2" in ostrzezenia[0]


@pytest.mark.django_db
def test_strona_done_pokazuje_pominietego_autora(importer_client, importer_user):
    session = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="CrossRef",
        identifier="10.1234/bpp-3v",
        raw_data={},
        normalized_data={},
        status=ImportSession.Status.COMPLETED,
        matched_data={KLUCZ_POMINIETYCH_AUTOROW: ["Pominięto pozycję testową."]},
    )
    tresc = importer_client.get(
        reverse("importer_publikacji:done", args=[session.pk])
    ).content.decode()
    assert "Pominięto pozycję testową." in tresc


def _zdublowany(tresc, wiersz):
    """Czy wiersz tabeli autorów ma oznaczenie zdublowanej osoby (BPP-3V)."""
    znacznik = f'id="author-row-{wiersz.pk}"'
    poczatek = tresc.index(znacznik)
    return "author-row-zdublowany" in tresc[poczatek : tresc.index(">", poczatek)]


@pytest.mark.django_db
def test_krok_autorow_nie_przepuszcza_powtorzonej_osoby(
    importer_client, importer_user, osoba, jednostka_importu
):
    session = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="CrossRef",
        identifier="10.1234/bpp-3v",
        raw_data={},
        normalized_data={"year": 2024, "title": "Praca"},
        status=ImportSession.Status.SOURCE_MATCHED,
    )
    pierwsza = _pozycja(session, 0, osoba, jednostka_importu, "Kowalski")
    druga = _pozycja(session, 1, baker.make(Autor), jednostka_importu, "Nowak")
    trzecia = _pozycja(session, 2, osoba, jednostka_importu, "Kowalsky")

    tresc = importer_client.post(
        reverse("importer_publikacji:authors-confirm", args=[session.pk])
    ).content.decode()

    session.refresh_from_db()
    assert session.status == ImportSession.Status.SOURCE_MATCHED
    assert "Kowalski Jan" in tresc
    assert "pozycje 1 i 3" in tresc
    assert "zmień jej typ na redaktora" in tresc
    # Zdublowane wiersze w czerwonej ramce, pozostałe bez.
    assert _zdublowany(tresc, pierwsza)
    assert _zdublowany(tresc, trzecia)
    assert not _zdublowany(tresc, druga)


@pytest.mark.django_db
def test_przeglad_nie_tworzy_rekordu_z_powtorzona_osoba(
    importer_client, importer_user, osoba, jednostka_importu
):
    """Lista zmieniona po kroku „Autorzy” — „Utwórz” też odmawia."""
    session = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="CrossRef",
        identifier="10.1234/bpp-3v",
        raw_data={},
        normalized_data={"year": 2024, "title": "Praca"},
        status=ImportSession.Status.AUTHORS_MATCHED,
    )
    _pozycja(session, 0, osoba, jednostka_importu, "Kowalski")
    _pozycja(session, 1, osoba, jednostka_importu, "Kowalsky")

    tresc = importer_client.post(
        reverse("importer_publikacji:create", args=[session.pk])
    ).content.decode()

    session.refresh_from_db()
    assert session.status == ImportSession.Status.AUTHORS_MATCHED
    assert "pozycje 1 i 2" in tresc
