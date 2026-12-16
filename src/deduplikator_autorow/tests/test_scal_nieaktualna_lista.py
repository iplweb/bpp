"""Scalanie przy nieaktualnej liście duplikatów (GlitchTip BPP-52).

Autor trafia do kosza (soft-delete), więc ``CASCADE`` nie kasuje jego par
kandydatów. Zostawały na liście, a ich scalenie kończyło się
``Autor.DoesNotExist`` zgłaszanym do GlitchTipa.
"""

import importlib
from unittest import mock

import pytest
from django.contrib.auth.models import Group
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse
from django_softdelete.signals import post_soft_delete
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Autor
from deduplikator_autorow import receivers
from deduplikator_autorow.models import DuplicateCandidate, LogScalania
from deduplikator_autorow.utils import scal_autora
from deduplikator_autorow.utils.merge import BLAD_DUPLIKAT_JUZ_W_KOSZU
from deduplikator_autorow.views.merge import PODPOWIEDZ_NIEAKTUALNA_LISTA

MIGRACJA = "0014_usun_pary_z_autorami_w_koszu"
ODBIORNIK = "deduplikator_autorow.usun_pary_autora_z_kosza"


@pytest.fixture
def redaktor(db):
    user = baker.make("bpp.BppUser", is_active=True)
    grp, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    user.groups.add(grp)
    return user


@pytest.fixture
def autorzy(autor_maker, tytuly):
    return (
        autor_maker(imiona="Jan", nazwisko="Kowalski"),
        autor_maker(imiona="Janusz", nazwisko="Kowalski"),
        autor_maker(imiona="J.", nazwisko="Kowalski"),
    )


@pytest.fixture
def scan(db):
    return baker.make("deduplikator_autorow.DuplicateScanRun")


def _para(scan, main, dup, scan_mode="pbn"):
    return baker.make(
        DuplicateCandidate,
        scan_run=scan,
        main_autor=main,
        duplicate_autor=dup,
        scan_mode=scan_mode,
        status=DuplicateCandidate.Status.PENDING,
        confidence_score=100,
        confidence_percent=0.5,
    )


def _scal(client, main, dup):
    return client.post(
        reverse("deduplikator_autorow:scal_autorow"),
        {"main_autor_id": main.pk, "duplicate_autor_id": dup.pk, "skip_pbn": "true"},
    )


def _oczekujace():
    return DuplicateCandidate.objects.filter(status=DuplicateCandidate.Status.PENDING)


def _do_kosza_bez_odbiornika(autor):
    """Stan sprzed poprawki: autor w koszu, jego pary zostają."""
    post_soft_delete.disconnect(sender=Autor, dispatch_uid=ODBIORNIK)
    try:
        autor.delete()
    finally:
        post_soft_delete.connect(
            receivers.usun_pary_autora_z_kosza, sender=Autor, dispatch_uid=ODBIORNIK
        )


@pytest.mark.django_db
def test_scalenie_oznacza_pare_i_usuwa_pozostale(autorzy, redaktor, scan):
    glowny, inny, duplikat = autorzy
    scalana_pbn = _para(scan, glowny, duplikat, "pbn")
    scalana_general = _para(scan, glowny, duplikat, "general")
    druga = _para(scan, inny, duplikat)
    odwrotna = _para(scan, duplikat, inny)
    niezwiazana = _para(scan, glowny, inny)

    wynik = scal_autora(glowny, duplikat, redaktor, skip_pbn=True)

    assert wynik["success"] is True
    for para in (scalana_pbn, scalana_general):
        para.refresh_from_db()
        assert para.status == DuplicateCandidate.Status.MERGED
        assert para.reviewed_by == redaktor
    assert not DuplicateCandidate.objects.filter(pk__in=[druga.pk, odwrotna.pk])
    assert list(_oczekujace()) == [niezwiazana]


@pytest.mark.django_db
def test_scal_wszystkie_bez_candidate_id(client, autorzy, redaktor, scan):
    """„Scal wszystkie” nie wysyła ``candidate_id`` — para i tak jest scalona."""
    glowny, inny, duplikat = autorzy
    _para(scan, glowny, duplikat)
    _para(scan, glowny, inny)
    client.force_login(redaktor)

    for dup in (duplikat, inny):
        assert _scal(client, glowny, dup).json()["success"] is True

    assert not _oczekujace().exists()
    scalone = DuplicateCandidate.objects.filter(status=DuplicateCandidate.Status.MERGED)
    assert scalone.count() == 2


@pytest.mark.django_db
def test_usuniecie_autora_usuwa_jego_pary(autorzy, scan):
    """„Usuń autora” / kosz w adminie — ta sama luka co przy scalaniu."""
    glowny, inny, usuwany = autorzy
    _para(scan, glowny, usuwany)
    _para(scan, usuwany, inny)
    zostaje = _para(scan, glowny, inny)

    usuwany.delete()

    assert list(DuplicateCandidate.objects.all()) == [zostaje]


@pytest.mark.django_db
def test_widok_scalania_juz_scalonego_autora(client, autorzy, redaktor):
    glowny, inny, duplikat = autorzy  # duplikat bez prac i dyscyplin
    client.force_login(redaktor)
    assert _scal(client, glowny, duplikat).json()["success"] is True
    assert not Autor.objects.filter(pk=duplikat.pk).exists()

    # Nieaktualna strona: ten sam duplikat w parze z innym autorem.
    with mock.patch("deduplikator_autorow.views.merge.capture_exception") as cap:
        res = _scal(client, inny, duplikat)

    assert res.status_code == 404
    blad = res.json()["error"]
    assert f"(ID {duplikat.pk}) został już scalony z autorem" in blad
    assert f"(ID {glowny.pk})" in blad
    assert PODPOWIEDZ_NIEAKTUALNA_LISTA in blad
    cap.assert_not_called()


