"""Strona jednostki ``/bpp/jednostka/<slug>/``: jednostka innej uczelni niż
ta z domeny → 404; jednostka ukryta (``widoczna=False``) → dla nie-redaktora
tymczasowe przekierowanie do najbliższej widocznej jednostki nadrzędnej
(albo listy jednostek), redaktor widzi stronę; listy podjednostek bez
jednostek ukrytych dla nie-redaktora."""

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Jednostka


def _url(jednostka):
    return reverse("bpp:browse_jednostka", args=(jednostka.slug,))


def _redaktor(django_user_model):
    user = django_user_model.objects.create_user(
        username="redaktor-jednostki", password="x" + "y1"
    )
    user.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    return user


@pytest.fixture
def ukryta(jednostka_uczelnia1, settings):
    settings.ALLOWED_HOSTS = ["*"]
    return Jednostka.objects.create(
        uczelnia=jednostka_uczelnia1.uczelnia,
        parent=jednostka_uczelnia1,
        skrot="UKR-U1",
        nazwa="Jednostka Ukryta U1",
        widoczna=False,
    )


@pytest.mark.django_db
def test_jednostka_obcej_uczelni_404(
    client, site1, jednostka_uczelnia1, jednostka_uczelnia2, settings
):
    settings.ALLOWED_HOSTS = ["*"]

    res = client.get(_url(jednostka_uczelnia1), HTTP_HOST=site1.domain)
    assert res.status_code == 200
    res = client.get(_url(jednostka_uczelnia2), HTTP_HOST=site1.domain)

    assert res.status_code == 404


@pytest.mark.django_db
def test_ukryta_anonim_302_do_widocznej_nadrzednej(
    client, site1, jednostka_uczelnia1, ukryta
):
    res = client.get(_url(ukryta), HTTP_HOST=site1.domain)

    assert res.status_code == 302
    assert res["Location"] == _url(jednostka_uczelnia1)


@pytest.mark.django_db
def test_ukryta_przeskakuje_ukryte_nadrzedne(
    client, site1, wydzial_uczelnia1, jednostka_uczelnia1, ukryta
):
    jednostka_uczelnia1.widoczna = False
    jednostka_uczelnia1.save()

    res = client.get(_url(ukryta), HTTP_HOST=site1.domain)

    assert res.status_code == 302
    assert res["Location"] == _url(wydzial_uczelnia1)


@pytest.mark.django_db
def test_ukryta_bez_widocznej_nadrzednej_do_listy_jednostek(
    client, site1, wydzial_uczelnia1, settings
):
    settings.ALLOWED_HOSTS = ["*"]
    wydzial_uczelnia1.widoczna = False
    wydzial_uczelnia1.save()

    res = client.get(_url(wydzial_uczelnia1), HTTP_HOST=site1.domain)

    assert res.status_code == 302
    assert res["Location"] == reverse("bpp:browse_jednostki")


@pytest.mark.django_db
def test_ukryta_zwykly_zalogowany_302(
    client, site1, ukryta, django_user_model
):
    client.force_login(
        django_user_model.objects.create_user(username="zwykly", password="x" + "y1")
    )

    assert client.get(_url(ukryta), HTTP_HOST=site1.domain).status_code == 302


@pytest.mark.django_db
def test_ukryta_redaktor_200(client, site1, ukryta, django_user_model):
    client.force_login(_redaktor(django_user_model))

    res = client.get(_url(ukryta), HTTP_HOST=site1.domain)

    assert res.status_code == 200
    assert "Jednostka Ukryta U1" in res.content.decode()


@pytest.mark.django_db
def test_ukryta_redaktor_nie_trafia_do_cache_anonima(
    client, site1, ukryta, django_user_model
):
    """Strona ukrytej jednostki wyrenderowana redaktorowi nie może potem
    zostać podana anonimowi z ``cache_publiczny``."""
    redaktor = client
    redaktor.force_login(_redaktor(django_user_model))
    assert redaktor.get(_url(ukryta), HTTP_HOST=site1.domain).status_code == 200
    redaktor.logout()

    assert client.get(_url(ukryta), HTTP_HOST=site1.domain).status_code == 302


@pytest.mark.django_db
def test_lista_podrzednych_bez_ukrytych_dla_anonima(
    client, site1, jednostka_uczelnia1, ukryta, django_user_model
):
    Jednostka.objects.create(
        uczelnia=jednostka_uczelnia1.uczelnia,
        parent=jednostka_uczelnia1,
        skrot="JAW-U1",
        nazwa="Jednostka Jawna U1",
    )

    tresc = client.get(_url(jednostka_uczelnia1), HTTP_HOST=site1.domain)
    tresc = tresc.content.decode()
    assert "Jednostka Jawna U1" in tresc
    assert "Jednostka Ukryta U1" not in tresc

    client.force_login(_redaktor(django_user_model))
    tresc = client.get(_url(jednostka_uczelnia1), HTTP_HOST=site1.domain)
    assert "Jednostka Ukryta U1" in tresc.content.decode()


@pytest.mark.django_db
def test_nadrzedna_ukryta_nie_pokazywana_anonimowi(
    client, site1, wydzial_uczelnia1, jednostka_uczelnia1, settings
):
    settings.ALLOWED_HOSTS = ["*"]
    dziecko = Jednostka.objects.create(
        uczelnia=jednostka_uczelnia1.uczelnia,
        parent=jednostka_uczelnia1,
        skrot="DZ-U1",
        nazwa="Jednostka Dziecko U1",
    )
    jednostka_uczelnia1.widoczna = False
    jednostka_uczelnia1.save()

    tresc = client.get(_url(dziecko), HTTP_HOST=site1.domain).content.decode()

    assert "Jednostka Pierwsza U1" not in tresc
    assert "Wydział Pierwszy U1" in tresc
