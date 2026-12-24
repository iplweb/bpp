"""FD 637 — sugestia punktów HST zgodna z walidacją kalkulatora slotów.

Klient (redakcja monografii u wydawcy z poziomu I, wszyscy redaktorzy
z dyscyplin HST) wpisał 20 pkt zasugerowane przez importer publikacji,
a kalkulator slotów wymagał 40 pkt (zwiększenie HST o 100%). Sugestia
i walidacja korzystają teraz z tych samych progów
(``bpp.punktacja_sugestia``) — każda sugestia musi przejść walidację.
"""

from decimal import Decimal

import pytest

from bpp.models import Charakter_Formalny
from bpp.models.sloty.core import ISlot
from bpp.models.sloty.exceptions import CannotAdapt
from bpp.punktacja_sugestia import tryb_hst_dyscyplin, zaproponuj_punkty_zwarte

ROK = 2021


def _ustaw_rodzaj(rekord, rodzaj, typ_redaktor):
    if rodzaj == "ROZ":
        rekord.charakter_formalny = Charakter_Formalny.objects.get(skrot="ROZ")
    if rodzaj == "RED":
        rekord.autorzy_set.update(typ_odpowiedzialnosci=typ_redaktor)


def _sugestia_dla_rekordu(rekord, poziom):
    return zaproponuj_punkty_zwarte(
        poziom=poziom,
        ksiazka=bool(rekord.warunek_ksiazka()),
        rozdzial=bool(rekord.warunek_rozdzial()),
        autorstwo=rekord.warunek_autorstwo(),
        redakcja=rekord.warunek_redakcja(),
        hst=tryb_hst_dyscyplin(
            rekord.autorzy_set.exclude(dyscyplina_naukowa=None).values_list(
                "dyscyplina_naukowa_id", flat=True
            )
        ),
    )


def _sprawdz_zgodnosc(rekord, wydawca, poziom, rodzaj, typ_redaktor):
    if poziom:
        wydawca.poziom_wydawcy_set.create(rok=ROK, poziom=poziom)
    rekord.rok = ROK
    _ustaw_rodzaj(rekord, rodzaj, typ_redaktor)

    sugestia = _sugestia_dla_rekordu(rekord, poziom)
    assert sugestia.punkty is not None, sugestia.powod_braku

    rekord.punkty_kbn = sugestia.punkty
    try:
        ISlot(rekord)
    except CannotAdapt as e:
        pytest.fail(
            f"Sugestia {sugestia.punkty} pkt ({sugestia.podstawa}) "
            f"nie przechodzi walidacji: {e}"
        )
    return sugestia


@pytest.mark.django_db
def test_repro_fd637_redakcja_hst_poziom_I_sugestia_40(
    zwarte_z_dyscyplinami_hst, wydawca, typ_odpowiedzialnosci_redaktor
):
    sugestia = _sprawdz_zgodnosc(
        zwarte_z_dyscyplinami_hst,
        wydawca,
        1,
        "RED",
        typ_odpowiedzialnosci_redaktor,
    )
    assert sugestia.punkty == Decimal(40)
    assert "HST" in sugestia.podstawa


@pytest.mark.parametrize("poziom", [0, 1, 2])
@pytest.mark.parametrize("rodzaj", ["KS", "RED", "ROZ"])
@pytest.mark.django_db
def test_repro_fd637_sugestia_hst_przechodzi_walidacje(
    zwarte_z_dyscyplinami_hst, wydawca, typ_odpowiedzialnosci_redaktor, poziom, rodzaj
):
    _sprawdz_zgodnosc(
        zwarte_z_dyscyplinami_hst,
        wydawca,
        poziom,
        rodzaj,
        typ_odpowiedzialnosci_redaktor,
    )


@pytest.mark.parametrize("poziom", [0, 1, 2])
@pytest.mark.parametrize("rodzaj", ["KS", "RED", "ROZ"])
@pytest.mark.django_db
def test_fd637_sugestia_bez_hst_przechodzi_walidacje(
    zwarte_z_dyscyplinami, wydawca, typ_odpowiedzialnosci_redaktor, poziom, rodzaj
):
    _sprawdz_zgodnosc(
        zwarte_z_dyscyplinami, wydawca, poziom, rodzaj, typ_odpowiedzialnosci_redaktor
    )


@pytest.mark.parametrize("poziom", [0, 1, 2])
@pytest.mark.parametrize("rodzaj", ["KS", "RED", "ROZ"])
@pytest.mark.django_db
def test_fd637_sugestia_hst_oraz_nie_hst_bazowa_przechodzi_walidacje(
    zwarte_z_dyscyplinami_hst_oraz_nie_hst,
    wydawca,
    typ_odpowiedzialnosci_redaktor,
    poziom,
    rodzaj,
):
    """Mieszane HST/nie-HST: rekord dostaje punktację bazową (bez zwiększenia)."""
    from bpp.punktacja_sugestia import PROGI_ZWARTE

    sugestia = _sprawdz_zgodnosc(
        zwarte_z_dyscyplinami_hst_oraz_nie_hst,
        wydawca,
        poziom,
        rodzaj,
        typ_odpowiedzialnosci_redaktor,
    )
    assert sugestia.punkty == PROGI_ZWARTE[poziom][rodzaj]
