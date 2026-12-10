import json

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import translation
from model_bakery import baker
from multiseek.logic import CONTAINS

from bpp.const import GR_WPROWADZANIE_DANYCH


@pytest.fixture
def uprawniony(client):
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True)
    client.force_login(u)
    return u


@pytest.mark.django_db
def test_endpoint_requires_permission(client):
    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=False)
    client.force_login(u)
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": "{}"})
    assert resp.status_code == 403


@pytest.mark.django_db
def test_endpoint_happy_path(client, uprawniony):
    # Frontend serializuje operatory pod aktywnym (polskim) jezykiem strony,
    # a request przechodzi przez LocaleMiddleware (LANGUAGE_CODE="pl"), wiec
    # str(CONTAINS) w payloadzie musi byc rozwiniete pod tym samym jezykiem
    # co mapa operatorow budowana po stronie endpointu — inaczej operator
    # bylby nieprzekladalny.
    with translation.override(settings.LANGUAGE_CODE):
        operator = str(CONTAINS)
    form = {
        "form_data": [
            None,
            {
                "field": "Tytuł pracy",
                "operator": operator,
                "value": "covid",
                "prev_op": None,
            },
        ],
        "ordering": {},
        "report_type": "0",
    }
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": json.dumps(form)})
    assert resp.status_code == 200
    data = resp.json()
    assert data["query"] == 'tytul_oryginalny ~ "covid"'
    assert data["warnings"] == []
    assert "model=rekord" in data["editor_url"]


@pytest.mark.django_db
def test_endpoint_bad_json(client, uprawniony):
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": "to nie jest json"})
    assert resp.status_code == 400


@pytest.mark.django_db
def test_endpoint_staff_in_group_allowed(client):
    from django.contrib.auth.models import Group

    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=True)
    grp, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    u.groups.add(grp)
    client.force_login(u)
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": "{}"})
    assert resp.status_code == 200


@pytest.mark.django_db
def test_endpoint_surfaces_warnings(client, uprawniony):
    with translation.override(settings.LANGUAGE_CODE):
        operator = str(CONTAINS)
    form = {
        "form_data": [
            None,
            {
                "field": "Nie ma pola",
                "operator": operator,
                "value": "x",
                "prev_op": None,
            },
        ],
        "ordering": {},
    }
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": json.dumps(form)})
    assert resp.status_code == 200
    data = resp.json()
    assert data["query"] == ""
    assert data["warnings"]  # co najmniej jedno ostrzeżenie


@pytest.mark.django_db
def test_template_filter_can_use_query_editor():
    from django.template import Context, Template

    su = baker.make("bpp.BppUser", is_superuser=True)
    plain = baker.make("bpp.BppUser", is_superuser=False, is_staff=False)
    tpl = Template("{% load query_editor %}{{ user|can_use_query_editor }}")
    assert tpl.render(Context({"user": su})) == "True"
    assert tpl.render(Context({"user": plain})) == "False"


def _formularz_z_warunkami(liczba):
    with translation.override(settings.LANGUAGE_CODE):
        operator = str(CONTAINS)
    warunek = {"field": "Tytuł pracy", "operator": operator, "value": "x"}
    return {
        "form_data": [None]
        + [{**warunek, "prev_op": None if i == 0 else "and"} for i in range(liczba)],
        "ordering": {},
    }


@pytest.mark.django_db
def test_endpoint_odrzuca_za_duzo_warunkow(client, uprawniony, settings):
    settings.MULTISEEK_MAX_FIELDS = 3
    resp = client.post(
        reverse("multiseek-do-djangoql"),
        {"json": json.dumps(_formularz_z_warunkami(4))},
    )
    assert resp.status_code == 400
    assert "najwyżej 3" in resp.json()["error"]


@pytest.mark.django_db
def test_endpoint_przyjmuje_formularz_w_limicie(client, uprawniony, settings):
    settings.MULTISEEK_MAX_FIELDS = 3
    resp = client.post(
        reverse("multiseek-do-djangoql"),
        {"json": json.dumps(_formularz_z_warunkami(3))},
    )
    assert resp.status_code == 200
    assert resp.json()["query"]


