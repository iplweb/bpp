"""Zakładki kroków kreatora importu i jednolity pasek akcji (kroki.py)."""

import pytest
from django.contrib.contenttypes.models import ContentType
from model_bakery import baker

from bpp.models import Wydawnictwo_Ciagle
from importer_publikacji.kroki import (
    DO_ZROBIENIA,
    NIEDOSTEPNY,
    ZROBIONY,
    kroki_importu,
    zakladki_krokow,
)
from importer_publikacji.models import (
    KLUCZ_ZRODLA_SPRAWDZONE,
    ImportedAuthor,
    ImportSession,
)
from importer_publikacji.wzbogacanie.dodawanie_autorow import KLUCZ

from .test_krok_zrodel import _sesja, _url

Status = ImportSession.Status


def _stany(zakladki):
    return {z.klucz: z.stan for z in zakladki}


@pytest.mark.django_db
def test_kolejnosc_krokow_zwyklej_sesji(importer_user):
    sesja = _sesja(importer_user)
    zakladki = zakladki_krokow(sesja, "zrodla")
    assert [z.klucz for z in zakladki] == [
        "dane",
        "zrodla",
        "verify",
        "source",
        "authors",
        "punktacja",
        "review",
    ]
    assert _stany(zakladki) == {
        "dane": ZROBIONY,
        "zrodla": DO_ZROBIENIA,
        "verify": NIEDOSTEPNY,
        "source": NIEDOSTEPNY,
        "authors": NIEDOSTEPNY,
        "punktacja": NIEDOSTEPNY,
        "review": NIEDOSTEPNY,
    }
    biezaca = [z for z in zakladki if z.biezaca]
    assert [z.klucz for z in biezaca] == ["zrodla"]
    # Bieżąca nie jest linkiem, „Dane” nie mają adresu.
    assert not biezaca[0].klikalna
    assert not zakladki[0].klikalna


@pytest.mark.django_db
def test_kroki_zrobione_sa_klikalne(importer_user):
    sesja = _sesja(importer_user, status=Status.AUTHORS_MATCHED)
    zakladki = {z.klucz: z for z in zakladki_krokow(sesja, "verify")}
    assert zakladki["zrodla"].klikalna
    assert zakladki["zrodla"].url == _url("zrodla", sesja)
    assert zakladki["authors"].stan == ZROBIONY
    assert zakladki["punktacja"].stan == DO_ZROBIENIA
    assert zakladki["punktacja"].klikalna
    assert zakladki["review"].stan == NIEDOSTEPNY
    assert not zakladki["review"].klikalna


@pytest.mark.django_db
def test_wydawnictwo_zwarte_ma_zakladke_wydawca(importer_user):
    sesja = _sesja(importer_user, jest_wydawnictwem_zwartym=True)
    etykiety = {z.klucz: z.etykieta for z in zakladki_krokow(sesja, "zrodla")}
    assert etykiety["source"] == "Wydawca"


@pytest.mark.django_db
def test_patent_pomija_inne_zrodla_i_zrodlo(importer_user):
    sesja = _sesja(
        importer_user,
        status=Status.VERIFIED,
        rodzaj_rekordu=ImportSession.RodzajRekordu.PATENT,
    )
    kroki = kroki_importu(sesja, "authors")
    assert [z.klucz for z in kroki["zakladki"]] == [
        "dane",
        "verify",
        "authors",
        "punktacja",
        "review",
    ]
    assert kroki["wstecz_url"] == _url("verify", sesja)


@pytest.mark.django_db
def test_sesja_wzbogacania_ma_tylko_autorow(importer_user):
    sesja = _sesja(
        importer_user,
        status=Status.SOURCE_MATCHED,
        matched_data={KLUCZ: {"content_type_id": 1, "object_id": 1}},
    )
    kroki = kroki_importu(sesja, "authors")
    assert [z.klucz for z in kroki["zakladki"]] == ["authors", "dodanie"]
    assert kroki["wstecz_url"] is None


@pytest.mark.django_db
def test_niedopasowany_autor_to_czerwony_znacznik(importer_user):
    sesja = _sesja(importer_user, status=Status.SOURCE_MATCHED)
    baker.make(
        ImportedAuthor,
        session=sesja,
        order=0,
        family_name="Nowak",
        match_status=ImportedAuthor.MatchStatus.UNMATCHED,
    )
    zakladki = {z.klucz: z for z in zakladki_krokow(sesja, "authors")}
    assert zakladki["authors"].problem == "Są niedopasowani autorzy"
    assert zakladki["verify"].problem == ""


