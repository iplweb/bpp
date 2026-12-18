"""FD 728: akcja masowa „Przypisz wybranych autorów do jednostki”.

Klientka (UAFM, instancja wielouczelniana) musi przenieść kilkaset osób
z „Jednostki Domyślnej” do jednostki „Wykładowcy Współpracujący”. Dotąd
wymagało to edycji każdego autora osobno albo pliku do importu
pracowników — na liście autorów nie było akcji zmieniającej jednostkę.
"""

from datetime import date, timedelta

import pytest
from django.contrib.admin import helpers
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.sites.models import Site
from django.urls import reverse
from model_bakery import baker

from bpp.admin import przypisz_do_jednostki as modul
from bpp.models import Autor, Autor_Jednostka, Jednostka, Uczelnia

URL = reverse("admin:bpp_autor_changelist")
OD = date(2026, 12, 1)
DZIEN_PRZED = OD - timedelta(days=1)


@pytest.fixture
def jd(uczelnia_z_obca_jednostka, wydzial):
    return Jednostka.objects.create(
        nazwa="Jednostka Domyślna TE",
        skrot="JDTE",
        uczelnia=uczelnia_z_obca_jednostka,
        parent=wydzial,
    )


@pytest.fixture
def wspolpracujacy(uczelnia_z_obca_jednostka, wydzial):
    return Jednostka.objects.create(
        nazwa="Wykładowcy Współpracujący TE",
        skrot="WWTE",
        uczelnia=uczelnia_z_obca_jednostka,
        parent=wydzial,
    )


@pytest.fixture
def autor_w_jd(jd):
    autor = baker.make(Autor, nazwisko="Tomsia", imiona="Paulina")
    Autor_Jednostka.objects.create(
        autor=autor,
        jednostka=jd,
        rozpoczal_prace=date(2024, 10, 30),
        podstawowe_miejsce_pracy=True,
    )
    autor.refresh_from_db()
    assert autor.aktualna_jednostka == jd
    return autor


def _post(client, autorzy, krok=None, jednostka=None, zakoncz=True, z_podgladu=None):
    dane = {
        "action": modul.AKCJA,
        "index": "0",
        "select_across": "0",
        helpers.ACTION_CHECKBOX_NAME: [str(a.pk) for a in autorzy],
    }
    if krok:
        dane[modul.POLE_KROKU] = krok
        dane["jednostka"] = str(jednostka.pk)
        dane["rozpoczal_prace"] = OD.isoformat()
        if zakoncz:
            dane["zakoncz_dotychczasowe"] = "on"
    if z_podgladu is not None:
        dane[modul.POLE_PK_Z_PODGLADU] = [str(a.pk) for a in z_podgladu]
    return client.post(URL, dane)


def _zapisz(client, autorzy, jednostka, zakoncz=True):
    return _post(
        client,
        autorzy,
        krok=modul.KROK_ZAPISZ,
        jednostka=jednostka,
        zakoncz=zakoncz,
        z_podgladu=autorzy,
    )


def test_akcja_jest_na_liscie_autorow():
    from bpp.admin.autor import AutorAdmin

    assert modul.przypisz_do_jednostki in AutorAdmin.actions


@pytest.mark.django_db
def test_formularz_i_podglad_niczego_nie_zmieniaja(
    admin_client, autor_w_jd, wspolpracujacy
):
    res = _post(admin_client, [autor_w_jd])
    assert res.status_code == 200
    assert "Pokaż podgląd zmian" in res.content.decode()

    res = _post(
        admin_client, [autor_w_jd], krok=modul.KROK_PODGLAD, jednostka=wspolpracujacy
    )
    tresc = res.content.decode()
    assert res.status_code == 200
    assert "Zostaną przypisani: 1" in tresc
    assert "Tomsia" in tresc
    assert "Jednostka Domyślna TE" in tresc  # do zakończenia

    autor_w_jd.refresh_from_db()
    assert autor_w_jd.aktualna_jednostka.nazwa == "Jednostka Domyślna TE"
    assert not Autor_Jednostka.objects.filter(jednostka=wspolpracujacy).exists()


@pytest.mark.django_db
def test_zapis_przypisuje_i_konczy_jednostke_domyslna(
    admin_client, autor_w_jd, jd, wspolpracujacy, obca_jednostka
):
    obca = Autor_Jednostka.objects.create(autor=autor_w_jd, jednostka=obca_jednostka)

    res = _zapisz(admin_client, [autor_w_jd], wspolpracujacy)
    assert res.status_code == 302

    autor_w_jd.refresh_from_db()
    assert autor_w_jd.aktualna_jednostka == wspolpracujacy
    nowe = Autor_Jednostka.objects.get(autor=autor_w_jd, jednostka=wspolpracujacy)
    assert nowe.rozpoczal_prace == OD
    assert nowe.zakonczyl_prace is None
    assert nowe.podstawowe_miejsce_pracy is True

    stare = Autor_Jednostka.objects.get(autor=autor_w_jd, jednostka=jd)
    assert stare.zakonczyl_prace == DZIEN_PRZED
    assert stare.podstawowe_miejsce_pracy is False

    # Jednostki obcej nie ruszamy.
    obca.refresh_from_db()
    assert obca.zakonczyl_prace is None

    wpis = LogEntry.objects.get(object_id=str(autor_w_jd.pk), action_flag=CHANGE)
    assert "Wykładowcy Współpracujący TE" in wpis.change_message


