"""Zapis wybranych osób z podglądu importu dyscyplin z API POL-on."""

from decimal import Decimal

import pytest
from django.contrib.admin.models import LogEntry
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Autor_Dyscyplina
from import_polon.models import ImportPlikuPolon
from import_polon.views import PokazImporty
from import_polon.zapis import zapisz_wybrane
from polon_api.models import PolonRekord

from .atrapy import szczegoly_pracownika
from .test_podglad_importu import ROK, _url, _wpis

ORCID = "0000-0002-1825-0097"


@pytest.fixture
def podglad(osoba, uruchom, slowniki, rodzaj_autora_z):
    """Dwie osoby: Etatowy (zmiana etatu i rodzaju) i Nowacki (nowy wpis)."""
    d1, d2 = slowniki
    etatowy, _ = osoba("e1", "Etatowy")
    _wpis(
        etatowy,
        d1,
        rodzaj_autora_z,
        subdyscyplina_naukowa=d2,
        procent_subdyscypliny=Decimal("25.00"),
        wymiar_etatu=Decimal("0.50"),
    )
    nowacki, _ = osoba("e2", "Nowacki", orcid=ORCID)
    imp = uruchom()
    return imp, etatowy, nowacki


def _wiersz(imp, autor):
    return imp.get_details_set().get(autor=autor)


def _zapisz(client, imp, *autorzy, **dane):
    dane.setdefault("potwierdzam", "1")
    dane["wiersz"] = [_wiersz(imp, a).pk for a in autorzy]
    return client.post(
        reverse("import_polon:importplikupolon-zapisz-zaznaczone", args=[imp.pk]),
        dane,
    )


def _stan(autor):
    return Autor_Dyscyplina.objects.filter(autor=autor, rok=ROK).values().first()


@pytest.mark.django_db
def test_potwierdzenie_pokazuje_osoby_i_nic_nie_zapisuje(podglad, admin_client):
    imp, etatowy, nowacki = podglad
    przed = _stan(etatowy)
    wiersz = _wiersz(imp, etatowy)
    res = admin_client.post(
        reverse("import_polon:importplikupolon-zapisz-zaznaczone", args=[imp.pk]),
        {"wiersz": [wiersz.pk]},
    )
    html = res.content.decode()
    assert res.status_code == 200
    assert "Etatowy" in html and "Wymiar etatu" in html
    assert "Nowacki" not in html
    assert _stan(etatowy) == przed


@pytest.mark.django_db
def test_zapis_dotyczy_tylko_zaznaczonych(podglad, admin_client, admin_user):
    imp, etatowy, nowacki = podglad
    przed = _stan(etatowy)

    res = _zapisz(admin_client, imp, nowacki, powrot="widok=zmiana&rodzaj=nowy_wpis")

    assert res.url == _url(imp) + "?widok=zmiana&rodzaj=nowy_wpis"
    assert _stan(nowacki)["wymiar_etatu"] == Decimal("1.00")
    nowacki.refresh_from_db()
    assert nowacki.orcid == ORCID
    assert _stan(etatowy) == przed
    assert not _wiersz(imp, nowacki).mozna_zapisac
    assert _wiersz(imp, etatowy).mozna_zapisac
    imp.refresh_from_db()
    assert not imp.zapisz_zmiany_do_bazy
    wpis = LogEntry.objects.filter(object_id=str(nowacki.pk)).latest("pk")
    assert wpis.user == admin_user
    assert f"nr {imp.pk}" in wpis.change_message

    # Resztę można zapisać później, a zapisanej osoby — już nie drugi raz.
    _zapisz(admin_client, imp, etatowy, nowacki)
    assert _stan(etatowy)["wymiar_etatu"] == Decimal("1.00")
    assert [z.liczba_osob for z in imp.zapisy.all()] == [1, 1]
    html = admin_client.get(_url(imp)).content.decode()
    assert html.count("Cofnij ten zapis") == 2


