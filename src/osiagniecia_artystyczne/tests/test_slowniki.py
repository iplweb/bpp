import json
from unittest import mock

import pytest
import requests
from django.core.management import call_command

from osiagniecia_artystyczne import slowniki
from osiagniecia_artystyczne.models import (
    Kraj,
    Rodzaj_Osiagniecia,
    Typ_Osiagniecia,
    Zasieg_Osiagniecia,
    kod_dyscypliny_polon,
)


@pytest.mark.django_db
def test_migracja_wczytala_slowniki_polon():
    rodzaj = Rodzaj_Osiagniecia.objects.get(kod="R01N1.1")
    assert rodzaj.kod_dyscypliny_polon == "DS010801N"
    assert Rodzaj_Osiagniecia.objects.filter(kod__startswith="R0").count() == 56
    assert Typ_Osiagniecia.objects.exclude(kod="").count() == 233
    assert Typ_Osiagniecia.objects.get(kod="R01N1.1.1").rodzaj == rodzaj
    assert set(Zasieg_Osiagniecia.objects.values_list("kod", flat=True)) >= {
        "nationwide",
        "international",
    }
    assert Kraj.objects.get(kod="PL").nazwa == "Polska"
    # „00” z pustą nazwą to w POL-on brak kraju.
    assert not Kraj.objects.filter(kod="00").exists()


def test_kod_dyscypliny_polon():
    assert kod_dyscypliny_polon(mock.Mock(kod="8.1")) == "DS010801N"
    assert kod_dyscypliny_polon(mock.Mock(kod="8.3")) == "DS010803N"
    assert kod_dyscypliny_polon(mock.Mock(kod="bez kropki")) is None
    assert kod_dyscypliny_polon(None) is None


def _dane(rodzaj_nazwa="nowa nazwa"):
    return {
        "kindsAndTypes": {
            "artKinds": [
                {
                    "discipline": {"code": "DS010801N", "label": "x"},
                    "kindValues": [{"code": "R01N1.1", "label": rodzaj_nazwa}],
                }
            ],
            "artTypes": [
                {
                    "kindCode": "R01N1.1",
                    "type": {"code": "R01N1.1.1", "label": "typ"},
                },
                # Typ wskazujący nieistniejący rodzaj — pominięty.
                {"kindCode": "BRAK", "type": {"code": "BRAK.1", "label": "?"}},
            ],
        },
        "publicationRanges": [{"code": "nationwide", "label": "ogólnopolski"}],
        "countries": [{"code": "PL", "label": "Polska"}, {"code": "00", "label": ""}],
    }


@pytest.mark.django_db
def test_zastosuj_aktualizuje_i_oznacza_nieaktualne_nie_kasuje():
    wlasny = Rodzaj_Osiagniecia.objects.create(nazwa="Rodzaj dopisany w BPP")

    wynik = slowniki.zastosuj(_dane(), slowniki.modele_biezace())

    rodzaj = Rodzaj_Osiagniecia.objects.get(kod="R01N1.1")
    assert rodzaj.nazwa == "nowa nazwa"
    assert rodzaj.aktualny
    # Pozycje, których już nie ma w POL-on: zostają, ale nieaktualne.
    inny = Rodzaj_Osiagniecia.objects.get(kod="R01N1.2")
    assert not inny.aktualny
    assert not Kraj.objects.get(kod="DE").aktualny
    assert not Typ_Osiagniecia.objects.filter(kod="BRAK.1").exists()
    # Pozycji dopisanej przez redaktora nie ruszamy.
    wlasny.refresh_from_db()
    assert wlasny.aktualny
    assert wynik.liczniki["rodzaje osiągnięć"].zmienione == 1

    # Ponowne wczytanie pełnej kopii przywraca pozycje.
    slowniki.zastosuj(slowniki.wczytaj_kopie(), slowniki.modele_biezace())
    inny.refresh_from_db()
    assert inny.aktualny


def test_pobierz_z_polon_bez_tokena():
    sesja = mock.Mock()
    sesja.get.return_value.json.return_value = []
    slowniki.pobierz_z_polon(sesja)
    adresy = [c.args[0] for c in sesja.get.call_args_list]
    assert adresy == [
        "https://polon2.opi.org.pl/arts-api/v1.0/dictionary/kindsAndTypes",
        "https://polon2.opi.org.pl/arts-api/v1.0/dictionary/publicationRanges",
        "https://polon2.opi.org.pl/arts-api/v1.0/dictionary/countries",
    ]
    for c in sesja.get.call_args_list:
        assert "headers" not in c.kwargs


def test_pobierz_z_polon_blad_sieci():
    sesja = mock.Mock()
    sesja.get.side_effect = requests.ConnectionError("brak sieci")
    with pytest.raises(slowniki.BladPobieraniaSlownikow):
        slowniki.pobierz_z_polon(sesja)


@pytest.mark.django_db
def test_polecenie_z_kopii(capsys):
    call_command("odswiez_slowniki_osiagniec_artystycznych", "--z-kopii")
    assert "rodzaje osiągnięć" in capsys.readouterr().out


def test_kopia_ma_wszystkie_slowniki():
    dane = json.loads(slowniki.PLIK_KOPII.read_text(encoding="utf-8"))
    for klucz in slowniki.KLUCZE:
        assert dane[klucz]
