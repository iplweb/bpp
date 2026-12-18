"""FD 669: teksty interfejsu znalezione przy przeglądzie serwera testowego
w wersji angielskiej (sieć powiązań, poziom wydawcy, identyfikatory autora,
eksport publikacji autora)."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp import const
from bpp.models import Autor, Wydawca
from bpp.models.wydawca import Poziom_Wydawcy

STOP = const.PBN_AKTUALNA_EWALUACJA_STOP


def _pobierz(client, url, jezyk):
    if jezyk:
        client.cookies["django_language"] = jezyk
    res = client.get(url)
    assert res.status_code == 200, res.content[:500]
    return res.content.decode("utf-8")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa_url", ["browse_autor_powiazania", "browse_autor_powiazania_3d"]
)
def test_siec_powiazan_po_angielsku(client, nazwa_url):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Kowalski")
    tresc = _pobierz(client, reverse(f"bpp:{nazwa_url}", args=[autor.pk]), "en")
    for tekst in (
        "co-authorship network",
        "Max. co-authors per node:",
        "Circle size by",
        "Number of works",
        "Currently employed only",
        "Refresh layout",
    ):
        assert tekst.lower() in tresc.lower(), tekst
    for tekst in (
        "Sieć powiązań",
        "Maks. współautorów na węzeł",
        "Wielkość koła wg",
        "Tylko aktualnie zatrudnieni",
        "Odśwież układ",
    ):
        assert tekst not in tresc, tekst


@pytest.mark.django_db
@pytest.mark.parametrize("jezyk", [None, "pl"])
def test_siec_powiazan_po_polsku_bez_zmian(client, jezyk):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Kowalski")
    tresc = _pobierz(
        client, reverse("bpp:browse_autor_powiazania", args=[autor.pk]), jezyk
    )
    for tekst in (
        "Sieć powiązań — ",
        "Maks. współautorów na węzeł:",
        "Radialny (pączek)",
        "Odśwież układ",
    ):
        assert tekst in tresc, tekst
    assert "Refresh layout" not in tresc


@pytest.mark.django_db
def test_poziom_wydawcy_po_angielsku(client):
    wydawca = baker.make(Wydawca, nazwa="Wydawnictwo Punktowane")
    baker.make(Poziom_Wydawcy, wydawca=wydawca, rok=STOP, poziom=2)
    tresc = _pobierz(client, wydawca.get_absolute_url(), "en")
    assert f"level II ({STOP})" in tresc
    assert "poziom II" not in tresc


@pytest.mark.django_db
def test_poziom_wydawcy_po_polsku(client):
    wydawca = baker.make(Wydawca, nazwa="Wydawnictwo Punktowane")
    baker.make(Poziom_Wydawcy, wydawca=wydawca, rok=STOP, poziom=2)
    tresc = _pobierz(client, wydawca.get_absolute_url(), None)
    assert f"poziom II ({STOP})" in tresc
    assert "level II" not in tresc


@pytest.mark.django_db
@pytest.mark.usefixtures("typy_identyfikatorow_autora")
@pytest.mark.parametrize(
    "jezyk,oczekiwany,niechciany",
    [
        ("en", "Profile in PBN", "Profil w PBN"),
        ("pl", "Profil w PBN", "Profile in PBN"),
    ],
)
def test_profil_w_pbn(client, uczelnia, jezyk, oczekiwany, niechciany):
    autor = baker.make(Autor, pbn_uid=baker.make("pbn_api.Scientist"))
    tresc = _pobierz(client, autor.get_absolute_url(), jezyk)
    assert oczekiwany in tresc
    assert niechciany not in tresc
