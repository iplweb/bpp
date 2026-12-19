"""FD 745: komparator udziałów PBN („Problemy PBN”) po angielsku.

Wersja polska ma zostać po polsku; teksty liczone w zadaniu Celery zapisują
się po polsku i tłumaczą dopiero przy wyświetlaniu.
"""

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import translation
from model_bakery import baker

from komparator_pbn_udzialy.models import BrakAutoraWPublikacji
from komparator_pbn_udzialy.tasks import (
    KOMUNIKAT_POSTEP,
    KOMUNIKAT_W_KOLEJCE,
    _komunikat,
    przetlumacz_komunikat,
)

URL_LISTY_2022_2025 = "/komparator-pbn-udzialy/2022-2025/"


def _pobierz(client, url, jezyk):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url)
    assert odpowiedz.status_code == 200, url
    return odpowiedz.content.decode("utf-8")


@pytest.fixture
def brak_autora(db):
    naukowiec = baker.make("pbn_api.Scientist", name="Jan", lastName="Kowalski")
    publikacja = baker.make("pbn_api.Publication", year=2024, title="Test article")
    oswiadczenie = baker.make(
        "pbn_api.OswiadczenieInstytucji",
        personId=naukowiec,
        publicationId=publikacja,
    )
    return BrakAutoraWPublikacji.objects.create(
        autor=None,
        pbn_scientist=naukowiec,
        oswiadczenie_instytucji=oswiadczenie,
        typ=BrakAutoraWPublikacji.TYP_BRAK_AUTORA_W_BPP,
    )


@pytest.mark.django_db
def test_lista_po_angielsku(client_with_group, brak_autora):
    tresc = _pobierz(client_with_group, URL_LISTY_2022_2025, "en")

    for tekst in (
        "PBN problems",
        "Missing authors",
        "All problems:",
        "Rebuild data",
        "Author does not exist in BPP",
        "Detected on",
        "publications from 2022–2025",
    ):
        assert tekst in tresc, tekst
    for tekst in (
        "Wszystkie problemy:",
        "Przebuduj dane",
        "Autor nie istnieje w BPP",
        "Data wykrycia",
        "Brak powiązania",
    ):
        assert tekst not in tresc, tekst


@pytest.mark.django_db
def test_lista_po_polsku(client_with_group, brak_autora):
    tresc = _pobierz(client_with_group, URL_LISTY_2022_2025, "pl")

    for tekst in (
        "Problemy PBN",
        "Wszystkie problemy:",
        "Przebuduj dane",
        "Autor nie istnieje w BPP",
        "publikacje z lat 2022–2025",
    ):
        assert tekst in tresc, tekst
    assert "Rebuild data" not in tresc


@pytest.mark.django_db
def test_szczegoly_brakujacego_autora_po_angielsku(client_with_group, brak_autora):
    url = reverse("komparator_pbn_udzialy:missing_autor_detail", args=[brak_autora.pk])
    tresc = _pobierz(client_with_group, url, "en")

    for tekst in (
        "Problem type",
        "Author does not exist in BPP",
        "PBN scientist",
        "Create author in BPP",
        "Back to the list",
    ):
        assert tekst in tresc, tekst
    # Same nagłówki: komentarze HTML w szablonie zostają po polsku.
    for tekst in ("<h3>Typ problemu</h3>", "<h3>Naukowiec PBN</h3>", "Utwórz autora"):
        assert tekst not in tresc, tekst


@pytest.mark.django_db
def test_przebudowa_i_status_zadania_po_angielsku(admin_client):
    tresc = _pobierz(admin_client, reverse("komparator_pbn_udzialy:rebuild"), "en")
    assert "Yes, rebuild the discrepancies" in tresc
    assert "Tak, przebuduj rozbieżności" not in tresc

    url = reverse("komparator_pbn_udzialy:task_status", args=["abc-123"])
    tresc = _pobierz(admin_client, url, "en")
    assert "Discrepancy rebuild status" in tresc
    assert "Task is waiting in the queue..." in tresc
    assert "Status przebudowy rozbieżności" not in tresc
    assert "Zadanie oczekuje w kolejce..." not in tresc


def test_komunikat_zadania_tlumaczony_przy_wyswietlaniu():
    """Zadanie zapisuje komunikat po polsku; widok API składa go w języku
    oglądającego — także z liczbami postępu."""
    status = {
        "status": "PROGRESS",
        **_komunikat(KOMUNIKAT_POSTEP, {"current": 10, "total": 20}),
    }
    assert status["message"] == "Przetwarzanie oświadczeń... (10 / 20)"

    with translation.override("en"):
        assert (
            przetlumacz_komunikat(status)["message"]
            == "Processing statements... (10 / 20)"
        )
        assert (
            przetlumacz_komunikat({"message": KOMUNIKAT_W_KOLEJCE})["message"]
            == "Task is waiting in the queue..."
        )
        # Treść wyjątku zostaje bez zmian.
        assert przetlumacz_komunikat({"message": "Boom"})["message"] == "Boom"

    with translation.override("pl"):
        wynik = przetlumacz_komunikat(status)
    assert wynik["message"] == "Przetwarzanie oświadczeń... (10 / 20)"
    assert "message_id" not in wynik
    assert "message_args" not in wynik
