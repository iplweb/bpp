"""FD 669: raporty (nowe_raporty) w wersji angielskiej.

Nazwy domyślnych raportów są danymi z bazy (``DefinicjaRaportu.nazwa``), ale
pochodzą z seedingu, więc w wersji angielskiej dostają odpowiednik z katalogu
tłumaczeń. Treść raportu (szablon, tytuły sekcji, nagłówki kolumn) to dane
``flexible_reports`` w bazie — zostaje w brzmieniu z bazy.
"""

import pytest
from django.urls import reverse
from formdefaults.models import FormFieldRepresentation
from model_bakery import baker

from bpp.models.autor import Autor
from nowe_raporty.tests.pomocnicze import seed_raporty_bez_weryfikacji


def _pobierz(client, url, jezyk):
    if jezyk:
        client.cookies["django_language"] = jezyk
    return client.get(url).content.decode("utf-8")


@pytest.fixture
def raporty(db, uczelnia, settings):
    settings.ENABLE_NEW_REPORTS = True
    seed_raporty_bez_weryfikacji()


@pytest.mark.django_db
def test_formularz_raportu_autora_po_angielsku(client, raporty):
    tresc = _pobierz(
        client, reverse("nowe_raporty:raport_form", args=["raport-autorow"]), "en"
    )
    for tekst in (
        "Author report",
        "Choose parameters",
        "From year",
        "To year",
        "Output format",
        "show in the browser",
        "Sorting",
        "Affiliated works only",
        "Advanced options",
        "Get report",
    ):
        assert tekst in tresc, tekst
    for tekst in (
        "Raport autorów",
        "Pobierz raport",
        "<summary>Opcje zaawansowane</summary>",
    ):
        assert tekst not in tresc, tekst


@pytest.mark.parametrize("jezyk", [None, "pl"])
@pytest.mark.django_db
def test_formularz_raportu_autora_po_polsku_bez_zmian(client, raporty, jezyk):
    tresc = _pobierz(
        client, reverse("nowe_raporty:raport_form", args=["raport-autorow"]), jezyk
    )
    for tekst in (
        "Raport autorów",
        "Wybierz parametry",
        "Format wyjściowy",
        "<summary>Opcje zaawansowane</summary>",
        "Pobierz raport",
    ):
        assert tekst in tresc, tekst
    assert "Get report" not in tresc


@pytest.mark.django_db
def test_strona_raportow_i_menu_po_angielsku(client, raporty):
    tresc = _pobierz(client, reverse("nowe_raporty:index"), "en")
    assert "New reports" in tresc
    # Nazwy domyślnych raportów — na liście i w menu górnym.
    assert tresc.count("Author report") >= 2
    assert "Raport autorów" not in tresc


@pytest.mark.django_db
def test_strona_raportow_po_polsku_bez_zmian(client, raporty):
    tresc = _pobierz(client, reverse("nowe_raporty:index"), None)
    assert "Nowe raporty" in tresc
    assert "Raport autorów" in tresc
    assert "Author report" not in tresc


@pytest.mark.django_db
def test_nazwa_zmieniona_przez_redaktora_zostaje(client, raporty):
    from nowe_raporty.models import DefinicjaRaportu

    DefinicjaRaportu.objects.filter(slug="raport-autorow").update(
        nazwa="Dorobek pracownika"
    )
    from nowe_raporty.menu import wyczysc_cache_menu

    wyczysc_cache_menu()
    tresc = _pobierz(client, reverse("nowe_raporty:index"), "en")
    assert "Dorobek pracownika" in tresc


@pytest.mark.django_db
def test_wynik_raportu_po_angielsku(client, raporty):
    autor = baker.make(Autor, nazwisko="Raportowy", imiona="Jan")
    url = reverse(
        "nowe_raporty:raport_generuj", args=["raport-autorow", autor.pk, 2020, 2020]
    )
    tresc = _pobierz(client, url, "en")
    assert "Report for" in tresc
    assert "download as MS Word" in tresc
    assert "Raport dla" not in tresc
    assert "pobierz jako MS Word" not in tresc


@pytest.mark.django_db
def test_formdefaults_zapisuje_etykiety_po_polsku(client, raporty):
    """Wejście w wersji angielskiej nie przepisuje etykiet pól w bazie."""
    url = reverse("nowe_raporty:raport_form", args=["raport-autorow"])
    _pobierz(client, url, "en")
    etykiety = set(
        FormFieldRepresentation.objects.filter(
            parent__full_name__endswith="RaportForm_raport_autorow"
        ).values_list("label", flat=True)
    )
    assert "Format wyjściowy" in etykiety
    assert "Output format" not in etykiety
