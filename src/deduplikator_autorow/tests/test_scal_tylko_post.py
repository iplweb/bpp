"""Scalanie autorów zmienia dane, więc przyjmuje tylko POST z tokenem CSRF.

Zwykły link (GET) nie może scalić autorów, nawet gdy kliknie go zalogowany
redaktor.
"""

import pytest
from django.contrib.auth.models import Group
from django.test import Client
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Autor

URL = "deduplikator_autorow:scal_autorow"


@pytest.fixture
def redaktor(db):
    user = baker.make("bpp.BppUser", is_active=True)
    grp, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    user.groups.add(grp)
    return user


@pytest.mark.django_db
def test_scal_autorow_get_nie_scala(client, redaktor):
    main = baker.make("bpp.Autor")
    dup = baker.make("bpp.Autor")
    client.force_login(redaktor)

    res = client.get(
        reverse(URL),
        {"main_autor_id": main.pk, "duplicate_autor_id": dup.pk, "skip_pbn": "true"},
    )

    assert res.status_code == 405
    assert Autor.objects.filter(pk=dup.pk).exists()


@pytest.mark.django_db
def test_scal_autorow_post_bez_csrf_odrzucony(redaktor):
    main = baker.make("bpp.Autor")
    dup = baker.make("bpp.Autor")
    client = Client(enforce_csrf_checks=True)
    client.force_login(redaktor)

    res = client.post(
        reverse(URL),
        {"main_autor_id": main.pk, "duplicate_autor_id": dup.pk, "skip_pbn": "true"},
    )

    assert res.status_code == 403
    assert Autor.objects.filter(pk=dup.pk).exists()


@pytest.mark.django_db
def test_scal_autorow_post_ignoruje_parametry_z_adresu(client, redaktor):
    """Parametry scalania czytane są tylko z treści POST, nie z query stringu."""
    main = baker.make("bpp.Autor")
    dup = baker.make("bpp.Autor")
    client.force_login(redaktor)

    res = client.post(
        reverse(URL)
        + f"?main_autor_id={main.pk}&duplicate_autor_id={dup.pk}&skip_pbn=true",
    )

    assert res.status_code == 400
    assert Autor.objects.filter(pk=dup.pk).exists()


@pytest.mark.django_db
def test_scal_autorow_post_bez_grupy_odrzucony(client):
    main = baker.make("bpp.Autor")
    dup = baker.make("bpp.Autor")
    user = baker.make("bpp.BppUser", is_active=True)
    client.force_login(user)

    res = client.post(
        reverse(URL),
        {"main_autor_id": main.pk, "duplicate_autor_id": dup.pk, "skip_pbn": "true"},
    )

    assert res.status_code in (302, 403)
    assert Autor.objects.filter(pk=dup.pk).exists()


@pytest.mark.django_db
def test_reset_pominietych_get_nie_czysci_sesji(client, redaktor):
    client.force_login(redaktor)
    session = client.session
    session["skipped_authors"] = [1, 2]
    session.save()

    res = client.get(reverse("deduplikator_autorow:reset_skipped_authors"))

    assert res.status_code == 405
    assert client.session.get("skipped_authors") == [1, 2]


@pytest.mark.django_db
def test_reset_pominietych_post_czysci_sesje(client, redaktor):
    client.force_login(redaktor)
    session = client.session
    session["skipped_authors"] = [1, 2]
    session.save()

    res = client.post(reverse("deduplikator_autorow:reset_skipped_authors"))

    assert res.status_code == 302
    assert "skipped_authors" not in client.session