@pytest.mark.django_db
def test_bez_konczenia_dotychczasowych(admin_client, autor_w_jd, jd, wspolpracujacy):
    _zapisz(admin_client, [autor_w_jd], wspolpracujacy, zakoncz=False)

    autor_w_jd.refresh_from_db()
    # Nowa jednostka jest podstawowym miejscem pracy → aktualną jednostką.
    assert autor_w_jd.aktualna_jednostka == wspolpracujacy
    stare = Autor_Jednostka.objects.get(autor=autor_w_jd, jednostka=jd)
    assert stare.zakonczyl_prace is None
    assert stare.podstawowe_miejsce_pracy is False


@pytest.mark.django_db
def test_nie_rusza_jednostek_innej_uczelni(admin_client, autor_w_jd, wspolpracujacy):
    site, _ = Site.objects.get_or_create(domain="iu.testserver", defaults={"name": "iu"})
    inna = Uczelnia.objects.create(nazwa="Inna Uczelnia", skrot="IU", site=site)
    jednostka_innej = Jednostka.objects.create(
        nazwa="Jednostka Domyślna IU", skrot="JDIU", uczelnia=inna
    )
    w_innej = Autor_Jednostka.objects.create(
        autor=autor_w_jd, jednostka=jednostka_innej, rozpoczal_prace=date(2024, 1, 1)
    )

    _zapisz(admin_client, [autor_w_jd], wspolpracujacy)

    w_innej.refresh_from_db()
    assert w_innej.zakonczyl_prace is None


@pytest.mark.django_db
def test_istniejace_przypisanie_staje_sie_podstawowym(
    admin_client, autor_w_jd, wspolpracujacy
):
    istniejace = Autor_Jednostka.objects.create(
        autor=autor_w_jd, jednostka=wspolpracujacy, rozpoczal_prace=date(2025, 1, 1)
    )

    _zapisz(admin_client, [autor_w_jd], wspolpracujacy)

    assert (
        Autor_Jednostka.objects.filter(
            autor=autor_w_jd, jednostka=wspolpracujacy
        ).count()
        == 1
    )
    istniejace.refresh_from_db()
    assert istniejace.podstawowe_miejsce_pracy is True
    autor_w_jd.refresh_from_db()
    assert autor_w_jd.aktualna_jednostka == wspolpracujacy


@pytest.mark.django_db
def test_pomija_autora_gdy_przypisania_nie_da_sie_zakonczyc(
    admin_client, jd, wspolpracujacy
):
    autor = baker.make(Autor, nazwisko="Świeży")
    Autor_Jednostka.objects.create(autor=autor, jednostka=jd, rozpoczal_prace=OD)

    res = _post(admin_client, [autor], krok=modul.KROK_PODGLAD, jednostka=wspolpracujacy)
    tresc = res.content.decode()
    assert "Zostaną pominięci: 1" in tresc
    assert "nie da się go" in tresc

    _zapisz(admin_client, [autor], wspolpracujacy)
    assert not Autor_Jednostka.objects.filter(
        autor=autor, jednostka=wspolpracujacy
    ).exists()
    assert Autor_Jednostka.objects.get(autor=autor, jednostka=jd).zakonczyl_prace is None


@pytest.mark.django_db
def test_zapis_tylko_dla_autorow_z_podgladu(admin_client, autor_w_jd, jd, wspolpracujacy):
    drugi = baker.make(Autor, nazwisko="Dodany")
    Autor_Jednostka.objects.create(autor=drugi, jednostka=jd)

    _post(
        admin_client,
        [autor_w_jd, drugi],
        krok=modul.KROK_ZAPISZ,
        jednostka=wspolpracujacy,
        z_podgladu=[autor_w_jd],
    )

    assert Autor_Jednostka.objects.filter(
        autor=autor_w_jd, jednostka=wspolpracujacy
    ).exists()
    assert not Autor_Jednostka.objects.filter(
        autor=drugi, jednostka=wspolpracujacy
    ).exists()


@pytest.mark.django_db
def test_obca_jednostka_nie_do_wyboru(uczelnia_z_obca_jednostka, jednostka):
    wybor = modul.jednostki_do_wyboru()
    assert uczelnia_z_obca_jednostka.obca_jednostka not in wybor
    assert jednostka in wybor
