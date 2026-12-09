"""Licznik filtrów admina (``filter-count``): uprawnienia i cache per użytkownik.

Endpoint zwraca liczbę rekordów pasujących do query stringa changelisty,
więc obowiązują go te same reguły, co samą listę: uprawnienie do oglądania
modelu oraz zawężenie querysetu (np. do uczelni). Wynik w cache nie może
przechodzić między użytkownikami.
"""

import pytest
from django.contrib import admin as djadmin
from django.contrib.auth.models import Permission
from django.core.cache.backends.locmem import LocMemCache
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory
from django.urls import reverse
from model_bakery import baker

from bpp.models import BppUser, Jednostka


@pytest.fixture
def wspolny_cache(mocker):
    """Prawdziwy cache zamiast DummyCache z ustawień testowych."""
    cache = LocMemCache("filter-count-test", {})
    mocker.patch("bpp.admin.core.cache", cache)
    yield cache
    cache.clear()


@pytest.mark.django_db
def test_filter_count_staff_bez_uprawnien_do_modelu_dostaje_403(client):
    from zglos_publikacje.models import Zgloszenie_Publikacji

    baker.make(Zgloszenie_Publikacji, email="ktos@example.com")
    user = BppUser.objects.create_user(
        username="staff_bez_uprawnien", password="x" + "y" * 8, is_staff=True
    )
    client.force_login(user)

    res = client.get(
        reverse("admin:zglos_publikacje_zgloszenie_publikacji_filter_count"),
        {"q": "ktos"},
    )

    assert res.status_code == 403


@pytest.mark.django_db
def test_filter_count_superuser_widzi_liczbe(admin_client):
    from zglos_publikacje.models import Zgloszenie_Publikacji

    baker.make(Zgloszenie_Publikacji, email="ktos@example.com")

    res = admin_client.get(
        reverse("admin:zglos_publikacje_zgloszenie_publikacji_filter_count"),
        {"q": "ktos"},
    )

    assert res.status_code == 200
    assert res.content == b"1"


def _request(user, uczelnia, query):
    request = RequestFactory().get("/admin/bpp/jednostka/filter-count/", query)
    request.user = user
    request._uczelnia = uczelnia
    return request


@pytest.mark.django_db
def test_filter_count_cache_nie_przechodzi_miedzy_uzytkownikami(
    wspolny_cache,
    uczelnia1,
    uczelnia2,
    jednostka_uczelnia1,
    jednostka_uczelnia2,
    superuser_multisite,
    staff_user_uczelnia1,
):
    staff_user_uczelnia1.user_permissions.add(
        Permission.objects.get(content_type__app_label="bpp", codename="view_jednostka")
    )
    staff = BppUser.objects.get(pk=staff_user_uczelnia1.pk)  # świeży cache perm.
    model_admin = djadmin.site._registry[Jednostka]
    query = {"q": "Jednostka Pierwsza"}

    wynik_superusera = model_admin.filter_count_view(
        _request(superuser_multisite, uczelnia1, query)
    )
    wynik_staff = model_admin.filter_count_view(_request(staff, uczelnia1, query))

    assert wynik_superusera.content == b"2"
    assert wynik_staff.content == b"1"


@pytest.mark.django_db
def test_filter_count_widok_bez_uprawnien_rzuca_permission_denied(
    wspolny_cache, uczelnia1, staff_user_uczelnia1
):
    model_admin = djadmin.site._registry[Jednostka]
    with pytest.raises(PermissionDenied):
        model_admin.filter_count_view(
            _request(staff_user_uczelnia1, uczelnia1, {"q": "x"})
        )
