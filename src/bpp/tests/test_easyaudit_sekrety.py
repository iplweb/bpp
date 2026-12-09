"""Sekrety integracji (pola ``EncryptedTextField``) nie trafiają do easy-audit.

Backend ``bpp.easyaudit_shim.BackendMaskujacySekrety`` maskuje je w
``changed_fields`` i ``object_json_repr`` nowych wpisów, a migracja
``0559_maskuj_sekrety_w_easyaudit`` — we wpisach zapisanych wcześniej.
"""

import importlib
import json
from types import SimpleNamespace

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.utils import timezone
from easyaudit.middleware.easyaudit import clear_request, set_current_user
from easyaudit.models import CRUDEvent
from model_bakery import baker

from bpp.easyaudit_shim import (
    MASKA,
    MASKA_ZMIANY,
    pola_szyfrowane,
    zamaskuj_changed_fields,
)
from bpp.models import Uczelnia

POLA = sorted(pola_szyfrowane(Uczelnia))


def _sekret(n=1):
    # Sklejane z kawałków, żeby skaner sekretów nie brał tego za prawdziwy.
    return "sekret-" + "testowy-" + "x7Q" + str(n)


@pytest.fixture
def zalogowany_uzytkownik(admin_user):
    set_current_user(admin_user)
    yield admin_user
    clear_request()


def _zdarzenia(obiekt, typ):
    return CRUDEvent.objects.filter(
        content_type=ContentType.objects.get_for_model(obiekt),
        object_id=str(obiekt.pk),
        event_type=typ,
    ).order_by("-pk")


def test_pola_szyfrowane_uczelni():
    # Strażnik: parametryzacja niżej musi mieć co sprawdzać.
    assert set(POLA) >= {
        "clarivate_password",
        "dspace_api_password",
        "orcid_client_secret",
        "pbn_app_token",
    }


@pytest.mark.django_db
@pytest.mark.parametrize("pole", POLA)
def test_zmiana_sekretu_nie_trafia_do_dziennika(
    pole, zalogowany_uzytkownik, django_capture_on_commit_callbacks
):
    pierwszy, drugi = _sekret(1), _sekret(2)
    with django_capture_on_commit_callbacks(execute=True):
        uczelnia = baker.make(Uczelnia)

    for stara, nowa in (("", pierwszy), (pierwszy, drugi)):
        with django_capture_on_commit_callbacks(execute=True):
            setattr(uczelnia, pole, nowa)
            uczelnia.save()

        zdarzenie = _zdarzenia(uczelnia, CRUDEvent.UPDATE).first()
        assert zdarzenie is not None
        for sekret in (pierwszy, drugi):
            assert sekret not in zdarzenie.changed_fields
            assert sekret not in zdarzenie.object_json_repr

        delta = json.loads(zdarzenie.changed_fields)
        oczekiwana_stara = MASKA if stara else ""
        assert delta[pole] == [oczekiwana_stara, MASKA_ZMIANY]
        assert json.loads(zdarzenie.object_json_repr)[0]["fields"][pole] == MASKA


@pytest.mark.django_db
def test_utworzenie_i_usuniecie_bez_sekretow(
    zalogowany_uzytkownik, django_capture_on_commit_callbacks
):
    sekrety = {pole: _sekret(i) for i, pole in enumerate(POLA)}
    with django_capture_on_commit_callbacks(execute=True):
        uczelnia = baker.make(Uczelnia, **sekrety)
    pk = uczelnia.pk
    with django_capture_on_commit_callbacks(execute=True):
        uczelnia.delete()
    uczelnia.pk = pk

    # Uczelnia jest soft-delete: usunięcie easyaudit loguje jako UPDATE.
    zdarzenia = CRUDEvent.objects.filter(
        content_type=ContentType.objects.get_for_model(uczelnia),
        object_id=str(pk),
    )
    assert {z.event_type for z in zdarzenia} >= {CRUDEvent.CREATE, CRUDEvent.UPDATE}
    for zdarzenie in zdarzenia:
        pola = json.loads(zdarzenie.object_json_repr)[0]["fields"]
        for pole, sekret in sekrety.items():
            assert sekret not in zdarzenie.object_json_repr
            assert sekret not in (zdarzenie.changed_fields or "")
            assert pola[pole] == MASKA


@pytest.mark.django_db
def test_zmiana_innego_pola_nie_maskuje_reszty(
    zalogowany_uzytkownik, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        uczelnia = baker.make(Uczelnia, nazwa="Stara nazwa")
    with django_capture_on_commit_callbacks(execute=True):
        uczelnia.nazwa = "Nowa nazwa"
        uczelnia.save()

    delta = json.loads(_zdarzenia(uczelnia, CRUDEvent.UPDATE).first().changed_fields)
    assert delta["nazwa"] == ["Stara nazwa", "Nowa nazwa"]


def test_zamaskuj_changed_fields_usuniecie_sekretu():
    delta = json.dumps({"pbn_app_token": [_sekret(), ""], "nazwa": ["a", "b"]})
    wynik = json.loads(zamaskuj_changed_fields(delta, ["pbn_app_token"]))
    assert wynik == {"pbn_app_token": [MASKA, ""], "nazwa": ["a", "b"]}


@pytest.mark.parametrize("tekst", [None, "", "null", "nie-json", "[]"])
def test_zamaskuj_changed_fields_nietypowe_wartosci(tekst):
    assert zamaskuj_changed_fields(tekst, ["pbn_app_token"]) == tekst


@pytest.mark.django_db
def test_migracja_maskuje_istniejace_wpisy(uczelnia, admin_user):
    migracja = importlib.import_module("bpp.migrations.0559_maskuj_sekrety_w_easyaudit")
    sekret = _sekret(9)
    ct_uczelnia = ContentType.objects.get_for_model(Uczelnia)

    def wpis(content_type, changed_fields):
        return CRUDEvent.objects.create(
            event_type=CRUDEvent.UPDATE,
            content_type=content_type,
            object_id=str(uczelnia.pk),
            object_repr="x",
            object_json_repr=json.dumps(
                [
                    {
                        "model": "bpp.uczelnia",
                        "pk": uczelnia.pk,
                        "fields": {"nazwa": "Uczelnia", "pbn_app_token": sekret},
                    }
                ]
            ),
            changed_fields=changed_fields,
            datetime=timezone.now(),
            user=admin_user,
        )

    stary = wpis(
        ct_uczelnia,
        json.dumps({"pbn_app_token": ["", sekret], "nazwa": ["a", "b"]}),
    )
    bez_delty = wpis(ct_uczelnia, "null")
    # Wpis innego modelu (inny content type) nie jest ruszany.
    inny = wpis(ContentType.objects.get_for_model(admin_user), "{}")

    migracja.maskuj(None, SimpleNamespace(connection=connection))

    stary.refresh_from_db()
    assert sekret not in stary.changed_fields
    assert sekret not in stary.object_json_repr
    assert json.loads(stary.changed_fields) == {
        "pbn_app_token": ["", MASKA_ZMIANY],
        "nazwa": ["a", "b"],
    }
    bez_delty.refresh_from_db()
    assert bez_delty.changed_fields == "null"
    assert sekret not in bez_delty.object_json_repr
    przed = inny.object_json_repr
    inny.refresh_from_db()
    assert inny.object_json_repr == przed

    # Idempotentna: drugi przebieg niczego nie psuje.
    migracja.maskuj(None, SimpleNamespace(connection=connection))
    stary.refresh_from_db()
    assert json.loads(stary.changed_fields)["pbn_app_token"] == ["", MASKA_ZMIANY]
