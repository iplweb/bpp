"""FD 669: strona /licencje/ po angielsku (cookie ``en``).

Interfejs strony jest tłumaczony, treść licencji i spis składników
z pliku zostają bez zmian.
"""

import pytest
from django.conf import settings
from django.urls import reverse

from bpp.tests.test_views.test_licencje import PRZYKLADOWY_SPIS


@pytest.fixture
def spis_licencji(tmp_path, settings):
    plik = tmp_path / "THIRD_PARTY_LICENSES.txt"
    plik.write_text(PRZYKLADOWY_SPIS, encoding="utf-8")
    settings.BPP_THIRD_PARTY_LICENSES_PATH = str(plik)
    return plik


def _pobierz(client, jezyk):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    res = client.get(reverse("licencje"))
    assert res.status_code == 200
    return res.content.decode("utf-8")


@pytest.mark.django_db
def test_licencje_po_angielsku(client, spis_licencji):
    tresc = _pobierz(client, "en")

    for tekst in [
        "<h1>Licences</h1>",
        "BPP licence",
        "Trademarks",
        "Third-party software",
        "Download as a text file (THIRD_PARTY_LICENSES.txt)",
        "Licence texts",
        "licence text:",
        "Licence text #1",
        "Applies to:",
    ]:
        assert tekst in tresc, tekst

    for tekst in [
        "Licencja BPP",
        "Znaki towarowe",
        "Pobierz jako plik tekstowy",
        "Teksty licencji",
        "Dotyczy:",
    ]:
        assert tekst not in tresc, tekst

    # Treść licencji i spis składników z pliku zostają jak w pliku.
    assert "Django Software Foundation" in tresc
    assert "Python packages (/app/.venv)" in tresc


@pytest.mark.django_db
def test_licencje_bez_spisu_po_angielsku(client, tmp_path, settings):
    settings.BPP_THIRD_PARTY_LICENSES_PATH = str(tmp_path / "nie-ma.txt")

    tresc = _pobierz(client, "en")

    assert "is not available in this BPP installation" in tresc
    assert "<code>/app/THIRD_PARTY_LICENSES.txt</code>" in tresc
    assert "nie jest" not in tresc


@pytest.mark.django_db
def test_licencje_po_polsku_bez_zmian(client, spis_licencji):
    tresc = _pobierz(client, "pl")

    assert "<h1>Licencje</h1>" in tresc
    assert "Licencja BPP" in tresc
    assert "Pobierz jako plik tekstowy (THIRD_PARTY_LICENSES.txt)" in tresc
    assert "Tekst licencji #1" in tresc
    assert "Dotyczy:" in tresc
