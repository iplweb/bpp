"""BPP-3V: błędne identyfikatory osób w danych źródła.

Przypadki z produkcji (UAFM): CrossRef dla 10.1080/10508619.2026.2673298 ma
zamienione ORCID-y Augustyna i Steuden; GROBID dla pracy z „Genes” kopiuje
ORCID Dziedzica także Preizner-Rzucidło. ORCID wskazujący autora o innym
nazwisku lub imieniu nie może przesądzać o dopasowaniu ani blokować
utworzenia nowego autora.
"""

import pytest
from model_bakery import baker

from bpp.models import Autor, Jednostka
from crossref_bpp.core import Komparator, StatusPorownania
from import_common.zgodnosc_osob import zapisy_zgodne, zgodna_z_autorem
from importer_publikacji.models import ImportedAuthor, ImportSession
from importer_publikacji.views.authors import (
    _create_single_author,
    _create_unmatched_authors,
    _orcid_settable_qs,
    niezgodne_identyfikatory,
)
from importer_publikacji.zrodla import uzupelnij_autorow

ORCID_STEUDEN = "0000-0003-0078-" + "5613"
ORCID_DZIEDZIC = "0000-0003-0321-" + "3557"


@pytest.mark.parametrize(
    "a,b,zgodne",
    [
        (("Słomski", "Wojciech"), ("Staniewski", "Marcin"), False),
        (("Augustyn", "Krzysztof"), ("Steuden", "Stanisława"), False),
        (("Steuden", "Monika"), ("Steuden", "Stanisława"), False),
        (("Staniewski", "Waldemar"), ("Staniewski", "Marcin Waldemar"), True),
        (("Preizner-Rzucidło", "Ewelina"), ("Rzucidło", "Ewelina"), True),
        (("Kowalski", "J."), ("Kowalski", "Jan"), True),
        (("Kowalski", ""), ("Kowalski", "Jan"), True),
        (("Łętowska", "Ewa"), ("Letowska", "Ewa"), True),
    ],
)
def test_zapisy_zgodne(a, b, zgodne):
    assert zapisy_zgodne(*a, *b) is zgodne


def test_zgodna_z_autorem_uwzglednia_poprzednie_nazwisko():
    autor = Autor(nazwisko="Nowak", imiona="Anna", poprzednie_nazwiska="Kowalska")
    assert zgodna_z_autorem("Kowalska", "Anna", autor)
    assert not zgodna_z_autorem("Wiśniewska", "Anna", autor)


@pytest.fixture
def steuden(db):
    return baker.make(
        Autor, nazwisko="Steuden", imiona="Stanisława", orcid=ORCID_STEUDEN
    )


@pytest.mark.django_db
def test_komparator_nie_dopasowuje_po_orcid_innej_osoby(steuden):
    augustyn = baker.make(Autor, nazwisko="Augustyn", imiona="Krzysztof")
    wynik = Komparator.porownaj_author(
        {"family": "Augustyn", "given": "Krzysztof", "orcid": ORCID_STEUDEN}
    )
    assert wynik.status != StatusPorownania.BLAD
    assert steuden not in (wynik.rekordy or [])
    assert wynik.sugerowany == augustyn


@pytest.mark.django_db
def test_komparator_dopasowuje_po_orcid_te_sama_osobe(steuden):
    wynik = Komparator.porownaj_author(
        {"family": "Steuden", "given": "S.", "orcid": ORCID_STEUDEN}
    )
    assert wynik.status == StatusPorownania.DOKLADNE
    assert wynik.rekordy == [steuden]


def _wiersz(session, order, family, given, orcid="", **kw):
    return baker.make(
        ImportedAuthor,
        session=session,
        order=order,
        family_name=family,
        given_name=given,
        orcid=orcid,
        zapisany_jako=f"{family} {given}",
        **kw,
    )


@pytest.mark.django_db
def test_utworz_nowego_autora_mimo_cudzego_orcid(steuden, admin_user):
    session = baker.make(ImportSession, created_by=admin_user)
    wiersz = _wiersz(session, 1, "Augustyn", "Krzysztof", ORCID_STEUDEN)

    autor = _create_single_author(wiersz, baker.make(Jednostka), admin_user)

    assert autor != steuden
    assert (autor.nazwisko, autor.imiona) == ("Augustyn", "Krzysztof")
    assert not autor.orcid
    wiersz.refresh_from_db()
    assert wiersz.matched_autor == autor
    assert "Steuden" in wiersz.pbn_uwagi