@pytest.mark.django_db
def test_problem_autorow_nie_dla_kroku_niedostepnego(importer_user):
    sesja = _sesja(importer_user)
    baker.make(
        ImportedAuthor,
        session=sesja,
        order=0,
        match_status=ImportedAuthor.MatchStatus.UNMATCHED,
    )
    zakladki = {z.klucz: z for z in zakladki_krokow(sesja, "zrodla")}
    assert zakladki["authors"].problem == ""


@pytest.mark.django_db
def test_wstecz_z_weryfikacji_do_innych_zrodel(importer_client, importer_user):
    sesja = _sesja(importer_user, matched_data={KLUCZ_ZRODLA_SPRAWDZONE: True})
    tresc = importer_client.get(
        _url("verify", sesja), HTTP_HX_REQUEST="true"
    ).content.decode()
    assert 'class="importer-kroki"' in tresc
    assert 'class="importer-pasek-akcji"' in tresc
    assert f'hx-get="{_url("zrodla", sesja)}"' in tresc
    assert "Porzuć import" in tresc
    assert "Krok 3" not in tresc


@pytest.mark.django_db
def test_pelna_strona_kroku_ma_zakladki(importer_client, importer_user):
    sesja = _sesja(importer_user)
    tresc = importer_client.get(_url("zrodla", sesja)).content.decode()
    assert 'aria-current="step"' in tresc
    assert 'data-krok="zrodla"' in tresc


@pytest.fixture
def sesja_zakonczona(importer_user):
    rekord = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Praca z CrossRef")
    sesja = _sesja(importer_user, status=Status.COMPLETED)
    sesja.created_record_content_type = ContentType.objects.get_for_model(rekord)
    sesja.created_record_id = rekord.pk
    sesja.save()
    return sesja


@pytest.mark.django_db
def test_sesja_zakonczona_wszystkie_kroki_do_podgladu(sesja_zakonczona):
    kroki = kroki_importu(sesja_zakonczona, "verify")
    assert kroki["tylko_do_odczytu"]
    assert {z.stan for z in kroki["zakladki"]} == {ZROBIONY}
    assert kroki["zakladki"][-1].klucz == "done"
    assert kroki["dalej_url"] == _url("source", sesja_zakonczona)


@pytest.mark.parametrize("krok", ["zrodla", "verify", "source", "punktacja"])
@pytest.mark.django_db
def test_sesja_zakonczona_krok_tylko_do_odczytu(
    importer_client, sesja_zakonczona, krok
):
    tresc = importer_client.get(
        _url(krok, sesja_zakonczona), HTTP_HX_REQUEST="true"
    ).content.decode()
    assert 'id="importer-podglad"' in tresc
    assert "Praca z CrossRef" in tresc
    assert "Porzuć import" not in tresc
    assert 'type="submit"' not in tresc


@pytest.mark.django_db
def test_sesja_zakonczona_autorzy_bez_akcji(importer_client, sesja_zakonczona):
    baker.make(
        ImportedAuthor,
        session=sesja_zakonczona,
        order=0,
        family_name="Nowak",
        match_status=ImportedAuthor.MatchStatus.UNMATCHED,
    )
    tresc = importer_client.get(
        _url("authors", sesja_zakonczona), HTTP_HX_REQUEST="true"
    ).content.decode()
    assert 'id="authors-table"' in tresc
    assert 'id="authors-confirm"' not in tresc
    assert "btn-delete-author" not in tresc
    assert 'id="authors-akcje"' not in tresc
    # Zakładka „Autorzy” bez czerwonego znacznika — import zakończony.
    assert "importer-kroki__krok--problem" not in tresc


@pytest.mark.django_db
def test_sesja_zakonczona_przeglad_bez_tworzenia(importer_client, sesja_zakonczona):
    tresc = importer_client.get(
        _url("review", sesja_zakonczona), HTTP_HX_REQUEST="true"
    ).content.decode()
    assert "Utwórz pracę" not in tresc
    assert "zmien-odpowiednik-pbn" not in tresc
    # „Dalej” prowadzi na ekran „Utworzono” zwykłym linkiem (pełna strona).
    assert f'href="{_url("done", sesja_zakonczona)}"' in tresc
