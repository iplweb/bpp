"""
Author-related autocomplete tests.

This module contains tests for:
- Author autocomplete functionality
- Discipline assignment autocomplete
- Status korekty autocomplete
- Author creation via autocomplete
"""

import json

import pytest

from bpp.models import Autor_Dyscyplina
from bpp.models.autor import Autor
from bpp.views.autocomplete import (
    AutorAutocomplete,
    PublicStatusKorektyAutocomplete,
)


def test_dyscyplina_naukowa_przypisanie_autocomplete(
    app, autor_jan_kowalski, dyscyplina1, dyscyplina2, rok
):
    """Test discipline assignment autocomplete with various states."""
    from django.urls import reverse

    res = app.get(reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete"))
    assert res.json["results"][0]["text"] == "Podaj autora"

    f = json.dumps({"autor": str(autor_jan_kowalski.id)})
    res = app.get(
        reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete"), {"forward": f}
    )
    assert res.json["results"][0]["text"] == "Podaj rok"

    f = json.dumps({"autor": str(autor_jan_kowalski.id), "rok": "fa"})
    res = app.get(
        reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete"), {"forward": f}
    )
    assert res.json["results"][0]["text"] == "Nieprawidłowy rok"

    f = json.dumps({"autor": str(autor_jan_kowalski.id), "rok": -10})
    res = app.get(
        reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete"), {"forward": f}
    )
    assert res.json["results"][0]["text"] == "Nieprawidłowy rok"

    f = json.dumps({"autor": str(autor_jan_kowalski.id), "rok": rok})
    res = app.get(
        reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete"), {"forward": f}
    )
    assert res.json["results"][0]["text"] == f"Brak przypisania dla roku {rok}"

    Autor_Dyscyplina.objects.create(
        autor=autor_jan_kowalski,
        rok=rok,
        dyscyplina_naukowa=dyscyplina2,
        subdyscyplina_naukowa=dyscyplina1,
    )

    f = json.dumps({"autor": str(autor_jan_kowalski.id), "rok": rok})
    res = app.get(
        reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete"), {"forward": f}
    )
    assert res.json["results"][0]["text"] == "druga dyscyplina"

    f = json.dumps({"autor": str(autor_jan_kowalski.id), "rok": rok})
    res = app.get(
        reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete"),
        {"forward": f, "q": "memetyka"},
    )
    assert res.json["results"][0]["text"] == "memetyka stosowana"


def test_dyscyplina_naukowa_przypisanie_autocomplete_brak_autora(
    app,
):
    """Test discipline assignment autocomplete when author is missing."""
    from django.urls import reverse

    res = app.get(
        reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete"),
        params={"forward": '{"autor": "", "rok": "2022"}'},
    )
    assert res.status_code == 200
    assert res.json["results"][0]["text"] == "Podaj autora"


def test_dyscyplina_naukowa_przypisanie_autocomplete_brak_drugiej(
    app, autor_jan_kowalski, dyscyplina1, dyscyplina2, rok
):
    """Test discipline assignment autocomplete when second discipline is missing."""
    from django.urls import reverse

    Autor_Dyscyplina.objects.create(
        autor=autor_jan_kowalski,
        rok=rok,
        dyscyplina_naukowa=dyscyplina2,
    )

    f = json.dumps({"autor": str(autor_jan_kowalski.id), "rok": str(rok)})
    res = app.get(
        reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete"), {"forward": f}
    )
    assert res.json["results"][0]["text"] == "druga dyscyplina"


@pytest.mark.django_db
def test_AutorAutocomplete_create_bug_1():
    """Test author creation via autocomplete with various input formats."""
    assert Autor.objects.count() == 0

    def autocomplete(s):
        a = AutorAutocomplete()
        a.q = s
        res = a.create_object(s)
        return res

    res = autocomplete("  fubar")

    assert res.pk == -1
    assert Autor.objects.count() == 0

    res = autocomplete("  fubar baz quux")
    assert res.pk != -1
    assert Autor.objects.count() == 1
    assert Autor.objects.first().nazwisko == "Fubar"
    assert Autor.objects.first().imiona == "Baz Quux"


@pytest.mark.django_db
def test_AutorAutocomplete_create_object_creates_log_entry(rf, admin_user, db):
    from django.contrib.admin.models import ADDITION, LogEntry
    from django.contrib.contenttypes.models import ContentType

    autor_count_before = Autor.objects.count()

    ac = AutorAutocomplete()
    ac.request = rf.post("/", data={"text": "Kowalski Jan"})
    ac.request.user = admin_user

    obj = ac.create_object("Kowalski Jan")

    assert obj.pk != -1
    assert Autor.objects.count() == autor_count_before + 1

    ct = ContentType.objects.get_for_model(Autor)
    log = LogEntry.objects.get(
        content_type=ct, object_id=str(obj.pk), action_flag=ADDITION
    )
    assert log.user == admin_user
    assert "autocomplete" in log.change_message


@pytest.mark.django_db
def test_Status_KorektyAutocomplete(statusy_korekt):
    """Test status korekty autocomplete filtering."""
    s = PublicStatusKorektyAutocomplete()
    s.q = None
    assert len(s.get_queryset()) == len(statusy_korekt)

    s = PublicStatusKorektyAutocomplete()
    s.q = "przed"
    assert len(s.get_queryset()) == 1


def _post_autor(user, text):
    """Pełne żądanie HTTP „utwórz autora”; wyjątek widoku → status 500."""
    from django.test import Client
    from django.urls import reverse

    client = Client(raise_request_exception=False)
    client.force_login(user)
    return client.post(reverse("bpp:autor-autocomplete"), {"text": text})


def _rownolegle(zadania, mocker):
    """Uruchom żądania w wątkach tak, żeby wszystkie wybrały slug, zanim
    którekolwiek zapisze autora (wyścig z GlitchTip BPP-2S)."""
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from autoslug import utils
    from django.db import connection

    bariera = threading.Barrier(len(zadania), timeout=30)
    oryginalna = utils.generate_unique_slug

    def z_bariera(*args, **kw):
        slug = oryginalna(*args, **kw)
        bariera.wait()
        return slug

    mocker.patch("autoslug.utils.generate_unique_slug", side_effect=z_bariera)

    def zadanie(args):
        try:
            return _post_autor(*args)
        finally:
            connection.close()

    with ThreadPoolExecutor(len(zadania)) as pula:
        return list(pula.map(zadanie, zadania))


@pytest.mark.django_db(transaction=True)
def test_podwojne_klikniecie_rownolegle_jeden_autor(admin_user, mocker):
    odp = _rownolegle([(admin_user, "Bezzubik Dorota")] * 2, mocker)

    assert [o.status_code for o in odp] == [200, 200]
    autor = Autor.objects.get(nazwisko="Bezzubik")
    assert {o.json()["id"] for o in odp} == {str(autor.pk)}


@pytest.mark.django_db(transaction=True)
def test_rownolegle_dwie_osoby_komunikat_zamiast_500(
    admin_user, django_user_model, mocker
):
    """Kto inny dodaje równolegle takiego samego autora: nie wiadomo, czy to
    ta sama osoba — drugi użytkownik dostaje komunikat."""
    inny = django_user_model.objects.create_superuser("inny", "i@example.com", "x")

    odp = _rownolegle(
        [(admin_user, "Bezzubik Dorota"), (inny, "Bezzubik Dorota")], mocker
    )

    assert [o.status_code for o in odp] == [200, 200]
    assert Autor.objects.filter(nazwisko="Bezzubik").count() == 1
    bledy = [o.json() for o in odp if "error" in o.json()]
    assert len(bledy) == 1
    assert "właśnie dodany" in bledy[0]["error"]


@pytest.mark.django_db
def test_podwojne_klikniecie_jedno_po_drugim_jeden_autor(admin_user):
    pierwsza = _post_autor(admin_user, "Bezzubik Dorota")
    druga = _post_autor(admin_user, "Bezzubik Dorota")

    assert pierwsza.json()["id"] == druga.json()["id"]
    assert Autor.objects.filter(nazwisko="Bezzubik").count() == 1


@pytest.mark.django_db
def test_celowe_utworzenie_drugiego_autora_o_tym_samym_nazwisku(admin_user):
    from datetime import timedelta

    from django.contrib.admin.models import LogEntry
    from django.utils import timezone

    pierwsza = _post_autor(admin_user, "Bezzubik Dorota")
    LogEntry.objects.update(action_time=timezone.now() - timedelta(seconds=30))
    druga = _post_autor(admin_user, "Bezzubik Dorota")

    assert pierwsza.json()["id"] != druga.json()["id"]
    assert set(
        Autor.objects.filter(nazwisko="Bezzubik").values_list("slug", flat=True)
    ) == {"Dorota-Bezzubik", "Dorota-Bezzubik-2"}


@pytest.mark.django_db
def test_inny_uzytkownik_tworzy_autora_o_tym_samym_nazwisku(
    admin_user, django_user_model
):
    inny = django_user_model.objects.create_superuser("inny", "i@example.com", "x")

    pierwsza = _post_autor(admin_user, "Bezzubik Dorota")
    druga = _post_autor(inny, "Bezzubik Dorota")

    assert pierwsza.json()["id"] != druga.json()["id"]


@pytest.mark.django_db
def test_inny_integrity_error_nie_jest_polykany(admin_user, rf, mocker):
    from django.db import IntegrityError

    mocker.patch.object(
        Autor.objects, "create_from_string", side_effect=IntegrityError("inny błąd")
    )
    ac = AutorAutocomplete()
    ac.request = rf.post("/")
    ac.request.user = admin_user
    with pytest.raises(IntegrityError, match="inny błąd"):
        ac.create_object("Bezzubik Dorota")
