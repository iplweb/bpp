"""FD#718: „📋 Kopiuj na kolejny rok” dla poziomów wydawców."""

import datetime

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.kopiowanie_poziomow_wydawcow import zaplanuj_kopiowanie, zastosuj_kopiowanie
from bpp.models.wydawca import Poziom_Wydawcy, Wydawca

URL = "admin:bpp_wydawca_kopiuj_poziomy"


@pytest.fixture
def dane():
    """Trzy przypadki: nowy wpis, identyczny, rozbieżny, plus alias."""
    nowy = baker.make(Wydawca, nazwa="Nowy")
    identyczny = baker.make(Wydawca, nazwa="Identyczny")
    rozbiezny = baker.make(Wydawca, nazwa="Rozbieżny")
    alias = baker.make(Wydawca, nazwa="Alias", alias_dla=nowy)

    baker.make(Poziom_Wydawcy, wydawca=nowy, rok=2026, poziom=2)
    baker.make(Poziom_Wydawcy, wydawca=identyczny, rok=2026, poziom=1)
    baker.make(Poziom_Wydawcy, wydawca=identyczny, rok=2027, poziom=1)
    baker.make(Poziom_Wydawcy, wydawca=rozbiezny, rok=2026, poziom=2)
    baker.make(Poziom_Wydawcy, wydawca=rozbiezny, rok=2027, poziom=1)
    # Alias z poziomem mógł zostać z czasów sprzed walidacji — omijamy
    # ``save()`` (który by to odrzucił), żeby odtworzyć taki stan bazy.
    Poziom_Wydawcy.objects.bulk_create(
        [Poziom_Wydawcy(wydawca=alias, rok=2026, poziom=1)]
    )
    return {
        "nowy": nowy,
        "identyczny": identyczny,
        "rozbiezny": rozbiezny,
        "alias": alias,
    }


# --- logika ------------------------------------------------------------------


@pytest.mark.django_db
def test_zaplanuj_niczego_nie_zapisuje(dane):
    przed = Poziom_Wydawcy.objects.count()

    plan = zaplanuj_kopiowanie(2026, 2027)

    assert Poziom_Wydawcy.objects.count() == przed
    assert [pw.wydawca for pw in plan.do_utworzenia] == [dane["nowy"]]
    assert plan.identyczne == 1
    assert [r.wydawca for r in plan.rozbieznosci] == [dane["rozbiezny"]]
    assert plan.pominiete_aliasy == 1


@pytest.mark.django_db
def test_zastosuj_tworzy_i_nie_nadpisuje(dane):
    utworzone = zastosuj_kopiowanie(zaplanuj_kopiowanie(2026, 2027))

    assert utworzone == 1
    assert Poziom_Wydawcy.objects.get(wydawca=dane["nowy"], rok=2027).poziom == 2
    assert Poziom_Wydawcy.objects.get(wydawca=dane["rozbiezny"], rok=2027).poziom == 1
    assert not Poziom_Wydawcy.objects.filter(wydawca=dane["alias"], rok=2027).exists()


@pytest.mark.django_db
def test_zaplanuj_ten_sam_rok():
    with pytest.raises(ValueError):
        zaplanuj_kopiowanie(2026, 2026)


@pytest.mark.django_db
def test_zastosuj_aktualizuje_liste_poziomow(denorms):
    """``bulk_create`` nie wysyła sygnałów — ``lista_poziomow`` odświeżają
    triggery django-denorm w bazie."""
    wydawca = baker.make(Wydawca)
    Poziom_Wydawcy.objects.create(wydawca=wydawca, rok=2026, poziom=2)
    denorms.flush()

    zastosuj_kopiowanie(zaplanuj_kopiowanie(2026, 2027))
    denorms.flush()

    wydawca.refresh_from_db()
    assert wydawca.lista_poziomow == [[2026, 2], [2027, 2]]


@pytest.mark.django_db
def test_zaplanuj_pomija_wydawcow_z_kosza():
    wydawca = baker.make(Wydawca)
    Poziom_Wydawcy.objects.create(wydawca=wydawca, rok=2026, poziom=2)
    wydawca.delete()  # do kosza (soft-delete)
    assert Wydawca.global_objects.get(pk=wydawca.pk).deleted_at is not None

    plan = zaplanuj_kopiowanie(2026, 2027)

    assert plan.do_utworzenia == []
    assert plan.pominiete_kosz == 1


# --- widok -------------------------------------------------------------------


@pytest.mark.django_db
def test_lista_wydawcow_ma_przycisk(admin_client):
    res = admin_client.get(reverse("admin:bpp_wydawca_changelist"))
    assert "📋 Kopiuj na kolejny rok" in res.content.decode()
    assert reverse(URL) in res.content.decode()


