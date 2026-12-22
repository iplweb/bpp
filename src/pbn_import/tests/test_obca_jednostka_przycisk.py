"""Strona „Import z PBN”: brak obcej jednostki naprawia się przyciskiem.

Komunikat na stronie czyta redaktor — nie może kazać uruchamiać poleceń
serwera (``manage.py``).
"""

import pytest
from django.contrib.auth.models import Group
from django.test import Client
from django.urls import reverse
from model_bakery import baker

from bpp.models import Jednostka, Uczelnia

pytestmark = pytest.mark.django_db


@pytest.fixture
def redaktor(django_user_model):
    user = baker.make(django_user_model)
    user.groups.add(Group.objects.get_or_create(name="wprowadzanie danych")[0])
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def uczelnia_bez_obcej():
    return baker.make(Uczelnia, skrot="TST", pbn_integracja=True)


def test_dashboard_bez_obcej_pokazuje_przycisk_a_nie_polecenie(
    redaktor, uczelnia_bez_obcej
):
    tresc = redaktor.get(reverse("pbn_import:dashboard")).content.decode()

    assert "Brak obcej jednostki" in tresc
    assert reverse("pbn_import:utworz_obca_jednostke") in tresc
    assert "manage.py" not in tresc


def test_przycisk_tworzy_obca_jednostke(redaktor, uczelnia_bez_obcej):
    odp = redaktor.post(reverse("pbn_import:utworz_obca_jednostke"), follow=True)

    uczelnia_bez_obcej.refresh_from_db()
    obca = uczelnia_bez_obcej.obca_jednostka
    assert obca is not None
    assert obca.uczelnia == uczelnia_bez_obcej
    assert obca.skupia_pracownikow is False
    tresc = odp.content.decode()
    assert "Utworzono obcą jednostkę" in tresc
    assert "Brak obcej jednostki" not in tresc


def test_przycisk_jest_idempotentny(redaktor, uczelnia_bez_obcej):
    url = reverse("pbn_import:utworz_obca_jednostke")
    redaktor.post(url)
    redaktor.post(url)

    assert (
        Jednostka.objects.filter(
            uczelnia=uczelnia_bez_obcej, nazwa__istartswith="Obca jednostka"
        ).count()
        == 1
    )


def test_obca_skupiajaca_pracownikow_wskazana_do_poprawy(redaktor, uczelnia_bez_obcej):
    """Przycisk by tego nie naprawił — strona wskazuje jednostkę do edycji,
    a flagi istniejącej jednostki nie zmieniamy za plecami użytkownika."""
    zla = baker.make(
        Jednostka, uczelnia=uczelnia_bez_obcej, skupia_pracownikow=True, nazwa="Zła"
    )
    # Uczelnia.save() odrzuca taki stan; w praktyce powstaje, gdy ktoś później
    # zaznaczy „skupia pracowników” w samej jednostce.
    Uczelnia.objects.filter(pk=uczelnia_bez_obcej.pk).update(obca_jednostka=zla)

    tresc = redaktor.get(reverse("pbn_import:dashboard")).content.decode()

    assert reverse("admin:bpp_jednostka_change", args=[zla.pk]) in tresc
    assert reverse("pbn_import:utworz_obca_jednostke") not in tresc
    assert "manage.py" not in tresc


def test_przycisk_wymaga_uprawnien(django_user_model, uczelnia_bez_obcej):
    client = Client()
    client.force_login(baker.make(django_user_model))

    odp = client.post(reverse("pbn_import:utworz_obca_jednostke"))

    assert odp.status_code == 403
    uczelnia_bez_obcej.refresh_from_db()
    assert uczelnia_bez_obcej.obca_jednostka is None