@pytest.mark.django_db
def test_zmiana_w_bpp_po_podgladzie_pomija_osobe(podglad, admin_client):
    imp, etatowy, nowacki = podglad
    Autor_Dyscyplina.objects.filter(autor=etatowy).update(wymiar_etatu=Decimal("0.25"))
    przed = _stan(etatowy)
    wpisow = LogEntry.objects.filter(object_id=str(etatowy.pk)).count()

    _zapisz(admin_client, imp, etatowy, nowacki)

    assert _stan(etatowy) == przed
    assert LogEntry.objects.filter(object_id=str(etatowy.pk)).count() == wpisow
    assert _stan(nowacki) is not None
    zapis = imp.zapisy.get()
    assert zapis.liczba_osob == 1
    assert not zapis.zmiany_z_importu.filter(autor=etatowy).exists()
    html = admin_client.get(_url(imp)).content.decode()
    assert "dane w BPP zmieniły się" in html


@pytest.mark.django_db
def test_nowe_dane_z_polon_nie_zmieniaja_zapisu(podglad, admin_client):
    """Zapisuje się to, co pokazał podgląd, a nie to, co pobrano później."""
    imp, _, nowacki = podglad
    PolonRekord.objects.filter(identyfikator="e2").update(
        szczegoly=szczegoly_pracownika(n=False, orcid=None)
    )
    _zapisz(admin_client, imp, nowacki)
    assert Autor_Dyscyplina.objects.get(autor=nowacki).rodzaj_autora.skrot == "N"


@pytest.mark.django_db
def test_zajety_orcid_nie_przerywa_zapisu_pozostalych(podglad, admin_client):
    imp, etatowy, nowacki = podglad
    baker.make(Autor, orcid=ORCID)
    _zapisz(admin_client, imp, nowacki, etatowy)
    assert _stan(nowacki) is None
    assert "ORCID" in _wiersz(imp, nowacki).powod_pominiecia
    assert _stan(etatowy)["wymiar_etatu"] == Decimal("1.00")


@pytest.mark.django_db
def test_autor_w_koszu_nie_przerywa_zapisu_pozostalych(podglad, admin_client):
    imp, etatowy, nowacki = podglad
    nowacki.delete()
    assert _wiersz(imp, nowacki.pk).mozna_zapisac
    _zapisz(admin_client, imp, nowacki.pk, etatowy)
    assert "usunięto z BPP" in _wiersz(imp, nowacki.pk).powod_pominiecia
    assert _stan(etatowy)["wymiar_etatu"] == Decimal("1.00")


@pytest.mark.django_db
def test_drugie_potwierdzenie_nic_nie_zapisuje(podglad, admin_user):
    """Dwuklik: drugi POST zastaje osoby już zapisane."""
    imp, etatowy, _ = podglad
    pks = [_wiersz(imp, etatowy).pk]
    assert zapisz_wybrane(imp, admin_user, pks)[0] is not None
    assert zapisz_wybrane(imp, admin_user, pks) == (None, [])
    assert imp.zapisy.count() == 1


@pytest.mark.django_db
def test_kazda_partie_cofa_sie_osobno(podglad, admin_client):
    imp, etatowy, nowacki = podglad
    przed = _stan(etatowy)
    _zapisz(admin_client, imp, etatowy)
    pierwszy = imp.zapisy.get()
    _zapisz(admin_client, imp, nowacki)

    assert admin_client.get(pierwszy.url_cofniecia).status_code == 200
    html = admin_client.post(pierwszy.url_cofniecia, follow=True).content.decode()
    assert "Cofnięto zapis" in html

    po = _stan(etatowy)
    assert (po["wymiar_etatu"], po["rodzaj_autora_id"]) == (
        przed["wymiar_etatu"],
        przed["rodzaj_autora_id"],
    )
    assert _stan(nowacki) is not None
    # Cofniętą osobę można zapisać ponownie.
    assert _wiersz(imp, etatowy).mozna_zapisac
    _zapisz(admin_client, imp, etatowy)
    assert _stan(etatowy)["wymiar_etatu"] == Decimal("1.00")


@pytest.mark.django_db
def test_konflikt_przy_cofaniu_zostawia_osobe_zapisana(podglad, admin_client):
    imp, etatowy, _ = podglad
    _zapisz(admin_client, imp, etatowy)
    Autor_Dyscyplina.objects.filter(autor=etatowy).update(wymiar_etatu=Decimal("0.25"))
    admin_client.post(imp.zapisy.get().url_cofniecia)
    assert _stan(etatowy)["wymiar_etatu"] == Decimal("0.25")
    assert not _wiersz(imp, etatowy).mozna_zapisac


