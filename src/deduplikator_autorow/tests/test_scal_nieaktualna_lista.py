"""Scalanie przy nieaktualnej liście duplikatów (GlitchTip BPP-52).

Scalony duplikat trafia do kosza, więc ``CASCADE`` nie kasuje jego innych
par kandydatów. Zostawały na liście, a ich scalenie kończyło się
``Autor.DoesNotExist`` zgłaszanym do GlitchTipa.
"""

from unittest import mock

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Autor
from deduplikator_autorow.models import DuplicateCandidate
from deduplikator_autorow.utils import scal_autora
from deduplikator_autorow.views.merge import PODPOWIEDZ_NIEAKTUALNA_LISTA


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


def _para(scan, main, dup):
    return baker.make(
        DuplicateCandidate,
        scan_run=scan,
        main_autor=main,
        duplicate_autor=dup,
        status=DuplicateCandidate.Status.PENDING,
        confidence_score=100,
        confidence_percent=0.5,
    )


@pytest.mark.django_db
def test_scalenie_usuwa_inne_oczekujace_pary_duplikatu(autorzy, redaktor):
    glowny, inny_glowny, duplikat = autorzy
    scan = baker.make("deduplikator_autorow.DuplicateScanRun")
    scalana = _para(scan, glowny, duplikat)
    druga = _para(scan, inny_glowny, duplikat)
    duplikat_jako_glowny = _para(scan, duplikat, inny_glowny)
    niezwiazana = _para(scan, glowny, inny_glowny)

    wynik = scal_autora(glowny, duplikat, redaktor, skip_pbn=True)

    assert wynik["success"] is True
    zostaly = set(DuplicateCandidate.objects.values_list("pk", flat=True))
    assert scalana.pk in zostaly
    assert niezwiazana.pk in zostaly
    assert druga.pk not in zostaly
    assert duplikat_jako_glowny.pk not in zostaly


@pytest.mark.django_db
def test_widok_scalania_juz_scalonego_autora(
    client, autorzy, redaktor, wydawnictwo_ciagle, jednostka
):
    glowny, inny_glowny, duplikat = autorzy
    # Praca do przeniesienia — dzięki niej scalenie zostawia wpis w LogScalania.
    wydawnictwo_ciagle.dodaj_autora(duplikat, jednostka)
    client.force_login(redaktor)
    url = reverse("deduplikator_autorow:scal_autorow")

    res = client.post(
        url,
        {
            "main_autor_id": glowny.pk,
            "duplicate_autor_id": duplikat.pk,
            "skip_pbn": "true",
        },
    )
    assert res.json()["success"] is True
    assert not Autor.objects.filter(pk=duplikat.pk).exists()

    # Nieaktualna strona: ten sam duplikat w parze z innym autorem.
    with mock.patch(
        "deduplikator_autorow.views.merge.capture_exception"
    ) as capture_exception:
        res = client.post(
            url,
            {
                "main_autor_id": inny_glowny.pk,
                "duplicate_autor_id": duplikat.pk,
                "skip_pbn": "true",
            },
        )

    assert res.status_code == 404
    blad = res.json()["error"]
    assert f"(ID {duplikat.pk}) został już scalony z autorem" in blad
    assert f"(ID {glowny.pk})" in blad
    assert PODPOWIEDZ_NIEAKTUALNA_LISTA in blad
    capture_exception.assert_not_called()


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
def test_migracja_usuwa_pary_z_autorami_w_koszu(autorzy):
    import importlib

    from django.apps import apps

    migracja = importlib.import_module(
        "deduplikator_autorow.migrations.0014_usun_pary_z_autorami_w_koszu"
    )
    glowny, inny_glowny, w_koszu = autorzy
    scan = baker.make("deduplikator_autorow.DuplicateScanRun")
    zywa = _para(scan, glowny, inny_glowny)
    osierocona = _para(scan, glowny, w_koszu)
    osierocona_glowny = _para(scan, w_koszu, inny_glowny)
    stary_scan = baker.make("deduplikator_autorow.DuplicateScanRun")
    scalona = _para(stary_scan, glowny, w_koszu)
    scalona.status = DuplicateCandidate.Status.MERGED
    scalona.save()
    w_koszu.delete()

    migracja.usun_pary_z_autorami_w_koszu(apps, None)

    zostaly = set(DuplicateCandidate.objects.values_list("pk", flat=True))
    assert zostaly == {zywa.pk, scalona.pk}
    assert osierocona.pk not in zostaly
    assert osierocona_glowny.pk not in zostaly
