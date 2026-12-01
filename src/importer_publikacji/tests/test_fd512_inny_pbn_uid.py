"""Inny PBN UID to nie dopasowanie: potrzebny jawny wybór redaktora.

Przypadek z 10.35808/ersj/4029: „Chodyka Marta” ma w pracy w PBN inny
identyfikator osoby niż autorka o tym samym nazwisku w BPP.
"""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor
from importer_publikacji.inny_pbn_uid import (
    bez_zgody,
    waliduj_pbn_uid_sesji,
    wiersze_bez_zgody,
)
from importer_publikacji.models import ImportedAuthor, ImportSession
from importer_publikacji.views.authors import (
    _auto_match_single_author,
    _create_unmatched_authors,
    _dopasuj_ponownie,
    _orcid_settable_qs,
)

from .test_fd512_laczenie_zrodel import ORCID_1, OSOBA_1, OSOBA_2, _osoba, _sesja

UNMATCHED = ImportedAuthor.MatchStatus.UNMATCHED
DANE = {"family": "Chodyka", "given": "Marta", "pbn_uid": OSOBA_1}


@pytest.fixture
def sesja(importer_user, uczelnia, obca_jednostka):
    uczelnia.obca_jednostka = obca_jednostka
    uczelnia.save()
    sesja = _sesja(importer_user, uczelnia=uczelnia)
    sesja.normalized_data = {"year": 2024, "title": "Praca"}
    sesja.save()
    return sesja


@pytest.fixture
def imienniczka(db):
    return baker.make(
        Autor,
        nazwisko="Chodyka",
        imiona="Marta",
        pbn_uid=_osoba(OSOBA_2, "Chodyka", "Marta"),
    )


@pytest.fixture
def wiersz(sesja, imienniczka):
    return _auto_match_single_author(sesja, DANE, 0, 2024)


def _url(nazwa, wiersz):
    return reverse(f"importer_publikacji:{nazwa}", args=[wiersz.session_id, wiersz.pk])


def _wybierz(klient, wiersz, autor, **kw):
    return klient.post(
        _url("author-match", wiersz),
        {"autor": autor.pk, "zapisany_jako": "Inny zapis", **kw},
    ).content.decode()


@pytest.mark.django_db
def test_imiennik_z_innym_uid_nie_jest_dopasowany(wiersz, imienniczka):
    assert wiersz.match_status == UNMATCHED
    assert wiersz.matched_autor is None
    assert [k.autor for k in wiersz.candidates.all()] == [imienniczka]


@pytest.mark.django_db
@pytest.mark.parametrize("uid_wiersza,uid_autora", [("", True), (OSOBA_1, False)])
def test_bez_identyfikatora_po_jednej_stronie_bez_zmian(
    sesja, imienniczka, uid_wiersza, uid_autora
):
    if not uid_autora:
        imienniczka.pbn_uid = None
        imienniczka.save()
    wiersz = _auto_match_single_author(sesja, {**DANE, "pbn_uid": uid_wiersza}, 0, 2024)
    assert wiersz.matched_autor == imienniczka


@pytest.mark.django_db
def test_ten_sam_orcid_inny_uid_tez_nie_jest_dopasowaniem(sesja, imienniczka):
    imienniczka.orcid = ORCID_1
    imienniczka.save()
    wiersz = _auto_match_single_author(sesja, {**DANE, "orcid": ORCID_1}, 0, 2024)
    assert wiersz.matched_autor is None
    kandydat = wiersz.candidates.get()
    assert (kandydat.autor, kandydat.powod) == (imienniczka, "orcid")


@pytest.mark.django_db
def test_wybor_bez_zgody_niczego_nie_zapisuje(importer_client, wiersz, imienniczka):
    tresc = _wybierz(importer_client, wiersz, imienniczka)

    wiersz.refresh_from_db()
    assert wiersz.matched_autor is None
    assert wiersz.zapisany_jako == "Chodyka Marta"
    assert "Nie zapisano" in tresc and OSOBA_1 in tresc and OSOBA_2 in tresc


@pytest.mark.django_db
def test_wybor_ze_zgoda(importer_client, sesja, wiersz, imienniczka):
    tresc = _wybierz(importer_client, wiersz, imienniczka, inny_pbn_uid="1")

    wiersz.refresh_from_db()
    assert wiersz.matched_autor == imienniczka
    assert not bez_zgody(wiersz)
    assert "wybór potwierdzony" in tresc
    waliduj_pbn_uid_sesji(sesja)
    # Późniejsza edycja (np. jednostki) nie wymaga zgody drugi raz.
    _wybierz(importer_client, wiersz, imienniczka)
    wiersz.refresh_from_db()
    assert wiersz.matched_autor == imienniczka


@pytest.mark.django_db
def test_zgoda_nie_dotyczy_innej_pary_identyfikatorow(
    importer_client, wiersz, imienniczka
):
    _wybierz(importer_client, wiersz, imienniczka, inny_pbn_uid="1")
    wiersz.refresh_from_db()
    wiersz.pbn_uid = "5e709189878c28a04737dc63"
    wiersz.save()
    assert bez_zgody(wiersz)


@pytest.mark.django_db
def test_ponowne_dopasowanie_nie_korzysta_ze_zgody(
    importer_client, wiersz, imienniczka
):
    """Zgoda dotyczy ręcznego wyboru — automat i tak nie łączy."""
    _wybierz(importer_client, wiersz, imienniczka, inny_pbn_uid="1")
    wiersz.refresh_from_db()
    _dopasuj_ponownie(wiersz, 2024)
    assert wiersz.matched_autor is None


