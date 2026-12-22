"""Import nieobecności z danych API POL-on przez rdzeń importu absencji."""

import uuid

import pytest
from django.urls import reverse
from django.utils import timezone
from liveops.testing import MockProgress
from model_bakery import baker

from bpp.models import Autor, Autor_Absencja, Jednostka, Uczelnia
from import_polon.models import ImportPlikuAbsencji
from polon_api.import_nieobecnosci import wiersze_rekordu
from polon_api.models import PolonRekord, RodzajDanych

from .atrapy import szczegoly_pracownika

INSTYTUCJA = uuid.UUID("00000000-0000-4000-0000-000000000002")


def nieobecnosci(lata, inne=None):
    """``szczegoly["nieobecnosci"]`` w kształcie odpowiedzi API (dane
    wymyślone): ``lata`` = ``{rok: dni}`` w instytucji uczelni."""
    return {
        "myInstAbsence": {
            "institutionName": "Testowa uczelnia",
            "employeeInInstitutionId": "x1",
            "absenceResponses": [
                {"year": rok, "absence": dni, "absenceId": f"a{rok}"}
                for rok, dni in lata.items()
            ],
        },
        "otherInstAbsences": [
            {
                "institutionName": nazwa,
                "employeeInInstitutionId": "x2",
                "absenceResponses": [
                    {"year": rok, "absence": dni, "absenceId": f"b{rok}"}
                    for rok, dni in lata_inne.items()
                ],
            }
            for nazwa, lata_inne in (inne or {}).items()
        ],
    }


@pytest.fixture
def polaczenie(polon_token):
    return polon_token


def _rekord(polaczenie, ident="e1", lata=None, inne=None, imie="Jan", **kw):
    teraz = timezone.now()
    szczegoly = szczegoly_pracownika(**kw)
    if lata is not None:
        szczegoly["nieobecnosci"] = nieobecnosci(lata, inne)
    return PolonRekord.objects.create(
        uczelnia=polaczenie.uczelnia,
        instytucja_uuid=INSTYTUCJA,
        rodzaj=RodzajDanych.PRACOWNIK,
        identyfikator=ident,
        dane={"employeeId": ident, "name": imie, "surname": "Nowak"},
        szczegoly=szczegoly,
        szczegoly_pobrano=teraz,
        pierwsze_pobranie=teraz,
        ostatnie_pobranie=teraz,
    )


def _import(polaczenie, owner, zapisz):
    imp = ImportPlikuAbsencji.objects.create(
        owner=owner,
        uczelnia=polaczenie.uczelnia,
        zrodlo=ImportPlikuAbsencji.Zrodlo.API,
        zapisz_zmiany_do_bazy=zapisz,
    )
    imp.run(MockProgress(imp))
    imp.refresh_from_db()
    assert imp.finished_successfully, imp.traceback
    return imp


@pytest.mark.django_db
def test_wiersze_tylko_z_instytucji_uczelni(polaczenie):
    r = _rekord(
        polaczenie,
        lata={2023: 30, 2024: 120},
        inne={"Inna uczelnia": {2024: 15, 2022: 5}},
    )
    wiersze = wiersze_rekordu(r)
    assert [w["ROK_NIEOBECNOSC"] for w in wiersze] == ["2023 - 30", "2024 - 120"]
    assert wiersze[0]["POLON_ID"] == "e1"
    assert wiersze[0]["ORCID"] == "0000-0002-1825-0097"
    # Nieobecności w innych instytucjach — tylko do pokazania, za ten sam rok.
    assert wiersze[0]["NIEOBECNOSCI_W_INNYCH_INSTYTUCJACH"] == ""
    assert wiersze[1]["NIEOBECNOSCI_W_INNYCH_INSTYTUCJACH"] == "Inna uczelnia: 15 dni"


@pytest.mark.django_db
def test_wiersze_pomijaja_niepelne_wpisy_i_brak_danych(polaczenie):
    assert wiersze_rekordu(_rekord(polaczenie, "e1")) == []
    r = _rekord(polaczenie, "e2", lata={2024: 10})
    r.szczegoly["nieobecnosci"]["myInstAbsence"]["absenceResponses"].append(
        {"year": None, "absence": 5}
    )
    assert [w["ROK_NIEOBECNOSC"] for w in wiersze_rekordu(r)] == ["2024 - 10"]
    r.szczegoly["nieobecnosci"] = "błąd pobierania"
    assert wiersze_rekordu(r) == []


