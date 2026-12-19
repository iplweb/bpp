from decimal import Decimal

import pytest
from liveops.testing import MockProgress
from model_bakery import baker

from import_punktacji_zrodel.core import analyze_jcr_file
from import_punktacji_zrodel.tests.conftest import LICZBA_CZASOPISM


@pytest.mark.django_db
def test_repro_fd388_pelny_przebieg(admin_user, jcr_xlsx_path):
    from bpp.models import Punktacja_Zrodla, Zrodlo
    from import_punktacji_zrodel.models import ImportPunktacjiZrodel

    # dwa źródła z pliku
    alfa = baker.make(Zrodlo, nazwa="ALFA TESTOWA", issn="1111-1111")
    beta = baker.make(Zrodlo, nazwa="BETA TESTOWA", issn="2222-2222")

    imp = baker.make(
        ImportPunktacjiZrodel,
        owner=admin_user,
        rok=2025,
        zapisz_zmiany_do_bazy=True,
        importuj_impact_factor=True,
        importuj_kwartyl_wos=True,
        ignoruj_zrodla_bez_odpowiednika=False,
        nie_porownuj_po_tytulach=False,
    )
    analyze_jcr_file(jcr_xlsx_path, imp, MockProgress(imp))

    # raport pokrywa cały plik
    assert imp.get_details_set().count() == LICZBA_CZASOPISM
    # dopasowane źródła dostały wartości
    pz_alfa = Punktacja_Zrodla.objects.get(zrodlo=alfa, rok=2025)
    assert pz_alfa.impact_factor == Decimal("12.500")
    assert pz_alfa.kwartyl_w_wos == 1
    pz_beta = Punktacja_Zrodla.objects.get(zrodlo=beta, rok=2025)
    assert pz_beta.impact_factor == Decimal("4.500")
    # są też niedopasowane (większość pliku nie ma odpowiednika)
    assert imp.get_details_set().filter(zrodlo__isnull=True).exists()


@pytest.mark.django_db
def test_dwa_zrodla_o_tym_samym_tytule_rozstrzyga_issn(admin_user, jcr_xlsx_path):
    """Dwa źródła 'ALFA TESTOWA' → import wybiera to wskazane przez ISSN z pliku.

    Poprawny duplikat trzyma ISSN z pliku (1111-1111) w polu e_issn (JCR
    miesza kolumny ISSN/eISSN), więc dopasowanie po tytule jest niejednoznaczne
    i musi je rozstrzygnąć ISSN — inaczej wiersz zostałby oznaczony jako
    'Brak źródła w BPP'.
    """
    from bpp.models import Punktacja_Zrodla, Zrodlo
    from import_punktacji_zrodel.models import ImportPunktacjiZrodel

    wlasciwy = baker.make(Zrodlo, nazwa="ALFA TESTOWA", issn="", e_issn="1111-1111")
    decoy = baker.make(Zrodlo, nazwa="ALFA TESTOWA", issn="9999-9999")

    imp = baker.make(
        ImportPunktacjiZrodel,
        owner=admin_user,
        rok=2025,
        zapisz_zmiany_do_bazy=True,
        importuj_impact_factor=True,
        importuj_kwartyl_wos=True,
        ignoruj_zrodla_bez_odpowiednika=False,
        nie_porownuj_po_tytulach=False,
    )
    analyze_jcr_file(jcr_xlsx_path, imp, MockProgress(imp))

    pz = Punktacja_Zrodla.objects.get(zrodlo=wlasciwy, rok=2025)
    assert pz.impact_factor == Decimal("12.500")
    assert pz.kwartyl_w_wos == 1
    # źródło-wabik nie dostało punktacji
    assert not Punktacja_Zrodla.objects.filter(zrodlo=decoy, rok=2025).exists()
