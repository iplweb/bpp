"""Zakładki kroków kreatora importu i jednolity pasek akcji (kroki.py)."""

import re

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
        "klasyfikacja",
        "source",
        "authors",
        "punktacja",
        "review",
    ]
    assert _stany(zakladki) == {
        "dane": ZROBIONY,
        "zrodla": DO_ZROBIENIA,
        "verify": NIEDOSTEPNY,
        "klasyfikacja": NIEDOSTEPNY,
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
        "klasyfikacja",
        "authors",
        "punktacja",
        "review",
    ]
    assert kroki["wstecz_url"] == _url("klasyfikacja", sesja)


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
    kroki = kroki_importu(sesja_zakonczona, "klasyfikacja")
    assert kroki["tylko_do_odczytu"]
    assert {z.stan for z in kroki["zakladki"]} == {ZROBIONY}
    assert kroki["zakladki"][-1].klucz == "done"
    assert kroki["dalej_url"] == _url("source", sesja_zakonczona)


@pytest.mark.parametrize(
    "krok", ["zrodla", "verify", "klasyfikacja", "source", "punktacja"]
)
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


@pytest.mark.django_db
def test_dane_pracy_od_razu_prowadza_do_klasyfikacji(importer_client, importer_user):
    sesja = _sesja(importer_user, matched_data={KLUCZ_ZRODLA_SPRAWDZONE: True})
    zakladki = {z.klucz: z for z in zakladki_krokow(sesja, "verify")}
    assert zakladki["verify"].stan == ZROBIONY
    assert zakladki["klasyfikacja"].stan == DO_ZROBIENIA

    dane = importer_client.get(
        _url("verify", sesja), HTTP_HX_REQUEST="true"
    ).content.decode()
    assert 'name="rodzaj_rekordu"' not in dane
    assert f'href="{_url("klasyfikacja", sesja)}"' in dane

    formularz = importer_client.get(
        _url("klasyfikacja", sesja), HTTP_HX_REQUEST="true"
    ).content.decode()
    assert 'name="rodzaj_rekordu"' in formularz
    assert f'hx-post="{_url("verify", sesja)}"' in formularz


@pytest.mark.django_db
def test_bledny_formularz_klasyfikacji_wraca_do_klasyfikacji(
    importer_client, importer_user
):
    sesja = _sesja(importer_user, matched_data={KLUCZ_ZRODLA_SPRAWDZONE: True})
    odp = importer_client.post(_url("verify", sesja), {}, HTTP_HX_REQUEST="true")
    assert odp["HX-Push-Url"] == _url("klasyfikacja", sesja)
    assert 'name="rodzaj_rekordu"' in odp.content.decode()


@pytest.mark.django_db
def test_sesja_zakonczona_pola_wylaczone(importer_client, sesja_zakonczona):
    """Pola (także select2) mają atrybut disabled, nie tylko fieldset."""
    tresc = importer_client.get(
        _url("source", sesja_zakonczona), HTTP_HX_REQUEST="true"
    ).content.decode()
    assert re.search(r'<select name="zrodlo"[^>]*disabled', tresc)


@pytest.mark.django_db
def test_sesja_zakonczona_wiersz_autora_nie_otwiera_edycji(
    importer_client, sesja_zakonczona
):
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
    assert 'class="author-row-clickable' not in tresc
    assert "cursor:pointer" not in tresc


@pytest.mark.django_db
def test_sesja_zakonczona_bez_propozycji_crossref(importer_client, importer_user):
    sesja = _sesja(importer_user, "PBN", status=Status.COMPLETED)
    tresc = importer_client.get(
        _url("verify", sesja), HTTP_HX_REQUEST="true"
    ).content.decode()
    assert "Pobierz z CrossRef" not in tresc


@pytest.mark.django_db
def test_akcje_autorow_pod_tabela_zwyklej_wielkosci(importer_client, importer_user):
    sesja = _sesja(importer_user, status=Status.SOURCE_MATCHED)
    baker.make(
        ImportedAuthor,
        session=sesja,
        order=0,
        family_name="Nowak",
        match_status=ImportedAuthor.MatchStatus.UNMATCHED,
    )
    tresc = importer_client.get(
        _url("authors", sesja), HTTP_HX_REQUEST="true"
    ).content.decode()
    assert tresc.index('id="authors-table"') < tresc.index('id="authors-akcje"')
    akcje = tresc[tresc.index('id="authors-akcje"') :]
    akcje = akcje[: akcje.index("</div>")]
    assert "small" not in akcje and "tiny" not in akcje


@pytest.mark.parametrize(
    "status,etap,biezacy",
    [
        (Status.FETCHING, "", "dane"),
        (Status.CREATING, "", "tworzenie"),
        (Status.IMPORT_FAILED, "create", "tworzenie"),
        (Status.IMPORT_FAILED, "fetch", "dane"),
    ],
)
@pytest.mark.django_db
def test_strona_statusu_zadania_ma_zakladki(
    importer_client, importer_user, status, etap, biezacy
):
    sesja = _sesja(importer_user, status=status, last_failed_stage=etap)
    tresc = importer_client.get(_url("task-status", sesja)).content.decode()
    assert 'id="importer-zakladki-statusu"' in tresc
    assert re.search(
        rf'data-krok="{biezacy}"\s*data-indeks="\d+">\s*'
        r'<span class="importer-kroki__nieaktywny"\s*'
        r'aria-current="step"',
        tresc,
    )
    # Strona statusu nie ma #importer-wizard — zakładki bez hx-get.
    assert 'hx-target="#importer-wizard"' not in tresc.split("importer-kroki")[1]
    if status == Status.IMPORT_FAILED:
        assert "importer-kroki__krok--problem" in tresc


@pytest.mark.django_db
def test_zakladki_maja_indeksy_do_kierunku_przejscia(importer_client, importer_user):
    """przejscia_krokow.js liczy kierunek z `data-indeks` bieżącej zakładki."""
    sesja = _sesja(importer_user, matched_data={KLUCZ_ZRODLA_SPRAWDZONE: True})
    tresc = importer_client.get(_url("klasyfikacja", sesja)).content.decode()
    assert f'data-sesja="{sesja.pk}"' in tresc
    assert re.search(
        r'importer-kroki__krok--biezacy"\s*data-krok="klasyfikacja"\s*'
        r'data-indeks="3"',
        tresc,
    )
    assert "przejscia_krokow.js" in tresc
    # Dawne „wjeżdżanie od spodu” (translateY) zastąpione przejściem poziomym.
    assert "wizardFadeIn" not in tresc