@pytest.mark.django_db
def test_podglad_i_zapis_nieobecnosci_z_api(polaczenie, admin_user):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    autor.autor_absencja_set.create(rok=2023, ile_dni=10)
    _rekord(polaczenie, lata={2023: 30, 2024: 120})
    _rekord(polaczenie, "e2", lata={2024: 7}, imie="Nikt", orcid=None)

    podglad = _import(polaczenie, admin_user, zapisz=False)
    assert podglad.nazwa_pliku == "API POL-on"
    wiersze = {(w.dane_z_xls["POLON_ID"], w.rok): w for w in podglad.get_details_set()}
    assert wiersze[("e1", 2023)].ile_dni_w_bpp == 10
    assert wiersze[("e1", 2023)].rezultat == "10 -> 30"
    assert wiersze[("e1", 2024)].wymaga_zmiany is True
    assert wiersze[("e1", 2024)].ile_dni_w_bpp is None
    assert wiersze[("e2", 2024)].autor is None
    assert "dopasować autora" in wiersze[("e2", 2024)].rezultat
    assert podglad.result_context["statystyki"]["ze_zmianami"] == 2
    # Podgląd nic nie zapisuje.
    assert autor.autor_absencja_set.get(rok=2023).ile_dni == 10
    assert not podglad.zmiany_z_importu.exists()

    zapis = _import(polaczenie, admin_user, zapisz=True)
    assert dict(autor.autor_absencja_set.values_list("rok", "ile_dni")) == {
        2023: 30,
        2024: 120,
    }
    assert zapis.zmiany_z_importu.count() == 2

    ponownie = _import(polaczenie, admin_user, zapisz=False)
    assert not ponownie.get_details_set().filter(wymaga_zmiany=True).exists()


@pytest.mark.django_db
def test_autor_innej_uczelni_pominiety(polaczenie, admin_user):
    inna = baker.make(Uczelnia, nazwa="Inna uczelnia", skrot="IU")
    jednostka = baker.make(Jednostka, uczelnia=inna, skupia_pracownikow=True)
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    Autor.objects.filter(pk=autor.pk).update(aktualna_jednostka=jednostka)
    _rekord(polaczenie, lata={2024: 30})

    imp = _import(polaczenie, admin_user, zapisz=True)
    assert "innej uczelni" in imp.get_details_set().get().rezultat
    assert not Autor_Absencja.objects.exists()


@pytest.mark.django_db
def test_widok_tworzy_import_z_api(admin_client, polaczenie):
    res = admin_client.get(reverse("polon_api:import_nieobecnosci"))
    assert res.status_code == 200
    assert "Import nieobecności z POL-on" in res.content.decode()

    res = admin_client.post(reverse("polon_api:import_nieobecnosci"))
    imp = ImportPlikuAbsencji.objects.get()
    assert res.status_code == 302
    assert res["Location"] == imp.get_absolute_url()
    assert imp.zrodlo == ImportPlikuAbsencji.Zrodlo.API
    assert imp.uczelnia == polaczenie.uczelnia
    assert not imp.zapisz_zmiany_do_bazy

    glowna = admin_client.get(reverse("polon_api:glowna")).content.decode()
    assert reverse("polon_api:import_nieobecnosci") in glowna
    assert "Ostatnie importy nieobecności" in glowna


@pytest.mark.django_db
def test_wyniki_pokazuja_tabele_polon_bpp(admin_client, admin_user, polaczenie):
    baker.make(Autor, imiona="Jan", nazwisko="Nowak", polon_id="e1")
    _rekord(polaczenie, lata={2024: 30}, inne={"Inna uczelnia": {2024: 15}})
    imp = _import(polaczenie, admin_user, zapisz=False)

    url = reverse("import_polon:importplikuabsencji-results", args=[imp.pk])
    tresc = admin_client.get(url).content.decode()
    assert "POL-on (API)" in tresc
    assert "Inna uczelnia: 15 dni" in tresc
    assert "Zapisz ten import do bazy danych" in tresc
    assert "Cofnij ten import" not in tresc

    assert (
        "Brak wierszy" not in admin_client.get(url + "?tylko_zmiany=1").content.decode()
    )