@pytest.mark.django_db
def test_usuniecia_i_wyjscia_z_n_zaznacza_sie_recznie(
    osoba,
    uruchom,
    slowniki,
    admin_client,
    rodzaj_autora_n,
):
    osoba("e1", "Nowy")
    z_n, _ = osoba("e2", "Zenowy", n=False)
    _wpis(z_n, slowniki[0], rodzaj_autora_n)
    usuwany, rekord = osoba("e3", "Usuwany", n=False)
    rekord.szczegoly["oswiadczenia_dyscypliny"] = {}
    rekord.save()
    _wpis(usuwany, slowniki[0], rodzaj_autora_n)
    imp = uruchom()
    assert {
        w.dane_z_xls["NAZWISKO"]: w.tylko_recznie for w in imp.get_details_set()
    } == {"Nowy": False, "Zenowy": True, "Usuwany": True}
    assert admin_client.get(_url(imp)).content.decode().count("data-tylko-recznie") == 2


@pytest.mark.django_db
def test_import_z_api_nie_zapisuje_sie_w_calosci(podglad, admin_client):
    imp, etatowy, nowacki = podglad
    url = reverse("import_polon:importplikupolon-zapisz-do-bazy", args=[imp.pk])
    assert admin_client.post(url).url == _url(imp)
    imp.refresh_from_db()
    assert not imp.zapisz_zmiany_do_bazy
    assert _stan(nowacki) is None


@pytest.mark.django_db
def test_cudzego_importu_nie_mozna_zapisac_ani_cofnac(
    podglad, admin_client, client, django_user_model
):
    imp, etatowy, _ = podglad
    obcy = baker.make(django_user_model, is_superuser=True)
    client.force_login(obcy)
    assert _zapisz(client, imp, etatowy).status_code == 404
    _zapisz(admin_client, imp, etatowy)
    assert client.post(imp.zapisy.get().url_cofniecia).status_code == 404


@pytest.mark.django_db
def test_import_z_niecofnietym_zapisem_nie_znika_z_listy(
    podglad, admin_client, admin_user
):
    imp, etatowy, _ = podglad
    _zapisz(admin_client, imp, etatowy)
    baker.make(
        ImportPlikuPolon, owner=admin_user, rok=ROK, _quantity=12, uczelnia=imp.uczelnia
    )
    lista = reverse("import_polon:index")

    html = admin_client.get(lista).content.decode()
    assert ImportPlikuPolon.objects.filter(pk=imp.pk).exists()
    assert "zapisane wybrane osoby" in html
    # Pozostałe nadal przycinamy.
    assert ImportPlikuPolon.objects.count() == PokazImporty.max_previous_ops + 1

    admin_client.post(imp.zapisy.get().url_cofniecia)
    admin_client.get(lista)
    assert not ImportPlikuPolon.objects.filter(pk=imp.pk).exists()


@pytest.mark.django_db
def test_brak_procentu_i_zero_bez_drugiej_dyscypliny_to_nie_zmiana(
    osoba,
    uruchom,
    slowniki,
    rodzaj_autora_n,
):
    autor, rekord = osoba("e1", "Jednodyscyplinowy")
    imp = uruchom()
    w = _wiersz(imp, autor)
    dane = w.dane_z_xls
    dane.update(
        DYSCYPLINA_N_KOLEJNA=None,
        OSWIADCZONA_DYSCYPLINA_DRUGA=None,
        PROCENTOWY_UDZIAL_PIERWSZA_DYSCYPLINA=100,
    )
    _wpis(
        autor,
        slowniki[0],
        rodzaj_autora_n,
        procent_dyscypliny=Decimal("100.00"),
        procent_subdyscypliny=None,
    )
    from import_polon.core.import_polon import _dane_wiersza, _zmien_autora

    bledy, argumenty = _dane_wiersza(dane, autor)
    assert not bledy
    assert _zmien_autora(imp, autor, dane, 1, argumenty)[1] is False
