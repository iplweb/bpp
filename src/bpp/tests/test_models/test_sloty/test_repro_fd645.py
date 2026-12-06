"""Repro FD#645 (APOŻ) — podręcznik z 0 pkt MNiSW dawał czerwony błąd.

Wydawnictwo zwarte „Ratownictwo chemiczne i ekologiczne. Podręcznik do
ćwiczeń laboratoryjnych”: książka, autorstwo, wydawca poziomu 1, punkty
MNiSW = 0 (podręcznik nie jest monografią naukową). Po zapisie redaktor
widział błąd „Nie można obliczyć punktów dla dyscyplin … Rekordu nie można
dopasować do żadnej z grup monografii”, choć 0 pkt to wartość świadoma.

Teraz: ostrzeżenie, że praca nie jest punktowana. Praca z punktami > 0,
której nie da się dopasować, nadal dostaje błąd.
"""

import pytest
from django.contrib.messages import constants, get_messages

from bpp.admin.helpers.pbn_api.gui import sprobuj_policzyc_sloty
from bpp.models.sloty.core import IPunktacjaCacher, ISlot
from bpp.models.sloty.exceptions import CannotAdapt, PracaNiepunktowana
from pbn_api.tests.utils import middleware

ROK = 2023


@pytest.fixture
def podrecznik_zero_pkt(zwarte_z_dyscyplinami, wydawca):
    """Dane jak w zgłoszeniu: książka, autorstwo, wydawca poziomu 1, 0 pkt."""
    wydawca.poziom_wydawcy_set.create(rok=ROK, poziom=1)
    zwarte_z_dyscyplinami.tytul_oryginalny = (
        "Ratownictwo chemiczne i ekologiczne. "
        "Podręcznik do ćwiczeń laboratoryjnych"
    )
    zwarte_z_dyscyplinami.rok = ROK
    zwarte_z_dyscyplinami.punkty_kbn = 0
    zwarte_z_dyscyplinami.save()
    return zwarte_z_dyscyplinami


def _komunikaty(rf, obj):
    req = rf.get("/")
    with middleware(req):
        sprobuj_policzyc_sloty(req, obj)
    return list(get_messages(req))


@pytest.mark.django_db
def test_fd645_podrecznik_zero_pkt_ostrzezenie_zamiast_bledu(
    rf, podrecznik_zero_pkt
):
    komunikaty = _komunikaty(rf, podrecznik_zero_pkt)

    assert len(komunikaty) == 1
    assert komunikaty[0].level == constants.WARNING
    assert "ma 0 punktów MNiSW" in komunikaty[0].message
    assert "nie można dopasować" not in komunikaty[0].message


@pytest.mark.django_db
def test_fd645_ISlot_zero_pkt_zwarte(podrecznik_zero_pkt):
    with pytest.raises(PracaNiepunktowana):
        ISlot(podrecznik_zero_pkt)


@pytest.mark.django_db
def test_fd645_ISlot_zero_pkt_ciagle(ciagle_z_dyscyplinami):
    ciagle_z_dyscyplinami.punkty_kbn = 0
    with pytest.raises(PracaNiepunktowana):
        ISlot(ciagle_z_dyscyplinami)


@pytest.mark.django_db
def test_fd645_zero_pkt_nadal_bez_slotow(podrecznik_zero_pkt):
    # Strażnik: praca z 0 pkt dalej nie trafia do cache punktacji.
    assert IPunktacjaCacher(podrecznik_zero_pkt).canAdapt() is False


@pytest.mark.django_db
def test_fd645_niedopasowane_punkty_dodatnie_nadal_blad(rf, podrecznik_zero_pkt):
    # Strażnik: 7 pkt u wydawcy poziomu 1 nie pasuje do żadnej grupy —
    # to prawdziwy błąd wprowadzania i ma zostać czerwonym komunikatem.
    podrecznik_zero_pkt.punkty_kbn = 7
    podrecznik_zero_pkt.save()

    with pytest.raises(CannotAdapt) as exc:
        ISlot(podrecznik_zero_pkt)
    assert not isinstance(exc.value, PracaNiepunktowana)

    komunikaty = _komunikaty(rf, podrecznik_zero_pkt)
    assert len(komunikaty) == 1
    assert komunikaty[0].level == constants.ERROR
    assert "nie można dopasować do żadnej z grup monografii" in (
        komunikaty[0].message
    )


@pytest.mark.django_db
def test_fd645_poprawne_punkty_bez_zmian(rf, podrecznik_zero_pkt):
    # Strażnik: monografia 80 pkt u wydawcy poziomu 1 liczy się jak dotąd.
    podrecznik_zero_pkt.punkty_kbn = 80
    podrecznik_zero_pkt.save()

    komunikaty = _komunikaty(rf, podrecznik_zero_pkt)
    assert komunikaty[0].level == constants.SUCCESS
    assert "będą mogły być obliczone" in komunikaty[0].message