@pytest.mark.django_db
def test_formularz_domyslne_lata(admin_client, mocker):
    mocker.patch(
        "bpp.admin.wydawca.timezone.localdate",
        return_value=datetime.date(2026, 12, 16),
    )
    res = admin_client.get(reverse(URL))
    assert res.status_code == 200
    form = res.context["form"]
    assert form["rok_zrodlowy"].value() == 2026
    assert form["rok_docelowy"].value() == 2027


@pytest.mark.django_db
def test_podglad_niczego_nie_zapisuje(admin_client, dane):
    przed = Poziom_Wydawcy.objects.count()

    res = admin_client.post(
        reverse(URL), {"rok_zrodlowy": 2026, "rok_docelowy": 2027, "podglad": "1"}
    )

    assert res.status_code == 200
    assert Poziom_Wydawcy.objects.count() == przed
    tresc = res.content.decode()
    assert "Rozbieżny" in tresc
    assert reverse("admin:bpp_wydawca_change", args=[dane["rozbiezny"].pk]) in tresc
    assert res.context["plan"].identyczne == 1


@pytest.mark.django_db
def test_zastosuj(admin_client, dane):
    res = admin_client.post(
        reverse(URL),
        {
            "rok_zrodlowy": 2026,
            "rok_docelowy": 2027,
            "podglad_dla": "2026-2027",
            "zastosuj": "1",
        },
        follow=True,
    )

    assert res.redirect_chain[-1][0] == reverse("admin:bpp_wydawca_changelist")
    assert Poziom_Wydawcy.objects.get(wydawca=dane["nowy"], rok=2027).poziom == 2
    assert Poziom_Wydawcy.objects.get(wydawca=dane["rozbiezny"], rok=2027).poziom == 1
    komunikat = str(list(res.context["messages"])[0])
    assert "utworzono 1" in komunikat
    assert "pominięto 1 rozbieżnych" in komunikat


@pytest.mark.django_db
def test_zastosuj_po_zmianie_lat_pokazuje_podglad(admin_client, dane):
    """Rok zmieniony po podglądzie → zamiast zapisu nowy podgląd."""
    res = admin_client.post(
        reverse(URL),
        {
            "rok_zrodlowy": 2026,
            "rok_docelowy": 2028,
            "podglad_dla": "2026-2027",
            "zastosuj": "1",
        },
    )

    assert res.status_code == 200
    assert not Poziom_Wydawcy.objects.filter(rok=2028).exists()


@pytest.mark.django_db
def test_ten_sam_rok_blad_walidacji(admin_client, dane):
    res = admin_client.post(
        reverse(URL),
        {
            "rok_zrodlowy": 2026,
            "rok_docelowy": 2026,
            "podglad_dla": "2026-2026",
            "zastosuj": "1",
        },
    )

    assert res.status_code == 200
    assert "Rok docelowy musi być inny" in res.content.decode()
    assert res.context["plan"] is None


@pytest.mark.django_db
def test_zastosuj_rownoczesny_zapis_bez_bledu_500(admin_client, dane, mocker):
    """Wpis dodany przez kogoś między planem a zapisem → komunikat, nie 500."""
    from django.db import IntegrityError

    mocker.patch(
        "bpp.admin.wydawca.zastosuj_kopiowanie", side_effect=IntegrityError
    )
    res = admin_client.post(
        reverse(URL),
        {
            "rok_zrodlowy": 2026,
            "rok_docelowy": 2027,
            "podglad_dla": "2026-2027",
            "zastosuj": "1",
        },
        follow=True,
    )

    assert res.status_code == 200
    assert "Nie zapisano zmian" in str(list(res.context["messages"])[0])


@pytest.mark.django_db
def test_grupa_wprowadzanie_danych_ma_dostep(staff_client):
    assert staff_client.get(reverse(URL)).status_code == 200


@pytest.mark.django_db
def test_staff_bez_grupy_dostaje_403(client, django_user_model, dane):
    u = django_user_model.objects.create_user(
        username="bezgrupy", password="has" + "lo123", is_staff=True
    )
    client.force_login(u)

    assert client.get(reverse(URL)).status_code == 403
    res = client.post(
        reverse(URL),
        {
            "rok_zrodlowy": 2026,
            "rok_docelowy": 2027,
            "podglad_dla": "2026-2027",
            "zastosuj": "1",
        },
    )
    assert res.status_code == 403
    assert not Poziom_Wydawcy.objects.filter(rok=2027, wydawca=dane["nowy"]).exists()


@pytest.mark.django_db
def test_zwykly_uzytkownik_przekierowany_do_logowania(client, django_user_model):
    u = django_user_model.objects.create_user(username="zwykly")
    Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    client.force_login(u)

    res = client.get(reverse(URL))

    assert res.status_code == 302
    assert "login" in res["Location"]
