"""FD 745: przemapowanie źródeł skasowanych w PBN po angielsku.

Wersja polska ma zostać po polsku. Angielskie asercje przechodzą dopiero
po wkompilowaniu tłumaczeń do ``django.mo``.
"""

import pytest
from django.conf import settings
from django.contrib.messages import get_messages
from django.urls import reverse
from model_bakery import baker


def _pobierz(client, url, jezyk):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url)
    assert odpowiedz.status_code == 200, url
    return odpowiedz.content.decode("utf-8")


def _zrodlo_skasowane(nazwa="Stara Gazeta"):
    journal = baker.make(
        "pbn_api.Journal",
        status="DELETED",
        title=nazwa,
        issn="",
        eissn="",
        websiteLink="",
    )
    return baker.make("bpp.Zrodlo", nazwa=nazwa, pbn_uid=journal)


@pytest.fixture
def zalogowany(client, redaktor):
    client.force_login(redaktor)
    return client


@pytest.mark.django_db
def test_lista_po_angielsku(zalogowany):
    _zrodlo_skasowane()
    tresc = _pobierz(
        zalogowany, reverse("przemapuj_zrodla_pbn:lista_skasowanych_zrodel"), "en"
    )
    assert "Sources deleted in PBN" in tresc
    assert "Number of deleted sources:" in tresc
    assert "Source name" in tresc
    assert "Liczba źródeł skasowanych" not in tresc
    assert "Nazwa źródła" not in tresc
    assert "Brak skasowanych" not in tresc


@pytest.mark.django_db
def test_lista_po_polsku(zalogowany):
    _zrodlo_skasowane()
    tresc = _pobierz(
        zalogowany, reverse("przemapuj_zrodla_pbn:lista_skasowanych_zrodel"), "pl"
    )
    assert "Źródła skasowane w PBN" in tresc
    assert "Liczba źródeł skasowanych:" in tresc
    assert "Nazwa źródła" in tresc


@pytest.mark.django_db
def test_przemapowanie_po_angielsku(zalogowany):
    zrodlo = _zrodlo_skasowane()
    url = reverse("przemapuj_zrodla_pbn:przemapuj_zrodlo", args=[zrodlo.pk])
    tresc = _pobierz(zalogowany, url, "en")
    assert "Source remapping" in tresc
    assert "Choose the target source" in tresc
    assert "Back to the list" in tresc
    assert "Wybierz źródło docelowe" not in tresc
    assert "Powrót do listy" not in tresc


@pytest.mark.django_db
def test_przemapowanie_po_polsku(zalogowany):
    zrodlo = _zrodlo_skasowane()
    url = reverse("przemapuj_zrodla_pbn:przemapuj_zrodlo", args=[zrodlo.pk])
    tresc = _pobierz(zalogowany, url, "pl")
    assert "Przemapowanie źródła" in tresc
    assert "Wybierz źródło docelowe" in tresc


@pytest.mark.django_db
def test_usuwanie_po_angielsku(zalogowany):
    zrodlo = _zrodlo_skasowane()
    url = reverse("przemapuj_zrodla_pbn:usun_zrodlo", args=[zrodlo.pk])
    tresc = _pobierz(zalogowany, url, "en")
    assert "Delete source" in tresc
    assert "Yes, delete the source" in tresc
    assert "This operation cannot be undone!" in tresc
    assert "Tak, usuń źródło" not in tresc
    assert "Tej operacji nie można cofnąć" not in tresc


@pytest.mark.django_db
def test_usuwanie_po_polsku(zalogowany):
    zrodlo = _zrodlo_skasowane()
    url = reverse("przemapuj_zrodla_pbn:usun_zrodlo", args=[zrodlo.pk])
    tresc = _pobierz(zalogowany, url, "pl")
    assert "Tak, usuń źródło" in tresc
    assert "Tej operacji nie można cofnąć!" in tresc


@pytest.mark.django_db
def test_komunikat_po_angielsku(zalogowany):
    """Komunikat z widoku (``messages``) też idzie po angielsku."""
    journal = baker.make("pbn_api.Journal", status="ACTIVE", title="Aktywna")
    zrodlo = baker.make("bpp.Zrodlo", nazwa="Aktywna", pbn_uid=journal)
    zalogowany.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    odpowiedz = zalogowany.get(
        reverse("przemapuj_zrodla_pbn:usun_zrodlo", args=[zrodlo.pk])
    )
    assert odpowiedz.status_code == 302
    komunikaty = [str(m) for m in get_messages(odpowiedz.wsgi_request)]
    assert komunikaty == ["This source is not deleted in PBN. It cannot be deleted."]
