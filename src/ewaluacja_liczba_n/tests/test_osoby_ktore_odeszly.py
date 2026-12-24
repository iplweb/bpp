"""Liczba N i metryki osób, które odeszły z uczelni."""

from datetime import date
from decimal import Decimal

import pytest
from model_bakery import baker

from bpp.models import Autor, Autor_Dyscyplina, Autor_Jednostka
from ewaluacja_liczba_n.models import IloscUdzialowDlaAutoraZaRok, LiczbaNDlaUczelni
from ewaluacja_liczba_n.utils import (
    oblicz_dyscypliny_nieraportowane,
    oblicz_liczbe_n_na_koniec_okresu,
    oblicz_liczby_n_dla_okresu,
)
from ewaluacja_metryki.utils import jednostka_metryki


def _wpis(autor, dyscyplina, rodzaj, rok=2025):
    return Autor_Dyscyplina.objects.create(
        autor=autor,
        rok=rok,
        dyscyplina_naukowa=dyscyplina,
        rodzaj_autora=rodzaj,
        wymiar_etatu=Decimal("1.00"),
        procent_dyscypliny=Decimal("100.00"),
    )


@pytest.fixture
def nasza_jednostka(jednostka):
    jednostka.skupia_pracownikow = True
    jednostka.save()
    return jednostka


@pytest.fixture
def odszedl(nasza_jednostka, dyscyplina1, rodzaj_autora_n):
    autor = baker.make(Autor, nazwisko="Odeszły", imiona="Jan")
    Autor_Jednostka.objects.create(
        autor=autor, jednostka=nasza_jednostka, rozpoczal_prace=date(2015, 1, 1)
    )
    _wpis(autor, dyscyplina1, rodzaj_autora_n)
    autor.refresh_from_db()
    return autor


@pytest.mark.django_db
def test_po_zakonczeniu_zatrudnienia_licza_sie_lata_pracy(
    odszedl, nasza_jednostka, dyscyplina1, rodzaj_autora_n
):
    uczelnia = nasza_jednostka.uczelnia
    for rok in (2022, 2023, 2024):
        _wpis(odszedl, dyscyplina1, rodzaj_autora_n, rok)

    def lata():
        oblicz_liczby_n_dla_okresu(uczelnia, rok_min=2022, rok_max=2025)
        return sorted(
            IloscUdzialowDlaAutoraZaRok.objects.filter(
                autor=odszedl, uczelnia=uczelnia
            ).values_list("rok", flat=True)
        )

    assert lata() == [2022, 2023, 2024, 2025]
    Autor_Jednostka.objects.filter(autor=odszedl).update(
        rozpoczal_prace=date(2023, 3, 1), zakonczyl_prace=date(2024, 6, 30)
    )
    odszedl.refresh_from_db()
    assert odszedl.aktualna_jednostka is None
    assert lata() == [2023, 2024]
    assert jednostka_metryki(odszedl, uczelnia) == nasza_jednostka


@pytest.mark.django_db
@pytest.mark.parametrize(
    "koniec, liczy_sie",
    [
        (None, True),
        (date(2025, 3, 31), False),
        (date(2025, 12, 31), True),
        (date(2026, 5, 31), True),
    ],
)
def test_liczba_n_na_koniec_okresu_wg_stanu_na_31_grudnia(
    koniec, liczy_sie, odszedl, nasza_jednostka, dyscyplina1
):
    """Rok odejścia wchodzi do średniej, ale nie do stanu na koniec okresu."""
    uczelnia = nasza_jednostka.uczelnia
    Autor_Jednostka.objects.filter(autor=odszedl).update(zakonczyl_prace=koniec)
    oblicz_liczby_n_dla_okresu(uczelnia, rok_min=2022, rok_max=2025)

    assert LiczbaNDlaUczelni.objects.get(uczelnia=uczelnia).liczba_n == Decimal("0.25")
    na_koniec = oblicz_liczbe_n_na_koniec_okresu(uczelnia, rok=2025)
    nieraportowane = oblicz_dyscypliny_nieraportowane(uczelnia, rok=2025)
    assert (dyscyplina1.pk in na_koniec) is liczy_sie
    assert (dyscyplina1.pk in nieraportowane) is liczy_sie


@pytest.mark.django_db
def test_kto_przeszedl_do_innej_uczelni_nie_liczy_sie_podwojnie(
    odszedl, nasza_jednostka
):
    inna = baker.make("bpp.Uczelnia", nazwa="Inna", skrot="IN")
    druga = baker.make("bpp.Jednostka", uczelnia=inna, skupia_pracownikow=True)
    Autor_Jednostka.objects.filter(autor=odszedl).update(
        zakonczyl_prace=date(2025, 3, 31)
    )
    Autor_Jednostka.objects.create(
        autor=odszedl, jednostka=druga, rozpoczal_prace=date(2025, 4, 1)
    )
    for u in (nasza_jednostka.uczelnia, inna):
        oblicz_liczby_n_dla_okresu(u, rok_min=2022, rok_max=2025)
    assert [
        x.uczelnia for x in IloscUdzialowDlaAutoraZaRok.objects.filter(autor=odszedl)
    ] == [inna]
