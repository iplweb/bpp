"""Szukanie i podział prac po osobie, która utworzyła lub zmieniła rekord."""

import json

import pytest
from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth.models import AnonymousUser, Group
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test import RequestFactory
from django.urls import reverse
from multiseek.logic import CONTAINS, DIFFERENT_NONE, EQUAL_NONE
from multiseek.views import MULTISEEK_SESSION_KEY

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.djangoql_schema import BppQLSchemaOgraniczony, RekordLLMSchema
from bpp.models import Autor, BppUser, Rekord, Wydawnictwo_Ciagle
from bpp.multiseek_registry import registry
from bpp.multiseek_registry.djangoql_export import multiseek_form_to_djangoql
from bpp.tests.util import any_autor, any_ciagle, any_zwarte
from bpp.views.zapytanie import wykonaj_zapytanie


@pytest.fixture
def prace(denorms, jednostka):
    """A: utworzyła Oleńka, zmienił Kmicic; B: Oleńka; C: Kmicic; D: bez wpisu."""
    olenka = BppUser.objects.create(
        username="olenka", first_name="Aleksandra", last_name="Billewiczówna"
    )
    kmicic = BppUser.objects.create(
        username="akmicic", first_name="Andrzej", last_name="Kmicic"
    )
    a, b, c, d = (
        fabryka(rok=2024, tytul_oryginalny=tytul)
        for fabryka, tytul in zip(
            (any_ciagle, any_zwarte, any_ciagle, any_ciagle), "ABCD", strict=True
        )
    )
    a.dodaj_autora(any_autor("Skrzetuski", "Jan"), jednostka)
    for kto, praca, flaga in (
        (olenka, a, ADDITION),
        (kmicic, a, ADDITION),  # twórcą jest osoba z najstarszego wpisu
        (kmicic, a, CHANGE),
        (kmicic, b, CHANGE),
        (olenka, b, ADDITION),
        (kmicic, c, ADDITION),
    ):
        LogEntry.objects.log_actions(kto.pk, [praca], flaga, single_object=True)
    # Ten sam numer, inny rodzaj obiektu: nie może się pomylić z pracą D.
    LogEntry.objects.create(
        user=kmicic,
        content_type=ContentType.objects.get_for_model(BppUser),
        object_id=str(d.pk),
        action_flag=ADDITION,
    )
    denorms.flush()
    return olenka, kmicic


def _tytuly(qs):
    return "".join(sorted(qs.values_list("tytul_oryginalny", flat=True)))


@pytest.mark.django_db
@pytest.mark.parametrize(
    "zapytanie, oczekiwane",
    [
        ('utworzyl = "Billewiczówna"', "AB"),
        ('utworzyl ~ "billewicz"', "AB"),
        ('utworzyl = "Aleksandra Billewiczówna"', "AB"),
        ('utworzyl = "olenka" and rok = 2024', "AB"),
        ('utworzyl != "olenka"', "CD"),
        ('utworzyl in ("olenka", "Kmicic")', "ABC"),
        ('utworzyl not in ("olenka", "Kmicic")', "D"),
        ("utworzyl = None", "D"),
        ("utworzyl != None", "ABC"),
        ('utworzyl = "nie ma takiej osoby"', ""),
        ('utworzyl = ""', ""),
        ('ostatnio_zmienil = "Kmicic"', "AC"),
        ('ostatnio_zmienil = "olenka"', "B"),
        ("ostatnio_zmienil = None", "D"),
    ],
)
def test_zapytanie_po_osobie(prace, zapytanie, oczekiwane):
    wynik = wykonaj_zapytanie("rekord", zapytanie)
    assert wynik.error is None
    assert _tytuly(wynik.queryset) == oczekiwane


@pytest.mark.django_db
def test_zapytanie_po_osobie_z_podpowiedzi_i_przez_relacje(prace):
    olenka, _ = prace
    wynik = wykonaj_zapytanie("rekord", f'utworzyl = "ktokolwiek #{olenka.pk}"')
    assert _tytuly(wynik.queryset) == "AB"
    wynik = wykonaj_zapytanie("autor", 'autorzy.rekord.utworzyl = "olenka"')
    assert [a.nazwisko for a in wynik.queryset] == ["Skrzetuski"]
    assert wykonaj_zapytanie("rekord", 'utworzyl > "olenka"').error


