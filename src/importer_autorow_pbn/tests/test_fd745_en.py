"""FD 745: importer autorów PBN po angielsku.

Wersja polska ma zostać po polsku. Angielskie asercje przechodzą dopiero
po wkompilowaniu tłumaczeń do ``django.mo``.
"""

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from model_bakery import baker

from importer_autorow_pbn.models import MatchCacheRebuildOperation


def _pobierz(client, url, jezyk):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url)
    assert odpowiedz.status_code == 200, url
    return odpowiedz.content.decode("utf-8")


@pytest.mark.django_db
def test_lista_po_angielsku(admin_client, create_scientist):
    create_scientist(mongoId="naukowiec-en", lastName="Kowalski", name="Jan")
    tresc = _pobierz(admin_client, reverse("importer_autorow_pbn:main"), "en")
    assert "PBN author importer" in tresc
    assert "PBN researchers without a counterpart in BPP" in tresc
    assert "Unassigned researchers:" in tresc
    assert "Create in BPP" in tresc
    assert "Nieprzypisani naukowcy" not in tresc
    assert "Utwórz w BPP" not in tresc
    assert "Ignoruj tego naukowca" not in tresc
    assert "Wystąpił błąd podczas" not in tresc


@pytest.mark.django_db
def test_lista_po_polsku(admin_client, create_scientist):
    create_scientist(mongoId="naukowiec-pl", lastName="Kowalski", name="Jan")
    tresc = _pobierz(admin_client, reverse("importer_autorow_pbn:main"), "pl")
    assert "Importer autorów PBN" in tresc
    assert "Nieprzypisani naukowcy:" in tresc
    assert "Utwórz w BPP" in tresc


@pytest.mark.django_db
def test_przebudowa_po_angielsku(admin_client):
    tresc = _pobierz(admin_client, reverse("importer_autorow_pbn:rebuild"), "en")
    assert "Match cache rebuild" in tresc
    assert "The cache has not been built yet" in tresc
    assert "Start the cache rebuild" in tresc
    assert "Cache nie został jeszcze zbudowany" not in tresc
    assert "Rozpocznij przebudowę" not in tresc


@pytest.mark.django_db
def test_przebudowa_po_polsku(admin_client):
    tresc = _pobierz(admin_client, reverse("importer_autorow_pbn:rebuild"), "pl")
    assert "Cache nie został jeszcze zbudowany" in tresc
    assert "Rozpocznij przebudowę cache'u" in tresc


@pytest.fixture
def operacja_w_toku():
    from django.utils import timezone

    wlasciciel = baker.make(get_user_model())
    return baker.make(
        MatchCacheRebuildOperation,
        owner=wlasciciel,
        started_on=timezone.now(),
        finished_on=None,
        total_scientists=5,
        processed_scientists=2,
        matches_found=1,
    )


@pytest.mark.django_db
def test_postep_po_angielsku(admin_client, operacja_w_toku):
    url = reverse("importer_autorow_pbn:rebuild_status", args=[operacja_w_toku.pk])
    tresc = _pobierz(admin_client, url, "en")
    assert "Rebuild in progress..." in tresc
    assert "2 / 5 researchers" in tresc
    assert "Przebudowa w toku" not in tresc
    assert "naukowców" not in tresc


@pytest.mark.django_db
def test_postep_po_polsku(admin_client, operacja_w_toku):
    url = reverse("importer_autorow_pbn:rebuild_status", args=[operacja_w_toku.pk])
    tresc = _pobierz(admin_client, url, "pl")
    assert "Przebudowa w toku..." in tresc
    assert "2 / 5 naukowców" in tresc
