"""FD#743: przycisk „Importuj następną pracę” na listach paczek („Import
wielu DOI”, „Import wielu prac” z BibTeX) i na ekranie końcowym kreatora.

Przycisk otwiera w kreatorze pierwszą od góry pracę, która czeka na
redaktora — bez wracania do listy i szukania, gdzie się skończyło.
"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker

from importer_publikacji.models import (
    ImportSession,
    MultipleWorksImport,
    MultipleWorksImportEntry,
)
from importer_publikacji.views.wizard import nastepny_wpis

S = ImportSession.Status

WPIS = """@article{a,
  title = {Praca do zaimportowania},
  author = {Kowalski, Jan},
  year = {2021},
}"""


def _url_nastepna(batch):
    return reverse("importer_publikacji:batch-next", kwargs={"batch_id": batch.pk})


def _url_paczki(batch):
    return reverse("importer_publikacji:batch-detail", kwargs={"batch_id": batch.pk})


def _wpis(batch, order, status=None, **kwargs):
    session = None
    if status is not None:
        session = baker.make(ImportSession, status=status, provider_name="BibTeX")
    pola = {"raw_bibtex": WPIS, "skipped": False, "parse_error": ""} | kwargs
    return baker.make(
        MultipleWorksImportEntry,
        parent=batch,
        order=order,
        session=session,
        **pola,
    )


@pytest.mark.django_db
def test_nastepna_pomija_zrobione_pominiete_uszkodzone_bledy_i_trwajace():
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    _wpis(batch, 0, S.COMPLETED)
    _wpis(batch, 1, skipped=True)
    _wpis(batch, 2, parse_error="zepsute")
    _wpis(batch, 3, S.IMPORT_FAILED)  # ma własny przycisk „Ponów”
    trwa = _wpis(batch, 4, S.FETCHING)
    trwa.session.modified = timezone.now()
    trwa.session.save()
    oczekuje = _wpis(batch, 5)
    _wpis(batch, 6)

    assert nastepny_wpis(batch) == oczekuje


@pytest.mark.django_db
def test_nastepna_wybiera_prace_w_kreatorze_przed_pozniejsza_oczekujaca():
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    w_kreatorze = _wpis(batch, 0, S.AUTHORS_MATCHED)
    _wpis(batch, 1)

    assert nastepny_wpis(batch) == w_kreatorze


@pytest.mark.django_db
def test_nastepna_pomija_prace_anulowana_w_kreatorze():
    """„Anuluj” w kreatorze = rezygnacja z pracy; przycisk nie otwiera jej
    od zera (ręczne „Importuj” w wierszu zostaje)."""
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    _wpis(batch, 0, S.CANCELLED)
    oczekuje = _wpis(batch, 1)

    assert nastepny_wpis(batch) == oczekuje


@pytest.mark.django_db
def test_nastepna_pomija_zawieszona_sesje(settings):
    settings.IMPORTER_STALL_TIMEOUT = 0
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    zawieszony = _wpis(batch, 0, S.FETCHING)
    ImportSession.objects.filter(pk=zawieszony.session.pk).update(
        modified=timezone.now() - timedelta(hours=1)
    )
    oczekuje = _wpis(batch, 1)

    assert nastepny_wpis(batch) == oczekuje


@pytest.mark.django_db
def test_drugie_klikniecie_nie_zaklada_drugiej_sesji(importer_client):
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    wpis = _wpis(batch, 0)

    importer_client.post(_url_nastepna(batch))
    wpis.refresh_from_db()
    pierwsza = wpis.session
    resp = importer_client.post(_url_nastepna(batch))

    wpis.refresh_from_db()
    assert wpis.session == pierwsza
    assert ImportSession.objects.count() == 1
    assert resp["Location"] == pierwsza.get_continue_url()


@pytest.mark.django_db
def test_nastepna_gdy_wszystko_zrobione_to_none():
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    _wpis(batch, 0, S.COMPLETED)
    _wpis(batch, 1, skipped=True)

    assert nastepny_wpis(batch) is None


@pytest.mark.django_db
def test_doi_pomija_wpisy_w_kolejce_pobierania_w_tle(importer_user):
    batch = baker.make(
        MultipleWorksImport, provider_name="CrossRef", created_by=importer_user
    )
    _wpis(batch, 0)  # w kolejce — pobierze je zadanie w tle
    pobrany = _wpis(batch, 1, S.FETCHED)

    assert nastepny_wpis(batch) == pobrany


@pytest.mark.django_db
def test_doi_przerwane_pobieranie_bierze_wpis_bez_danych(importer_user, settings):
    settings.IMPORTER_STALL_TIMEOUT = 60
    batch = baker.make(
        MultipleWorksImport, provider_name="CrossRef", created_by=importer_user
    )
    niepobrany = _wpis(batch, 0)
    MultipleWorksImport.objects.filter(pk=batch.pk).update(
        modified=timezone.now() - timedelta(hours=1)
    )
    batch.refresh_from_db()

    assert nastepny_wpis(batch) == niepobrany


@pytest.mark.django_db
def test_post_startuje_import_pierwszej_oczekujacej(importer_client, importer_user):
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    _wpis(batch, 0, skipped=True)
    wpis = _wpis(batch, 1)

    resp = importer_client.post(_url_nastepna(batch))

    wpis.refresh_from_db()
    assert wpis.session is not None
    assert resp.status_code == 302
    assert resp["Location"] == reverse(
        "importer_publikacji:task-status", kwargs={"session_id": wpis.session.pk}
    )


@pytest.mark.django_db
def test_post_kontynuuje_prace_w_kreatorze_bez_nowej_sesji(importer_client):
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    wpis = _wpis(batch, 0, S.VERIFIED)

    resp = importer_client.post(_url_nastepna(batch))

    assert ImportSession.objects.count() == 1
    assert resp["Location"] == wpis.session.get_continue_url()


@pytest.mark.django_db
def test_post_bez_pracy_do_zrobienia_wraca_do_paczki(importer_client):
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    _wpis(batch, 0, skipped=True)

    resp = importer_client.post(_url_nastepna(batch))

    assert resp.status_code == 302
    assert resp["Location"] == _url_paczki(batch)
    assert ImportSession.objects.count() == 0


@pytest.mark.django_db
def test_get_nie_startuje_importu(importer_client):
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    _wpis(batch, 0)

    resp = importer_client.get(_url_nastepna(batch))

    assert resp.status_code == 405
    assert ImportSession.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize("dostawca", ["BibTeX", "CrossRef"])
def test_listy_paczek_pokazuja_przycisk_tylko_gdy_jest_co_robic(
    importer_client, importer_user, dostawca
):
    batch = baker.make(
        MultipleWorksImport, provider_name=dostawca, created_by=importer_user
    )
    wpis = _wpis(batch, 0, S.FETCHED)

    tresc = importer_client.get(_url_paczki(batch)).content.decode()
    assert "Importuj następną pracę" in tresc
    assert f'action="{_url_nastepna(batch)}"' in tresc

    wpis.skipped = True
    wpis.save()
    tresc = importer_client.get(_url_paczki(batch)).content.decode()
    assert "Importuj następną pracę" not in tresc


@pytest.mark.django_db
def test_ekran_koncowy_kreatora_ma_przycisk_do_kolejnej_pracy(importer_client):
    batch = baker.make(MultipleWorksImport, provider_name="BibTeX")
    gotowy = _wpis(batch, 0, S.COMPLETED)
    nastepny = _wpis(batch, 1)
    url_konca = reverse(
        "importer_publikacji:done", kwargs={"session_id": gotowy.session.pk}
    )

    tresc = importer_client.get(url_konca).content.decode()
    assert "Importuj następną pracę" in tresc
    assert f'action="{_url_nastepna(batch)}"' in tresc
    assert "Wróć do paczki" in tresc

    # Ostatnia praca paczki — przycisku nie ma, zostaje „Wróć do paczki”.
    nastepny.skipped = True
    nastepny.save()
    tresc = importer_client.get(url_konca).content.decode()
    assert "Importuj następną pracę" not in tresc
    assert "Wróć do paczki" in tresc
