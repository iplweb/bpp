"""Lookupy grappelli nie omijają uprawnień admina (GHSA-3647-fpv3-v4gj).

Poprawka jest w django-grappelli 5.0.2 / 4.0.6. BPP używa forka grappelli
(zakładki formularza), więc te testy pilnują, żeby przy kolejnym
przenoszeniu forka na nowe wydanie poprawka nie zginęła.
"""

import json

import pytest
from django.contrib.auth.models import Group, Permission
from model_bakery import baker

from bpp.models import BppUser, Jezyk

RELATED_URL = "/grappelli/lookup/related/"
M2M_URL = "/grappelli/lookup/m2m/"
AUTOCOMPLETE_URL = "/grappelli/lookup/autocomplete/"


@pytest.fixture
def staff_client(client, db):
    user = baker.make(BppUser, is_staff=True, is_active=True, is_superuser=False)
    client.force_login(user)
    client.user = user
    return client


def _dane(res):
    """Obiekty zwrócone przez lookup (bez pustej odpowiedzi „nic”)."""
    assert res.status_code in (200, 403)
    if res.status_code == 403:
        return []
    return [x for x in json.loads(res.content) if x.get("value") is not None]


@pytest.mark.django_db
@pytest.mark.parametrize("url", [RELATED_URL, M2M_URL])
def test_staff_bez_uprawnien_nie_widzi_uzytkownikow(staff_client, url):
    res = staff_client.get(
        url,
        {
            "object_id": str(staff_client.user.pk),
            "app_label": "bpp",
            "model_name": "bppuser",
        },
    )
    assert _dane(res) == []


@pytest.mark.django_db
def test_staff_bez_uprawnien_autocomplete(staff_client):
    res = staff_client.get(
        AUTOCOMPLETE_URL,
        {"term": "a", "app_label": "bpp", "model_name": "bppuser"},
    )
    assert _dane(res) == []


@pytest.mark.django_db
def test_model_spoza_admina_odrzucony(admin_client):
    res = admin_client.get(
        RELATED_URL,
        {
            "object_id": admin_client.session.session_key,
            "app_label": "sessions",
            "model_name": "session",
        },
    )
    assert _dane(res) == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    "lookup,prawdziwy_prefiks",
    [
        ("password__startswith", lambda u: u.password[:8]),
        ("groups__name__startswith", lambda u: "tajn"),
    ],
)
def test_query_string_nie_jest_wyrocznia(
    admin_client, admin_user, lookup, prawdziwy_prefiks
):
    """Odpowiedź nie może zależeć od tego, czy wartość pasuje do filtra."""
    admin_user.groups.add(Group.objects.create(name="tajna-grupa"))

    def zapytaj(prefiks):
        return admin_client.get(
            RELATED_URL,
            {
                "object_id": str(admin_user.pk),
                "app_label": "bpp",
                "model_name": "bppuser",
                "query_string": f"{lookup}={prefiks}",
            },
        ).content

    assert zapytaj(prawdziwy_prefiks(admin_user)) == zapytaj("~nie-pasuje~")


@pytest.mark.django_db
def test_to_field_wrazliwy_odrzucony(admin_client, admin_user):
    res = admin_client.get(
        RELATED_URL,
        {
            "object_id": admin_user.password,
            "app_label": "bpp",
            "model_name": "bppuser",
            "to_field": "password",
        },
    )
    assert _dane(res) == []


@pytest.mark.django_db
def test_lookup_z_uprawnieniem_view_zwraca_etykiete(staff_client):
    staff_client.user.user_permissions.add(
        Permission.objects.get(content_type__app_label="bpp", codename="view_jezyk")
    )
    jezyk = baker.make(Jezyk, nazwa="klingoński", widoczny=True)
    res = staff_client.get(
        RELATED_URL,
        {
            "object_id": str(jezyk.pk),
            "app_label": "bpp",
            "model_name": "jezyk",
            "to_field": "id",
            "query_string": "widoczny=1:_to_field=id",
        },
    )
    data = _dane(res)
    assert data[0]["value"] == str(jezyk.pk)
    assert "klingoński" in data[0]["label"]


@pytest.mark.django_db
def test_m2m_lookup_z_uprawnieniem_view(staff_client):
    staff_client.user.user_permissions.add(
        Permission.objects.get(content_type__app_label="bpp", codename="view_jezyk")
    )
    j1 = baker.make(Jezyk, nazwa="aaa1")
    j2 = baker.make(Jezyk, nazwa="bbb2")
    res = staff_client.get(
        M2M_URL,
        {
            "object_id": f"{j1.pk},{j2.pk}",
            "app_label": "bpp",
            "model_name": "jezyk",
        },
    )
    labels = [x["label"] for x in _dane(res)]
    assert any("aaa1" in x for x in labels)
    assert any("bbb2" in x for x in labels)


@pytest.mark.django_db
def test_autocomplete_nieznany_model(admin_client):
    res = admin_client.get(
        AUTOCOMPLETE_URL,
        {"term": "a", "app_label": "bpp", "model_name": "nieistnieje"},
    )
    assert res.status_code == 200