@pytest.fixture
def stary_wiersz(wiersz, imienniczka):
    """Import sprzed tej zmiany: luźno dopasowany mimo innego PBN UID."""
    wiersz.match_status = ImportedAuthor.MatchStatus.AUTO_LOOSE
    wiersz.matched_autor = imienniczka
    wiersz.orcid = ORCID_1
    wiersz.save()
    return wiersz


@pytest.mark.django_db
def test_stary_import_nie_przejdzie_dalej(importer_client, sesja, stary_wiersz):
    sesja.status = ImportSession.Status.SOURCE_MATCHED
    sesja.save()
    tresc = importer_client.post(
        reverse("importer_publikacji:authors-confirm", args=[sesja.pk])
    ).content.decode()

    sesja.refresh_from_db()
    assert sesja.status == ImportSession.Status.SOURCE_MATCHED
    assert "to nie jest dopasowanie" in tresc
    assert wiersze_bez_zgody(sesja) == [stary_wiersz]


@pytest.mark.django_db
def test_stary_import_nie_utworzy_rekordu(importer_client, sesja, stary_wiersz):
    from importer_publikacji.views.publikacja import _create_publication

    sesja.status = ImportSession.Status.REVIEW
    sesja.save()
    with pytest.raises(ValidationError, match="inny PBN UID"):
        _create_publication(sesja)

    tresc = importer_client.post(
        reverse("importer_publikacji:create", args=[sesja.pk]),
        headers={"HX-Request": "true"},
    ).content.decode()
    sesja.refresh_from_db()
    assert sesja.status == ImportSession.Status.REVIEW
    assert "inny PBN UID" in tresc


@pytest.mark.django_db
def test_orcid_innej_osoby_nie_trafi_do_autora(importer_client, sesja, stary_wiersz):
    assert not _orcid_settable_qs(sesja).exists()
    odp = importer_client.post(_url("author-set-orcid", stary_wiersz))
    assert odp.status_code == 400
    stary_wiersz.matched_autor.refresh_from_db()
    assert not stary_wiersz.matched_autor.orcid


@pytest.mark.django_db
def test_zbiorcze_tworzenie_pomija_imiennika(sesja, wiersz, obca_jednostka):
    _auto_match_single_author(sesja, {"family": "Nowa", "given": "Osoba"}, 1, 2024)
    przed = Autor.objects.count()
    _create_unmatched_authors(sesja, obca_jednostka)
    assert Autor.objects.count() == przed + 1
    wiersz.refresh_from_db()
    assert wiersz.matched_autor is None


@pytest.mark.django_db
def test_lista_autorow_pokazuje_powod(importer_client, sesja, wiersz):
    tresc = importer_client.get(
        reverse("importer_publikacji:authors", args=[sesja.pk])
    ).content.decode()
    assert "imiennicy-inny-pbn-uid" in tresc
    assert f"({OSOBA_2})" in tresc
    assert "Tak, wybieram osobę z innym PBN UID" in tresc
    assert "authors/create-unmatched" not in tresc


@pytest.mark.django_db
def test_utworz_nowego_autora_daje_osobe_z_pracy(
    importer_client, wiersz, imienniczka, monkeypatch
):
    _osoba(OSOBA_1, "Chodyka", "Marta")
    importer_client.post(_url("author-create-new", wiersz))
    wiersz.refresh_from_db()
    assert wiersz.matched_autor != imienniczka
    assert wiersz.matched_autor.pbn_uid_id == OSOBA_1


@pytest.mark.django_db
def test_utworz_nowego_z_zajetym_orcid_odmawia(importer_client, sesja, imienniczka):
    _osoba(OSOBA_1, "Chodyka", "Marta")
    imienniczka.orcid = ORCID_1
    imienniczka.save()
    wiersz = _auto_match_single_author(sesja, {**DANE, "orcid": ORCID_1}, 0, 2024)
    przed = Autor.objects.count()
    tresc = importer_client.post(_url("author-create-new", wiersz)).content.decode()
    wiersz.refresh_from_db()
    assert wiersz.matched_autor is None
    assert Autor.objects.count() == przed
    assert "ten sam ORCID, ale inny PBN UID" in tresc


@pytest.mark.django_db
def test_nowy_autor_nie_dostaje_uid_innej_osoby(
    importer_client, sesja, imienniczka, monkeypatch
):
    """Osoby z pracy nie ma lokalnie, a ORCID wskazuje kogoś innego w PBN."""
    monkeypatch.setattr(
        "importer_publikacji.providers.pbn.pobierz_brakujace_osoby",
        lambda *a, **kw: 0,
    )
    from pbn_integrator.utils.dopasowanie_autorow import JEDNOZNACZNE, WynikSzukania

    wiersz = _auto_match_single_author(sesja, DANE, 0, 2024)
    monkeypatch.setattr(
        "importer_publikacji.views.authors._szukaj_osoby_pbn",
        lambda *a: WynikSzukania(JEDNOZNACZNE, OSOBA_2, "ORCID", [OSOBA_2]),
    )
    importer_client.post(_url("author-create-new", wiersz))
    wiersz.refresh_from_db()
    assert wiersz.matched_autor != imienniczka
    assert wiersz.matched_autor.pbn_uid_id is None
    assert "Nie udało się pobrać" in wiersz.pbn_uwagi


@pytest.mark.django_db
def test_okno_edycji_nie_wysyla_formularza_drugi_raz(importer_client, sesja, wiersz):
    """``hx-post`` na formularzu wysyłał drugie żądanie, bez pola ze zgodą."""
    tresc = importer_client.get(
        reverse("importer_publikacji:authors", args=[sesja.pk])
    ).content.decode()
    assert "'hx-post', $row.data('match-url')" not in tresc
    assert "htmx.process(" not in tresc