@pytest.mark.django_db
def test_baner_o_cudzym_orcid_i_powtorzonym_orcid(steuden, admin_user):
    session = baker.make(ImportSession, created_by=admin_user)
    _wiersz(session, 0, "Brudek", "Paweł")
    _wiersz(session, 1, "Augustyn", "Krzysztof", ORCID_STEUDEN)
    _wiersz(session, 2, "Dziedzic", "Radosław", ORCID_DZIEDZIC)
    _wiersz(session, 3, "Preizner-Rzucidło", "Ewelina", ORCID_DZIEDZIC)

    komunikaty = niezgodne_identyfikatory(session)

    assert len(komunikaty) == 2
    assert komunikaty[0].startswith("Pozycja 2: ")
    assert "Steuden" in komunikaty[0] and "Augustyn Krzysztof" in komunikaty[0]
    assert "pozycja 3 — Dziedzic Radosław" in komunikaty[1]
    assert "pozycja 4 — Preizner-Rzucidło Ewelina" in komunikaty[1]
    assert "W BPP nie ma go żaden autor." in komunikaty[1]


@pytest.mark.django_db
def test_baner_nazywa_zrodlo_orcid(admin_user):
    """Komunikat mówi, skąd ORCID: PDF (GROBID), Crossref dołożony przy
    scalaniu, praca w PBN — a nie ogólnie „dane źródła”."""
    dziedzic = baker.make(
        Autor, nazwisko="Dziedzic", imiona="Radosław", orcid=ORCID_DZIEDZIC
    )
    session = baker.make(ImportSession, created_by=admin_user, provider_name="Plik PDF")
    _wiersz(session, 0, "Dziedzic", "Radosław", ORCID_DZIEDZIC)
    w = _wiersz(session, 1, "Preizner-Rzucidło", "Ewelina", ORCID_DZIEDZIC)

    (komunikat_pozycji, komunikat_powtorzenia) = niezgodne_identyfikatory(session)

    assert komunikat_pozycji.startswith("Pozycja 2: ")
    assert "z pliku PDF (GROBID)" in komunikat_pozycji
    assert "w BPP ma go autor Dziedzic Radosław" in komunikat_pozycji
    assert "z pliku PDF (GROBID)" in komunikat_powtorzenia
    assert f"W BPP ten ORCID ma autor {dziedzic}." in komunikat_powtorzenia

    w.pochodzenie = {"orcid": "CrossRef"}
    w.save()
    assert "w danych z Crossrefu" in niezgodne_identyfikatory(session)[0]


@pytest.mark.django_db
def test_ustaw_orcid_pomija_orcid_powtorzony_w_danych(admin_user):
    session = baker.make(ImportSession, created_by=admin_user)
    dziedzic = baker.make(Autor, nazwisko="Dziedzic", imiona="Radosław")
    preizner = baker.make(Autor, nazwisko="Preizner-Rzucidło", imiona="Ewelina")
    _wiersz(session, 0, "Dziedzic", "Radosław", ORCID_DZIEDZIC, matched_autor=dziedzic)
    _wiersz(
        session,
        1,
        "Preizner-Rzucidło",
        "Ewelina",
        ORCID_DZIEDZIC,
        matched_autor=preizner,
    )

    assert not _orcid_settable_qs(session).exists()


def test_laczenie_zrodel_nie_laczy_po_orcid_roznych_osob():
    class Pub:
        def __init__(self, authors):
            self.authors = authors

    glowne = Pub([{"family": "Słomski", "given": "Wojciech", "orcid": "X"}])
    dodatkowe = Pub(
        [{"family": "Staniewski", "given": "Marcin", "orcid": "X", "pbn_uid": "u1"}]
    )

    uzupelnij_autorow(glowne, dodatkowe)

    assert "pbn_uid" not in glowne.authors[0]


@pytest.mark.django_db
def test_utworz_nowego_nie_dubluje_orcid_z_malym_x(admin_user):
    """ORCID z „x” na końcu w danych źródła i „X” w BPP to ten sam numer."""
    istniejacy = baker.make(
        Autor, nazwisko="Nowak", imiona="Anna", orcid="0000-0002-1694-233" + "X"
    )
    session = baker.make(ImportSession, created_by=admin_user)
    wiersz = _wiersz(session, 0, "Nowak", "Anna", "0000-0002-1694-233" + "x")

    autor = _create_single_author(wiersz, baker.make(Jednostka), admin_user)

    assert autor == istniejacy
    assert Autor.objects.filter(nazwisko="Nowak").count() == 1


