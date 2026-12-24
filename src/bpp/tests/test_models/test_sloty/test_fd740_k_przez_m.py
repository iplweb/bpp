"""FD#740 (UMLub) — strażnik: k/m zaokrąglane do 4 miejsc PRZED mnożeniem.

Klient zgłosił, że dla artykułu za 20 pkt, 7 autorów, 1 z dyscypliny, raport
slotów autora pokazuje PkDAut 2,8580, a „prawidłowo” 2,8571 (= 20/7).

BPP liczy zgodnie z § 13 ust. 6 rozporządzenia w sprawie ewaluacji jakości
działalności naukowej (t.j. Dz.U. 2026 poz. 1346): „Wartości liczb √k/m i k/m
ustala się z dokładnością do czterech miejsc po przecinku.” Zatem
k/m = 1/7 = 0,1429, P = 20 × 0,1429 = 2,8580, slot 0,1429. Wartość 2,8571
powstaje, gdy k/m nie jest zaokrąglane przed mnożeniem — tak BPP liczył przed
FD#618 i tak liczyć nie powinien (decyzja: FD#740, 18.12.2026).
"""

from decimal import Decimal

import pytest

from bpp.models.sloty.core import IPunktacjaCacher, ISlot
from bpp.models.sloty.wydawnictwo_ciagle import (
    SlotKalkulator_Wydawnictwo_Ciagle_Prog3,
)


@pytest.mark.django_db
def test_fd740_artykul_20_pkt_k1_m7(
    ciagle_z_dyscyplinami, dyscyplina1, rok, autor_maker, jednostka
):
    rekord = ciagle_z_dyscyplinami
    rekord.rok = rok
    rekord.punkty_kbn = 20
    rekord.save()

    # Fixture ma 2 autorów z uczelni, każdy w innej dyscyplinie; dopisujemy
    # 5 autorów spoza uczelni: m = 7, k = 1 w dyscyplinie 1.
    for n in range(5):
        rekord.dodaj_autora(
            autor_maker(imiona="Obcy", nazwisko=f"Autor{n}"),
            jednostka,
            typ_odpowiedzialnosci_skrot="aut.",
            afiliuje=False,
        )

    kalk = ISlot(rekord)
    assert isinstance(kalk, SlotKalkulator_Wydawnictwo_Ciagle_Prog3)
    assert kalk.wszyscy() == 7
    assert kalk.liczba_k(dyscyplina1) == 1
    assert kalk.k_przez_m(dyscyplina1) == Decimal("0.1429")
    assert kalk.punkty_pkd(dyscyplina1) == Decimal("2.8580")
    assert kalk.slot_dla_dyscypliny(dyscyplina1) == Decimal("0.1429")
    assert kalk.slot_dla_autora_z_dyscypliny(dyscyplina1) == Decimal("0.1429")

    # Zapisane wartości — z nich korzysta raport slotów i strona rekordu.
    cacher = IPunktacjaCacher(rekord)
    cacher.removeEntries()
    cacher.rebuildEntries()
    cpd = cacher.cache_punktacja_dyscypliny.get(dyscyplina=dyscyplina1)
    assert (cpd.pkd, cpd.slot) == (Decimal("2.8580"), Decimal("0.1429"))
    cpa = cacher.cache_punktacja_autora.get(dyscyplina=dyscyplina1)
    assert (cpa.pkdaut, cpa.slot) == (Decimal("2.8580"), Decimal("0.1429"))
