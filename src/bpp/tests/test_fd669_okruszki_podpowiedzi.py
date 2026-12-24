"""FD 669: okruszki i podpowiedzi w polach (placeholder) po angielsku."""

import pytest
from django.conf import settings
from django.urls import reverse


def _pobierz(client, url, jezyk="en"):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url, follow=True)
    assert odpowiedz.status_code == 200, url
    return odpowiedz.content.decode("utf-8")


@pytest.mark.django_db
def test_okruszek_ewaluacja_po_angielsku(admin_client, uczelnia):
    tresc = _pobierz(admin_client, reverse("raport_slotow:index"))
    assert "<li>evaluation</li>" in tresc
    assert "<li>ewaluacja</li>" not in tresc


@pytest.mark.django_db
def test_okruszek_ewaluacja_po_polsku(admin_client, uczelnia):
    tresc = _pobierz(admin_client, reverse("raport_slotow:index"), "pl")
    assert "<li>ewaluacja</li>" in tresc


@pytest.mark.django_db
def test_podpowiedzi_wydruku_oswiadczen_po_angielsku(admin_client, uczelnia):
    tresc = _pobierz(admin_client, reverse("oswiadczenia:wydruk"))
    assert 'placeholder="Search author..."' in tresc
    assert 'placeholder="Search title..."' in tresc
    assert "Szukaj autora" not in tresc


@pytest.mark.django_db
def test_podpowiedzi_kolejki_pbn_po_angielsku(admin_client, uczelnia):
    tresc = _pobierz(admin_client, reverse("pbn_export_queue:export-queue-list"))
    assert 'placeholder="Year from"' in tresc
    assert 'placeholder="Year to"' in tresc
    assert 'placeholder="Rok od"' not in tresc


@pytest.mark.django_db
def test_podpowiedzi_kolejki_pbn_po_polsku(admin_client, uczelnia):
    tresc = _pobierz(
        admin_client, reverse("pbn_export_queue:export-queue-list"), "pl"
    )
    assert 'placeholder="Rok od"' in tresc


@pytest.mark.django_db
def test_liczba_n_jako_n_number(admin_client, uczelnia):
    """Termin z angielskich materiałów ewaluacyjnych: „N number”."""
    tresc = _pobierz(admin_client, "/")
    assert "N number" in tresc
    assert "number N" not in tresc
    assert "Number N" not in tresc