@pytest.mark.django_db
def test_wiersz_importu_ma_orcid_w_jednym_zapisie(admin_user):
    from importer_publikacji.views.authors import _auto_match_single_author

    session = baker.make(ImportSession, created_by=admin_user)
    wiersz = _auto_match_single_author(
        session,
        {
            "family": "Nowak",
            "given": "Anna",
            "orcid": "https://orcid.org/0000-0002-1694-233" + "x",
        },
        0,
        2024,
    )

    assert wiersz.orcid == "0000-0002-1694-233" + "X"


def test_komunikat_po_przekroczeniu_limitu_czasu():
    from celery.exceptions import SoftTimeLimitExceeded

    from importer_publikacji.progress import user_safe_message

    komunikat = user_safe_message(SoftTimeLimitExceeded(), task_kind="fetch")
    assert "trwało zbyt długo" in komunikat


def test_zadania_importera_maja_limit_czasu():
    from importer_publikacji import tasks

    for zadanie in (
        tasks.fetch_session_task,
        tasks.create_publication_task,
        tasks.pobierz_paczke_doi_task,
    ):
        assert zadanie.soft_time_limit
        assert zadanie.time_limit > zadanie.soft_time_limit


@pytest.mark.django_db
def test_przycisk_orcid_przy_wierszu_nie_dla_cudzego_orcid(
    steuden, importer_client, importer_user
):
    from django.urls import reverse

    from importer_publikacji.views.authors import mozna_ustawic_orcid

    augustyn = baker.make(Autor, nazwisko="Augustyn", imiona="Krzysztof")
    session = baker.make(ImportSession, created_by=importer_user)
    wiersz = _wiersz(
        session, 0, "Augustyn", "Krzysztof", ORCID_STEUDEN, matched_autor=augustyn
    )

    assert not mozna_ustawic_orcid(wiersz)
    res = importer_client.post(
        reverse("importer_publikacji:author-set-orcid", args=[session.pk, wiersz.pk])
    )
    assert res.status_code == 400
    augustyn.refresh_from_db()
    assert not augustyn.orcid


@pytest.mark.django_db
def test_zbiorcze_tworzenie_nie_skleja_osob_po_cudzym_orcid(steuden, admin_user):
    """Dwie różne osoby z tym samym błędnym ORCID-em (w BPP należy do
    trzeciej) — zbiorcze „Utwórz brakujących” tworzy dwóch autorów, jak
    ścieżka pojedyncza, a nie przypina drugiej osoby do autora pierwszej."""
    session = baker.make(ImportSession, created_by=admin_user)
    augustyn = _wiersz(session, 0, "Augustyn", "Krzysztof", ORCID_STEUDEN)
    brudek = _wiersz(session, 1, "Brudek", "Paweł", ORCID_STEUDEN)

    _create_unmatched_authors(session, baker.make(Jednostka), admin_user)

    augustyn.refresh_from_db()
    brudek.refresh_from_db()
    assert augustyn.matched_autor != brudek.matched_autor
    assert (augustyn.matched_autor.nazwisko, brudek.matched_autor.nazwisko) == (
        "Augustyn",
        "Brudek",
    )
    assert steuden not in (augustyn.matched_autor, brudek.matched_autor)
    assert not augustyn.matched_autor.orcid
    assert not brudek.matched_autor.orcid


@pytest.mark.django_db
def test_zbiorcze_tworzenie_nie_skleja_osob_po_orcid_spoza_bpp(admin_user):
    """ORCID, którego nie ma w BPP, skopiowany dwóm różnym osobom (GROBID):
    druga osoba nie dostaje autora utworzonego dla pierwszej."""
    session = baker.make(ImportSession, created_by=admin_user)
    dziedzic = _wiersz(session, 0, "Dziedzic", "Radosław", ORCID_DZIEDZIC)
    preizner = _wiersz(session, 1, "Preizner-Rzucidło", "Ewelina", ORCID_DZIEDZIC)

    _create_unmatched_authors(session, baker.make(Jednostka), admin_user)

    dziedzic.refresh_from_db()
    preizner.refresh_from_db()
    assert dziedzic.matched_autor.orcid == ORCID_DZIEDZIC
    assert preizner.matched_autor != dziedzic.matched_autor
    assert preizner.matched_autor.nazwisko == "Preizner-Rzucidło"
    assert not preizner.matched_autor.orcid
