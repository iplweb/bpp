"""FD 669: raporty slotów (raport_slotow) w wersji angielskiej.

Etykiety pól formularzy, komunikaty walidacji i nagłówki tabel wyników
idą przez katalog tłumaczeń — po angielsku mają być angielskie, po polsku
(brak ciasteczka albo ``pl``) bez zmian.
"""

import pytest
from django.urls import reverse
from django.utils import translation

from raport_slotow.forms.autor import AutorRaportSlotowForm
from raport_slotow.forms.ewaluacja import ParametryRaportSlotowEwaluacjaForm
from raport_slotow.forms.uczelnia import UtworzRaportSlotowUczelniaForm
from raport_slotow.forms.zerowy import RaportSlotowZerowyParametryFormularz
from raport_slotow.tables import (
    RaportSlotowEwaluacjaTable,
    RaportSlotowZerowyTable,
)


def _pobierz(client, url, jezyk, data=None):
    if jezyk:
        client.cookies["django_language"] = jezyk
    res = client.get(url, data=data)
    assert res.status_code == 200, res.content[:500]
    return res.content.decode("utf-8")


@pytest.mark.django_db
def test_raport_ewaluacji_formularz_po_angielsku(admin_client, uczelnia):
    tresc = _pobierz(admin_client, reverse("raport_slotow:index-ewaluacja"), "en")
    for tekst in (
        "Slot report - evaluation",
        "Choose parameters",
        "From year",
        "To year",
        "PBN authorisation",
        "Output format",
    ):
        assert tekst in tresc, tekst
    for tekst in ("Od roku", "Do roku", "Upowaznienie pbn", "Format wyjściowy"):
        assert tekst not in tresc, tekst


@pytest.mark.parametrize("jezyk", [None, "pl"])
@pytest.mark.django_db
def test_raport_ewaluacji_formularz_po_polsku_bez_zmian(admin_client, uczelnia, jezyk):
    tresc = _pobierz(admin_client, reverse("raport_slotow:index-ewaluacja"), jezyk)
    for tekst in ("Od roku", "Do roku", "Upoważnienie PBN", "Format wyjściowy"):
        assert tekst in tresc, tekst
    for tekst in ("From year", "To year"):
        assert tekst not in tresc, tekst


@pytest.mark.django_db
def test_raport_ewaluacji_walidacja_po_angielsku():
    with translation.override("en"):
        form = ParametryRaportSlotowEwaluacjaForm(
            data={"od_roku": 2025, "do_roku": 2022, "_export": "html"}
        )
        assert not form.is_valid()
        assert form.errors["od_roku"] == [
            'This field must be less than or equal to "To year".'
        ]


@pytest.mark.django_db
def test_raport_ewaluacji_walidacja_po_polsku():
    with translation.override("pl"):
        form = ParametryRaportSlotowEwaluacjaForm(
            data={"od_roku": 2025, "do_roku": 2022, "_export": "html"}
        )
        assert not form.is_valid()
        assert form.errors["od_roku"] == [
            'Pole musi być większe lub równe jak pole "Do roku".'
        ]


@pytest.mark.django_db
def test_etykiety_formularzy_raportow_slotow_po_angielsku():
    with translation.override("en"):
        autor = AutorRaportSlotowForm()
        zerowy = RaportSlotowZerowyParametryFormularz()
        uczelnia = UtworzRaportSlotowUczelniaForm()

        assert str(autor.fields["od_roku"].label) == "From year"
        assert str(autor.fields["do_roku"].label) == "To year"
        assert str(autor.fields["dzialanie"].label) == "Generate"
        assert str(zerowy.fields["od_roku"].label) == "From year"
        assert str(zerowy.fields["rodzaj_raportu"].label) == "Report type"
        assert str(uczelnia.fields["od_roku"].label) == "From year"
        assert str(uczelnia.fields["akcja"].label) == "Action"
        assert str(uczelnia.fields["minimalny_pk"].label) == "Minimum PK"
        assert (
            str(uczelnia.fields["dziel_na_jednostki_i_wydzialy"].label)
            == "Split into units and faculties"
        )
        akcje = [
            str(etykieta) for _wartosc, etykieta in uczelnia.fields["akcja"].choices
        ]
        assert "export all works" in akcje


@pytest.mark.django_db
def test_etykiety_formularzy_raportow_slotow_po_polsku():
    with translation.override("pl"):
        autor = AutorRaportSlotowForm()
        uczelnia = UtworzRaportSlotowUczelniaForm()
        assert str(autor.fields["od_roku"].label) == "Od roku"
        assert str(autor.fields["dzialanie"].label) == "Wygeneruj"
        assert str(uczelnia.fields["akcja"].label) == "Akcja"


@pytest.mark.django_db
def test_naglowki_tabel_raportow_slotow_po_angielsku():
    with translation.override("en"):
        ewaluacja = RaportSlotowEwaluacjaTable([])
        zerowy = RaportSlotowZerowyTable([])
        naglowki = [str(c.header) for c in ewaluacja.columns]
        for tekst in (
            "Publication ID",
            "Original title",
            "Evaluated author",
            "Affiliated unit",
            "Points for the author",
            "WoS quartile",
        ):
            assert tekst in naglowki, tekst
        assert [str(c.header) for c in zerowy.columns] == [
            "Author",
            "Current unit",
            "[Deprecated] PBN identifier",
            "HR system identifier",
            "PBN UID",
            "ORCID identifier",
            "Years",
            "Scientific discipline",
        ]


@pytest.mark.django_db
def test_naglowki_tabel_raportow_slotow_po_polsku():
    with translation.override("pl"):
        naglowki = [str(c.header) for c in RaportSlotowEwaluacjaTable([]).columns]
        assert "Tytuł oryginalny" in naglowki
        assert "Autor ewaluowany" in naglowki
        assert "Original title" not in naglowki


@pytest.mark.django_db
def test_wyniki_raportu_ewaluacji_po_angielsku(admin_client, uczelnia):
    tresc = _pobierz(
        admin_client,
        reverse("raport_slotow:raport-ewaluacja"),
        "en",
        data={"od_roku": 2022, "do_roku": 2025, "_export": "html"},
    )
    for tekst in ("download XLS", "Filter", "Clear filters", "Original title"):
        assert tekst in tresc, tekst
    for tekst in ("pobierz XLS", 'value="Usuń filtry"', "Tytuł oryginalny"):
        assert tekst not in tresc, tekst
