"""Dekorator ``bpp.permissions.group_required``."""

import json

import pytest
from django.conf import settings
from django.contrib.auth.models import AnonymousUser, Group
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import resolve_url
from django.utils.decorators import method_decorator
from django.views import View

from bpp.permissions import group_required

GRUPA = "grupa testowa"


@group_required(GRUPA)
def widok_funkcyjny(request, *args, **kwargs):
    """Opis widoku."""
    return JsonResponse({"args": args, "kwargs": kwargs})


@method_decorator(group_required(GRUPA), name="dispatch")
class WidokKlasowy(View):
    def get(self, request, *args, **kwargs):
        return JsonResponse({"args": args, "kwargs": kwargs})


class WidokPotomny(WidokKlasowy):
    """Dziedziczy bramkę z klasy bazowej."""


WIDOKI = pytest.mark.parametrize(
    "widok",
    [widok_funkcyjny, WidokKlasowy.as_view(), WidokPotomny.as_view()],
    ids=["funkcyjny", "klasowy", "potomny"],
)


@pytest.fixture
def uzytkownik(django_user_model):
    return django_user_model.objects.create_user(username="ktos")


def _request(rf, user):
    request = rf.get("/strona/", {"a": "1"})
    request.user = user
    return request


@WIDOKI
def test_group_required_anonim_na_logowanie_z_powrotem(widok, rf):
    odpowiedz = widok(_request(rf, AnonymousUser()))

    assert odpowiedz.status_code == 302
    assert odpowiedz.url == (f"{resolve_url(settings.LOGIN_URL)}?next=/strona/%3Fa%3D1")


@pytest.mark.django_db
@WIDOKI
def test_group_required_bez_grupy_odmowa(widok, rf, uzytkownik):
    uzytkownik.groups.add(Group.objects.create(name="inna grupa"))

    with pytest.raises(PermissionDenied):
        widok(_request(rf, uzytkownik))


@pytest.mark.django_db
@WIDOKI
def test_group_required_czlonek_grupy_przechodzi(widok, rf, uzytkownik):
    uzytkownik.groups.add(Group.objects.create(name=GRUPA))

    odpowiedz = widok(_request(rf, uzytkownik), 7, slug="x")

    assert json.loads(odpowiedz.content) == {"args": [7], "kwargs": {"slug": "x"}}


@pytest.mark.django_db
@WIDOKI
def test_group_required_superuser_bez_grupy_przechodzi(widok, rf, admin_user):
    assert not admin_user.groups.exists()

    assert widok(_request(rf, admin_user)).status_code == 200


def test_group_required_zachowuje_metadane_widoku():
    assert widok_funkcyjny.__name__ == "widok_funkcyjny"
    assert widok_funkcyjny.__doc__ == "Opis widoku."
