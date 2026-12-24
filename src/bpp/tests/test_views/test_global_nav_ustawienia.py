"""Szybkie wyszukiwanie w module redagowania znajduje ustawienia Uczelni."""

import pytest
from django.contrib.auth.models import Permission
from django.http.response import HttpResponseBadRequest, HttpResponseRedirect
from django.urls import reverse
from django.utils.http import urlencode
from model_bakery import baker

from bpp.models.profile import BppUser
from bpp.views.autocomplete.ustawienia import normalizuj
from bpp.views.global_nav import global_nav_redir


def _ustawienia(client, q):
    url = reverse("bpp:admin-navigation-autocomplete") + "?" + urlencode({"q": q})
    res = client.get(url)
    assert res.status_code == 200
    for grupa in res.json()["results"]:
        if grupa["text"] == "Ustawienia uczelni":
            return [wynik["id"] for wynik in grupa["children"]]
    return []


def test_normalizuj_bez_ogonkow_i_wielkich_liter():
    assert normalizuj("Domyślnie ZAZNACZAJ, że Łódź") == "domyslnie zaznaczaj, ze lodz"
    assert normalizuj("pokazuj_raport_autora") == "pokazuj raport autora"


@pytest.mark.django_db
def test_admin_nav_znajduje_ustawienie_uczelni(admin_client, uczelnia):
    ids = _ustawienia(admin_client, "pokazuj raport autora")

    assert f"ustawienie:uczelnia:{uczelnia.pk}:pokazuj_raport_autora_za_4_lata" in ids


@pytest.mark.django_db
def test_admin_nav_ustawienie_bez_polskich_znakow(admin_client, uczelnia):
    ids = _ustawienia(admin_client, "domyslnie zaznaczaj afiliuje")

    assert ids == [f"ustawienie:uczelnia:{uczelnia.pk}:domyslnie_afiliuje"]


@pytest.mark.django_db
def test_admin_nav_ustawienia_bez_uprawnien_do_uczelni(client, uczelnia):
    user = baker.make(BppUser, is_staff=True)
    client.force_login(user)

    assert _ustawienia(client, "pokazuj raport autora") == []


@pytest.mark.django_db
def test_admin_nav_integracje_tylko_dla_superuzytkownika(
    client, admin_client, uczelnia
):
    user = baker.make(BppUser, is_staff=True)
    user.user_permissions.add(
        Permission.objects.get(
            codename="change_uczelnia", content_type__app_label="bpp"
        )
    )
    client.force_login(user)

    pole_pbn = f"ustawienie:uczelnia:{uczelnia.pk}:pbn_app_token"
    assert pole_pbn in _ustawienia(admin_client, "pbn")
    assert pole_pbn not in _ustawienia(client, "pbn")
    # Zwykłe opcje uczelni redaktor z uprawnieniem nadal znajduje.
    assert _ustawienia(client, "pokazuj raport autora")


def _redir(param):
    class FakeRequest:
        method = "GET"
        GET = {"source": "admin"}

    return global_nav_redir(FakeRequest(), param)


def test_global_nav_redir_ustawienie():
    res = _redir("ustawienie:uczelnia:5:pokazuj_raport_autora_za_4_lata")

    assert isinstance(res, HttpResponseRedirect)
    assert res.url == (
        reverse("admin:bpp_uczelnia_change", args=(5,))
        + "#ustawienie-pokazuj_raport_autora_za_4_lata"
    )


@pytest.mark.parametrize(
    "param",
    [
        "ustawienie:uczelnia:x:pole",
        "ustawienie:uczelnia:1:<script>",
        "ustawienie:autor:1:pole",
        "ustawienie:uczelnia:1",
    ],
)
def test_global_nav_redir_ustawienie_niepoprawne(param):
    assert isinstance(_redir(param), HttpResponseBadRequest)