@pytest.mark.django_db
@pytest.mark.parametrize("pole", ["utworzyl", "ostatnio_zmienil"])
@pytest.mark.parametrize("warunek", ["= None", "!= None", '!= "olenka"'])
def test_duza_historia_nie_jest_przegladana_dla_kazdej_pracy(prace, pole, warunek):
    """``NOT IN`` z listą większą niż work_mem trwało na produkcyjnych danych
    ponad 5 minut (w planie: ``NOT (ANY (… (SubPlan 1).col1))``)."""
    qs = wykonaj_zapytanie("rekord", f"{pole} {warunek}").queryset
    with connection.cursor() as cursor:
        cursor.execute("SET LOCAL work_mem = '64kB'")
        cursor.execute(
            "INSERT INTO django_admin_log (action_time, object_id, object_repr,"
            " action_flag, change_message, content_type_id, user_id)"
            " SELECT now(), g::text, '', 1, '', %s, %s"
            " FROM generate_series(1000000, 1020000) g",
            [ContentType.objects.get_for_model(Wydawnictwo_Ciagle).pk, prace[0].pk],
        )
        cursor.execute("ANALYZE django_admin_log")
    plan = qs.explain()
    assert "ANY" not in plan.replace("= ANY ('{", ""), plan


@pytest.mark.django_db
def test_podpowiedzi_w_edytorze(admin_client, prace):
    res = admin_client.get(
        reverse("bpp:zapytanie_suggestions", kwargs={"model_key": "rekord"}),
        {"field": "bpp.rekord.utworzyl", "search": "bille"},
    )
    assert res.json()["items"] == [f"Billewiczówna Aleksandra (olenka) #{prace[0].pk}"]


@pytest.mark.django_db
def test_schemat_dla_ai_nie_zdradza_osob(prace):
    from djangoql.llm import describe_schema_for_llm

    opis = describe_schema_for_llm(
        RekordLLMSchema(Rekord), format="compact", max_fk_options=100
    )
    assert "utworzyl" in opis and "ostatnio_zmienil" in opis
    assert "Billewicz" not in opis and "olenka" not in opis
    for schemat in (RekordLLMSchema, BppQLSchemaOgraniczony):
        pola = schemat(Autor).models["bpp.autor"]
        assert "utworzyl" not in pola


UTWORZYL = {"pivot_row": "utworzyl", "pivot_sort": "suma"}


@pytest.mark.django_db
def test_tabela_w_zapytaniu_i_eksport(admin_client, prace):
    olenka, kmicic = prace
    GET = {"model": "rekord", "query": "rok = 2024", "postac": "pivot"}
    res = admin_client.get(reverse("bpp:zapytanie"), {**GET, **UTWORZYL})
    assert res.context["pivot"].row_totals == {olenka.pk: 2, kmicic.pk: 1, None: 1}
    # Podział przez autorów liczy się drugą strategią.
    res = admin_client.get(
        reverse("bpp:zapytanie"),
        {**GET, "pivot_row": "ostatnio_zmienil", "pivot_col": "dyscyplina"},
    )
    assert res.context["pivot"].row_totals == {olenka.pk: 1, kmicic.pk: 2, None: 1}
    plik = admin_client.get(
        reverse("bpp:zapytanie_eksport", kwargs={"export_format": "csv"}),
        {**GET, **UTWORZYL},
    )
    assert "Billewiczówna Aleksandra (olenka),2" in plik.content.decode()


def _formularz(osoba, pole="Utworzone przez", operator=EQUAL_NONE, **reszta):
    warunek = {
        "field": pole,
        "operator": str(operator),
        "value": osoba.pk if osoba else None,
        "prev_op": None,
    }
    return json.dumps({"form_data": [None, warunek], **reszta})


def _wyniki(client, formularz, **GET):
    return client.post(reverse("multiseek:results", query=GET), {"json": formularz})


@pytest.fixture
def redaktorka(client, normal_django_user):
    """Sama grupa „wprowadzanie danych”, bez superużytkownika."""
    normal_django_user.groups.add(
        Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0]
    )
    client.force_login(normal_django_user)
    return client


