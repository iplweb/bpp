"""FD 745: strony główne sekcji „Komparator PBN” po angielsku.

Wersja polska (domyślna) ma zostać po polsku.
"""

import pytest
from django.conf import settings
from django.urls import reverse
from model_bakery import baker

from bpp.models import Uczelnia


def _pobierz(client, widok, jezyk):
    url = reverse(f"komparator_pbn:{widok}")
    if widok == "main":
        # Okres w adresie, żeby nagłówek okresu był przewidywalny.
        url = f"{url}2022-2025/"
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url)
    assert odpowiedz.status_code == 200, url
    return odpowiedz.content.decode("utf-8")


STRONA_GLOWNA = (
    # (angielski, polski)
    ("Publication statistics", "Statystyki publikacji"),
    ("Show in the editing module", "Pokaż w module redagowania"),
    ("Evaluation period: 2022 - 2025", "Okres ewaluacyjny: 2022 - 2025"),
    ("Go to PBN data download", "Przejdź do pobierania danych z PBN"),
    ("Duplicate authors", "Zduplikowani autorzy"),
    ("Go to source remapping", "Przejdź do przemapowania źródeł"),
    ("Total number of discrepancies: 0", "Całkowita liczba rozbieżności: 0"),
)

BPP_BEZ_PBN = (
    ("Publication type:", "Typ publikacji:"),
    ("Journal articles", "Wydawnictwa ciągłe"),
    ("Back to main page", "Powrót do głównej"),
    ("No results", "Brak wyników"),
    (
        "All BPP statements have already been sent to PBN",
        "Wszystkie oświadczenia BPP zostały już wysłane do PBN",
    ),
)

PBN_BEZ_BPP = (
    ("PBN statements missing in BPP", "PBN oświadczenia nieistniejące w BPP"),
    ("Back to main page", "Powrót do głównej"),
    ("No results", "Brak wyników"),
    (
        "All PBN statements have matching publications in BPP.",
        "Wszystkie oświadczenia PBN mają odpowiadające publikacje w BPP.",
    ),
)


@pytest.fixture
def uczelnia_komparatora():
    return baker.make(Uczelnia, nazwa="Test University")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "widok,teksty",
    [
        ("main", STRONA_GLOWNA),
        ("bpp_missing_in_pbn", BPP_BEZ_PBN),
        ("pbn_missing_in_bpp", PBN_BEZ_BPP),
    ],
)
def test_komparator_pbn_po_angielsku(admin_client, uczelnia_komparatora, widok, teksty):
    tresc = _pobierz(admin_client, widok, "en")
    for angielski, polski in teksty:
        assert angielski in tresc
        assert polski not in tresc


@pytest.mark.django_db
@pytest.mark.parametrize(
    "widok,teksty",
    [
        ("main", STRONA_GLOWNA),
        ("bpp_missing_in_pbn", BPP_BEZ_PBN),
        ("pbn_missing_in_bpp", PBN_BEZ_BPP),
    ],
)
def test_komparator_pbn_po_polsku(admin_client, uczelnia_komparatora, widok, teksty):
    tresc = _pobierz(admin_client, widok, "pl")
    for angielski, polski in teksty:
        assert polski in tresc
        assert angielski not in tresc


@pytest.mark.django_db
def test_pasek_okresu_po_angielsku(admin_client, uczelnia_komparatora):
    """Etykieta paska wyboru okresu (ewaluacja_common) była wpisana na sztywno."""
    assert "</i> Okres ewaluacji" not in _pobierz(admin_client, "main", "en")
    assert "</i> Evaluation period" in _pobierz(admin_client, "main", "en")
    assert "</i> Okres ewaluacji" in _pobierz(admin_client, "main", "pl")
