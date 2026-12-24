"""Dostęp do importera autorów PBN: tylko grupy „wprowadzanie danych”,
„indeks autorów” i superużytkownik. Powiązywanie autorów zawężone do uczelni
bieżącego hosta (instalacja wielouczelniana, poza superużytkownikiem)."""

import json

import pytest
from django.contrib.auth.models import Group
from django.contrib.sites.models import Site
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_INDEKS_AUTOROW, GR_WPROWADZANIE_DANYCH
from bpp.models import Autor, Jednostka, Uczelnia
from importer_autorow_pbn.models import CachedScientistMatch, DoNotRemind
from pbn_api.models import Scientist


def _staff(django_user_model, nazwa, *grupy):
    user = django_user_model.objects.create_user(
        nazwa, password="haslo" + "-testowe-1", is_staff=True
    )
    for nazwa_grupy in grupy:
        user.groups.add(Group.objects.get_or_create(name=nazwa_grupy)[0])
    return user


@pytest.fixture
def naukowiec_bez_dopasowania(db):
    scientist = baker.make(
        Scientist,
        mongoId="naukowiec-1",
        from_institution_api=True,
        lastName="Nowak",
        name="Anna",
    )
    CachedScientistMatch.objects.create(scientist=scientist, matched_autor=None)
    return scientist


def _post(client, nazwa, *args, **data):
    return client.post(reverse(f"importer_autorow_pbn:{nazwa}", args=args), data)


@pytest.mark.django_db
def test_staff_bez_grupy_nie_powiaze_autora(
    client, django_user_model, naukowiec_bez_dopasowania
):
    client.force_login(_staff(django_user_model, "obsluga"))
    autor = baker.make(Autor, nazwisko="Nowak", imiona="Anna")

    res = _post(
        client,
        "link_scientist",
        naukowiec_bez_dopasowania.pk,
        autor_id=str(autor.pk),
    )

    assert res.status_code == 403
    autor.refresh_from_db()
    assert autor.pbn_uid_id is None


@pytest.mark.django_db
def test_staff_bez_grupy_nie_utworzy_autorow(
    client, django_user_model, naukowiec_bez_dopasowania
):
    client.force_login(_staff(django_user_model, "obsluga"))
    przed = Autor.objects.count()

    res = _post(client, "create_all_unmatched")

    assert res.status_code == 403
    assert Autor.objects.count() == przed


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa,args",
    [
        ("main", ()),
        ("rebuild", ()),
        ("link_all_scientists", ()),
        ("ignore_scientist", ("naukowiec-1",)),
        ("rebuild_start", ()),
    ],
)
def test_staff_bez_grupy_bez_dostepu_do_importera(
    client, django_user_model, naukowiec_bez_dopasowania, nazwa, args
):
    client.force_login(_staff(django_user_model, "obsluga"))
    url = reverse(f"importer_autorow_pbn:{nazwa}", args=args)

    assert client.get(url).status_code == 403
    assert client.post(url).status_code == 403
    assert not DoNotRemind.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("grupa", [GR_WPROWADZANIE_DANYCH, GR_INDEKS_AUTOROW])
def test_grupa_redakcyjna_powiaze_autora(
    client, django_user_model, naukowiec_bez_dopasowania, grupa
):
    client.force_login(_staff(django_user_model, "redaktor", grupa))
    autor = baker.make(Autor, nazwisko="Nowak", imiona="Anna")

    res = _post(
        client,
        "link_scientist",
        naukowiec_bez_dopasowania.pk,
        autor_id=str(autor.pk),
    )

    assert json.loads(res.content)["status"] == "success"
    autor.refresh_from_db()
    assert autor.pbn_uid_id == naukowiec_bez_dopasowania.pk


@pytest.mark.django_db
def test_grupa_redakcyjna_utworzy_autorow(
    client, django_user_model, naukowiec_bez_dopasowania
):
    client.force_login(_staff(django_user_model, "redaktor", GR_WPROWADZANIE_DANYCH))

    res = _post(client, "create_all_unmatched", pokaz_wszystkich="1")

    assert json.loads(res.content)["status"] == "success"
    assert Autor.objects.filter(pbn_uid_id=naukowiec_bez_dopasowania.pk).exists()


@pytest.fixture
def autor_drugiej_uczelni(uczelnia):
    site = baker.make(Site, domain="druga-importer.testserver", name="druga")
    uczelnia2 = Uczelnia.objects.create(skrot="DRI", nazwa="Druga", site=site)
    jednostka2 = Jednostka.objects.create(
        uczelnia=uczelnia2, skrot="J2", nazwa="Jednostka II", parent=None
    )
    autor = baker.make(Autor, nazwisko="Obca", imiona="Ewa")
    autor.dodaj_jednostke(jednostka2)
    return autor


@pytest.mark.django_db
def test_redaktor_nie_powiaze_autora_innej_uczelni(
    client, django_user_model, naukowiec_bez_dopasowania, autor_drugiej_uczelni
):
    client.force_login(_staff(django_user_model, "redaktor", GR_WPROWADZANIE_DANYCH))

    res = _post(
        client,
        "link_scientist",
        naukowiec_bez_dopasowania.pk,
        autor_id=str(autor_drugiej_uczelni.pk),
    )

    assert json.loads(res.content)["status"] == "error"
    autor_drugiej_uczelni.refresh_from_db()
    assert autor_drugiej_uczelni.pbn_uid_id is None


@pytest.mark.django_db
def test_superuser_powiaze_autora_innej_uczelni(
    admin_client, naukowiec_bez_dopasowania, autor_drugiej_uczelni
):
    res = _post(
        admin_client,
        "link_scientist",
        naukowiec_bez_dopasowania.pk,
        autor_id=str(autor_drugiej_uczelni.pk),
    )

    assert json.loads(res.content)["status"] == "success"