@pytest.mark.django_db
def test_endpoint_limit_liczy_warunki_w_podgrupach(client, uprawniony, settings):
    settings.MULTISEEK_MAX_FIELDS = 3
    form = _formularz_z_warunkami(2)
    form["form_data"].append(["and"] + _formularz_z_warunkami(2)["form_data"][1:])
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": json.dumps(form)})
    assert resp.status_code == 400
    assert "error" in resp.json()


@pytest.mark.django_db
def test_endpoint_odrzuca_zbyt_glebokie_zagniezdzenie(client, uprawniony):
    grupa = [None]
    for _ in range(200):
        grupa = ["and", grupa]
    resp = client.post(
        reverse("multiseek-do-djangoql"),
        {"json": json.dumps({"form_data": [None, grupa]})},
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "Niepoprawna struktura formularza."


@pytest.mark.django_db
def test_endpoint_odrzuca_bardzo_gleboki_json_bez_bledu_500(client, uprawniony):
    raw = '{"form_data": ' + "[" * 100000 + "]" * 100000 + "}"
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": raw})
    assert resp.status_code == 400


def _formularz_z_wartoscia(wartosc, liczba=1):
    form = _formularz_z_warunkami(liczba)
    for warunek in form["form_data"][1:]:
        warunek["value"] = wartosc
    return form


@pytest.mark.django_db
def test_endpoint_odrzuca_za_dluga_wartosc(client, uprawniony):
    from bpp.multiseek_registry.djangoql_export import MAKS_DLUGOSC_WARTOSCI

    resp = client.post(
        reverse("multiseek-do-djangoql"),
        {"json": json.dumps(_formularz_z_wartoscia("x" * (MAKS_DLUGOSC_WARTOSCI + 1)))},
    )
    assert resp.status_code == 400
    assert f"najwyżej {MAKS_DLUGOSC_WARTOSCI} znaków" in resp.json()["error"]


@pytest.mark.django_db
def test_endpoint_przyjmuje_wartosc_na_granicy_limitu(client, uprawniony):
    from bpp.multiseek_registry.djangoql_export import MAKS_DLUGOSC_WARTOSCI

    resp = client.post(
        reverse("multiseek-do-djangoql"),
        {"json": json.dumps(_formularz_z_wartoscia("x" * MAKS_DLUGOSC_WARTOSCI))},
    )
    assert resp.status_code == 200
    assert resp.json()["query"]


@pytest.mark.django_db
def test_endpoint_odrzuca_za_dluga_wartosc_w_podgrupie(client, uprawniony):
    from bpp.multiseek_registry.djangoql_export import MAKS_DLUGOSC_WARTOSCI

    form = _formularz_z_warunkami(1)
    podgrupa = _formularz_z_wartoscia("x" * (MAKS_DLUGOSC_WARTOSCI + 1))
    form["form_data"].append(["and"] + podgrupa["form_data"][1:])
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": json.dumps(form)})
    assert resp.status_code == 400
    assert "za długa" in resp.json()["error"]


@pytest.mark.django_db
def test_endpoint_odrzuca_zagniezdzona_strukture_w_wartosci(client, uprawniony):
    wartosc = []
    for _ in range(600):
        wartosc = [wartosc]
    resp = client.post(
        reverse("multiseek-do-djangoql"),
        {"json": json.dumps(_formularz_z_wartoscia(wartosc))},
    )
    assert resp.status_code == 400
    assert "za długa" in resp.json()["error"]


@pytest.mark.django_db
def test_endpoint_odrzuca_za_dlugie_zapytanie(client, uprawniony, settings):
    from bpp.multiseek_registry.djangoql_export import (
        MAKS_DLUGOSC_WARTOSCI,
        MAKS_DLUGOSC_ZAPYTANIA,
    )

    liczba = MAKS_DLUGOSC_ZAPYTANIA // MAKS_DLUGOSC_WARTOSCI + 1
    settings.MULTISEEK_MAX_FIELDS = liczba
    resp = client.post(
        reverse("multiseek-do-djangoql"),
        {
            "json": json.dumps(
                _formularz_z_wartoscia("x" * MAKS_DLUGOSC_WARTOSCI, liczba)
            )
        },
    )
    assert resp.status_code == 400
    assert f"najwyżej {MAKS_DLUGOSC_ZAPYTANIA} znaków" in resp.json()["error"]


# --- limity rozmiaru surowego formularza i elementów struktury -------------


@pytest.mark.django_db
def test_endpoint_odrzuca_za_duzy_surowy_formularz(client, uprawniony):
    from bpp.multiseek_registry.djangoql_export import MAKS_ROZMIAR_FORMULARZA

    form = _formularz_z_warunkami(1)
    form["ordering"] = {"x": "y" * MAKS_ROZMIAR_FORMULARZA}
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": json.dumps(form)})
    assert resp.status_code == 400
    assert f"najwyżej {MAKS_ROZMIAR_FORMULARZA} znaków" in resp.json()["error"]


def _dlugi_tekst():
    from bpp.multiseek_registry.djangoql_export import MAKS_DLUGOSC_ELEMENTU

    return "x" * (MAKS_DLUGOSC_ELEMENTU + 1)


@pytest.mark.parametrize("klucz", ["field", "operator", "prev_op"])
@pytest.mark.django_db
def test_endpoint_odrzuca_za_dlugi_element_warunku(client, uprawniony, klucz):
    from bpp.multiseek_registry.djangoql_export import MAKS_DLUGOSC_ELEMENTU

    form = _formularz_z_warunkami(2)
    form["form_data"][2][klucz] = _dlugi_tekst()
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": json.dumps(form)})
    assert resp.status_code == 400
    assert f"najwyżej {MAKS_DLUGOSC_ELEMENTU} znaków" in resp.json()["error"]


@pytest.mark.django_db
def test_endpoint_odrzuca_za_dlugi_operator_grupy(client, uprawniony):
    form = _formularz_z_warunkami(1)
    form["form_data"].append(
        [_dlugi_tekst()] + _formularz_z_warunkami(1)["form_data"][1:]
    )
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": json.dumps(form)})
    assert resp.status_code == 400
    assert "za długi" in resp.json()["error"]


@pytest.mark.django_db
def test_endpoint_dlugie_nieznane_pole_nie_daje_dlugiego_ostrzezenia(
    client, uprawniony
):
    from bpp.multiseek_registry.djangoql_export import (
        MAKS_DLUGOSC_ELEMENTU,
        MAKS_DLUGOSC_ETYKIETY_W_OSTRZEZENIU,
    )

    form = _formularz_z_warunkami(1)
    form["form_data"][1]["field"] = "x" * MAKS_DLUGOSC_ELEMENTU
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": json.dumps(form)})
    assert resp.status_code == 200
    warnings = resp.json()["warnings"]
    assert warnings
    for ostrzezenie in warnings:
        assert len(ostrzezenie) < MAKS_DLUGOSC_ETYKIETY_W_OSTRZEZENIU + 50


@pytest.mark.django_db
def test_endpoint_ogranicza_liczbe_ostrzezen(client, uprawniony):
    from bpp.multiseek_registry.djangoql_export import MAKS_LICZBA_OSTRZEZEN

    liczba = MAKS_LICZBA_OSTRZEZEN * 3
    form = _formularz_z_warunkami(liczba)
    for i, warunek in enumerate(form["form_data"][1:]):
        warunek["field"] = f"Nie ma pola {i}"
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": json.dumps(form)})
    assert resp.status_code == 200
    warnings = resp.json()["warnings"]
    assert len(warnings) == MAKS_LICZBA_OSTRZEZEN + 1
    assert f"{liczba - MAKS_LICZBA_OSTRZEZEN} kolejnych" in warnings[-1]


@pytest.mark.django_db
def test_endpoint_przyjmuje_duzy_poprawny_formularz(client, uprawniony):
    from multiseek.logic import get_max_fields

    from bpp.multiseek_registry.djangoql_export import MAKS_ROZMIAR_FORMULARZA

    # Formularz z przeglądarki przy domyślnym limicie liczby warunków,
    # z polskimi znakami i krótkimi wartościami (dłuższe przekroczyłyby
    # już limit długości wynikowego zapytania).
    form = _formularz_z_wartoscia("żółw", get_max_fields())
    raw = json.dumps(form, ensure_ascii=False)
    assert len(raw) < MAKS_ROZMIAR_FORMULARZA
    resp = client.post(reverse("multiseek-do-djangoql"), {"json": raw})
    assert resp.status_code == 200
    assert resp.json()["query"].count("żółw") == get_max_fields()