@pytest.mark.django_db
def test_widok_stare_scalenie_nie_tlumaczy_nowego_usuniecia(client, autorzy, redaktor):
    """Autor scalony, przywrócony z kosza, potem usunięty już bez scalania."""
    glowny, inny, duplikat = autorzy
    client.force_login(redaktor)
    assert _scal(client, glowny, duplikat).json()["success"] is True
    # Bez przesuwania czasu: przywrócenie i usunięcie zaraz po scaleniu.
    Autor.deleted_objects.get(pk=duplikat.pk).restore(user=redaktor)
    Autor.objects.get(pk=duplikat.pk).delete()

    blad = _scal(client, inny, duplikat).json()["error"]

    assert f"(ID {duplikat.pk}) jest w koszu" in blad
    assert "został już scalony" not in blad


@pytest.mark.django_db
def test_widok_scalania_autor_nie_istnieje(client, autorzy, redaktor):
    glowny = autorzy[0]
    client.force_login(redaktor)

    res = client.post(
        reverse("deduplikator_autorow:scal_autorow"),
        {"main_autor_id": glowny.pk, "duplicate_autor_id": 999999999},
    )

    assert res.status_code == 404
    blad = res.json()["error"]
    assert "Nie znaleziono autora o ID 999999999." in blad
    assert PODPOWIEDZ_NIEAKTUALNA_LISTA in blad


@pytest.mark.django_db
def test_wyscig_dwoch_scalen_bez_zgloszenia(autorzy, redaktor):
    """Duplikat trafił do kosza między odczytem w widoku a scaleniem."""
    glowny, inny, duplikat = autorzy
    nieaktualny = Autor.objects.get(pk=duplikat.pk)
    assert scal_autora(inny, duplikat, redaktor, skip_pbn=True)["success"] is True

    with mock.patch("deduplikator_autorow.utils.merge.capture_exception") as cap:
        wynik = scal_autora(glowny, nieaktualny, redaktor, skip_pbn=True)

    assert wynik["success"] is False
    assert wynik["error"] == BLAD_DUPLIKAT_JUZ_W_KOSZU
    cap.assert_not_called()


@pytest.mark.django_db
def test_migracja_usuwa_pary_z_autorami_w_koszu(autorzy, scan):
    migracja = importlib.import_module(f"deduplikator_autorow.migrations.{MIGRACJA}")
    glowny, inny, w_koszu = autorzy
    zywa = _para(scan, glowny, inny)
    _para(scan, glowny, w_koszu)
    _para(scan, w_koszu, inny)
    stary_scan = baker.make("deduplikator_autorow.DuplicateScanRun")
    scalona = _para(stary_scan, glowny, w_koszu)
    DuplicateCandidate.objects.filter(pk=scalona.pk).update(
        status=DuplicateCandidate.Status.MERGED
    )
    _do_kosza_bez_odbiornika(w_koszu)
    assert DuplicateCandidate.objects.count() == 4

    historyczne = (
        MigrationExecutor(connection)
        .loader.project_state(("deduplikator_autorow", MIGRACJA))
        .apps
    )
    migracja.usun_pary_z_autorami_w_koszu(historyczne, None)

    zostaly = set(DuplicateCandidate.objects.values_list("pk", flat=True))
    assert zostaly == {zywa.pk, scalona.pk}


@pytest.mark.django_db
def test_widok_stare_scalenie_bez_wpisu_zbiorczego(
    client, autorzy, redaktor, wydawnictwo_ciagle, jednostka
):
    """Scalenia sprzed poprawki mają tylko wpisy o przeniesieniu prac."""
    glowny, inny, duplikat = autorzy
    wydawnictwo_ciagle.dodaj_autora(duplikat, jednostka)
    client.force_login(redaktor)
    assert _scal(client, glowny, duplikat).json()["success"] is True
    LogScalania.objects.filter(operation_type="AUTHOR_DELETED").delete()
    assert LogScalania.objects.exists()

    blad = _scal(client, inny, duplikat).json()["error"]

    assert f"(ID {duplikat.pk}) został już scalony z autorem" in blad


@pytest.mark.django_db
def test_scalenie_tworzy_jeden_wpis_zbiorczy(
    autorzy, redaktor, wydawnictwo_ciagle, jednostka
):
    glowny, _, duplikat = autorzy
    wydawnictwo_ciagle.dodaj_autora(duplikat, jednostka)

    assert scal_autora(glowny, duplikat, redaktor, skip_pbn=True)["success"]

    zbiorcze = LogScalania.objects.filter(operation_type="AUTHOR_DELETED")
    assert zbiorcze.count() == 1
    assert zbiorcze.get().publications_transferred == 1
    assert LogScalania.objects.filter(operation_type="PUBLICATION_TRANSFER").exists()


@pytest.mark.django_db
def test_scalenie_do_autora_glownego_z_kosza(
    autorzy, redaktor, wydawnictwo_ciagle, jednostka, scan
):
    """Główny trafił do kosza między odczytem w widoku a scaleniem."""
    glowny, _, duplikat = autorzy
    wydawnictwo_ciagle.dodaj_autora(duplikat, jednostka)
    nieaktualny_glowny = Autor.objects.get(pk=glowny.pk)
    glowny.delete()

    wynik = scal_autora(nieaktualny_glowny, duplikat, redaktor, skip_pbn=True)

    assert wynik["success"] is False
    assert wynik["error"] == BLAD_DUPLIKAT_JUZ_W_KOSZU
    assert Autor.objects.filter(pk=duplikat.pk).exists()
    assert wydawnictwo_ciagle.autorzy_set.filter(autor=duplikat).exists()