@pytest.mark.django_db
@pytest.mark.parametrize(
    "pole, operator, oczekiwane",
    [
        ("Utworzone przez", EQUAL_NONE, "AB"),
        ("Utworzone przez", DIFFERENT_NONE, "CD"),
        ("Ostatnio zmienione przez", EQUAL_NONE, "B"),
    ],
)
def test_wyszukiwanie_precyzyjne(redaktorka, prace, pole, operator, oczekiwane):
    olenka, _ = prace
    res = _wyniki(redaktorka, _formularz(olenka, pole, operator))
    assert res.status_code == 200
    assert _tytuly(res.context["object_list"]) == oczekiwane
    assert "Billewiczówna" in res.content.decode()  # opis warunku

    zapytanie = multiseek_form_to_djangoql(
        json.loads(_formularz(olenka, pole, operator)), registry
    )
    assert not zapytanie.warnings
    assert _tytuly(wykonaj_zapytanie("rekord", zapytanie.query).queryset) == oczekiwane


@pytest.mark.django_db
@pytest.mark.parametrize("etykieta", ["Utworzone przez", "Created by"])
@pytest.mark.parametrize("zalogowany", [False, True])
def test_precyzyjne_ukryte_przed_reszta(
    client, normal_django_user, prace, etykieta, zalogowany
):
    """Podrobiony formularz nie szuka po osobie i nie zdradza nazwiska."""
    if zalogowany:
        client.force_login(normal_django_user)
    olenka, _ = prace
    assert etykieta not in client.get(reverse("multiseek:index")).content.decode()

    res = _wyniki(client, _formularz(olenka, etykieta))
    assert _tytuly(res.context["object_list"]) == "ABCD"
    assert "Billewicz" not in res.content.decode()

    # Formularz wstawiony prosto do sesji (np. cudzy zapisany).
    sesja = client.session
    sesja[MULTISEEK_SESSION_KEY] = _formularz(olenka, etykieta)
    sesja.save()
    assert "Billewicz" not in client.get(reverse("multiseek:index")).content.decode()

    assert client.get(reverse("bpp:redaktorzy-autocomplete")).status_code == 403


@pytest.mark.django_db
def test_podpowiedzi_w_precyzyjnym(redaktorka, prace):
    assert (
        "Utworzone przez" in redaktorka.get(reverse("multiseek:index")).content.decode()
    )
    res = redaktorka.get(reverse("bpp:redaktorzy-autocomplete"), {"q": "kmic"})
    assert [r["id"] for r in res.json()["results"]] == [str(prace[1].pk)]


@pytest.mark.django_db
@pytest.mark.parametrize("redakcja", [False, True])
def test_tabela_w_precyzyjnym_tylko_dla_redakcji(client, admin_user, prace, redakcja):
    if redakcja:
        client.force_login(admin_user)
    bez_warunku = {
        "field": "Tytuł pracy",
        "operator": str(CONTAINS),
        "value": "",
        "prev_op": None,
    }
    request = RequestFactory().get("/")
    request.user = admin_user if redakcja else AnonymousUser()
    nr = [t.id for t in registry.get_report_types(request)].index("pivot")
    formularz = json.dumps({"form_data": [None, bez_warunku], "report_type": str(nr)})
    res = _wyniki(client, formularz, **UTWORZYL)
    assert res.context["pivot_row_dim"].key == ("utworzyl" if redakcja else "rok")
    assert ("utworzyl" in res.context["pivot_dimensions"]) is redakcja
    assert ("Billewicz" in res.content.decode()) is redakcja


@pytest.mark.django_db
@pytest.mark.parametrize("etykieta", ["Data utworzenia", "Date created"])
def test_istniejace_pole_niepubliczne_nie_dziala_dla_anonima(client, prace, etykieta):
    warunek = {
        "field": etykieta,
        "operator": str(registry.get_field_by_name(etykieta).ops[0]),
        "value": '["1990-01-01"]',
        "prev_op": None,
    }
    res = _wyniki(client, json.dumps({"form_data": [None, warunek]}))
    assert _tytuly(res.context["object_list"]) == "ABCD"
