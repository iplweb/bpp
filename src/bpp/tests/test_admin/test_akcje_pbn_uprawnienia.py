"""Akcje admina wysyłające do PBN — tylko grupa „wprowadzanie danych”
i superużytkownik. Samo prawo podglądu/edycji modelu nie wystarcza."""

from unittest.mock import patch

import pytest
from django.contrib import admin
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.messages.storage.fallback import FallbackStorage
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import BppUser, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte
from pbn_api.models import SentData
from pbn_export_queue.models import PBN_Export_Queue

AKCJE = [
    (Wydawnictwo_Ciagle, "wyslij_do_pbn"),
    (Wydawnictwo_Ciagle, "wyslij_do_pbn_w_tle"),
    (Wydawnictwo_Zwarte, "wyslij_do_pbn"),
    (Wydawnictwo_Zwarte, "wyslij_do_pbn_w_tle"),
    (SentData, "wyslij_ponownie"),
    (SentData, "wyslij_ponownie_force"),
    (PBN_Export_Queue, "resend_to_pbn_action"),
]


def _staff_z_prawami_modelu(model, username="staff"):
    """Konto z pełnymi prawami do modelu, ale BEZ grupy redaktorskiej."""
    user = BppUser.objects.create_user(username=username, is_staff=True)
    user.user_permissions.add(
        *Permission.objects.filter(
            content_type=ContentType.objects.get_for_model(model)
        )
    )
    return user


def _request(rf, user):
    request = rf.post("/")
    request.user = user
    request.session = {}
    request._messages = FallbackStorage(request)
    return request


@pytest.mark.django_db
@pytest.mark.parametrize(("model", "akcja"), AKCJE)
def test_akcja_pbn_niedostepna_bez_grupy(rf, model, akcja):
    modeladmin = admin.site._registry[model]
    request = _request(rf, _staff_z_prawami_modelu(model))

    assert akcja not in modeladmin.get_actions(request)


@pytest.mark.django_db
@pytest.mark.parametrize(("model", "akcja"), AKCJE)
def test_akcja_pbn_dostepna_dla_grupy_wprowadzanie_danych(rf, model, akcja):
    modeladmin = admin.site._registry[model]
    user = _staff_z_prawami_modelu(model)
    user.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])

    assert akcja in modeladmin.get_actions(_request(rf, user))


@pytest.mark.django_db
@pytest.mark.parametrize(("model", "akcja"), AKCJE)
def test_akcja_pbn_dostepna_dla_superusera(rf, admin_user, model, akcja):
    modeladmin = admin.site._registry[model]

    assert akcja in modeladmin.get_actions(_request(rf, admin_user))


@pytest.mark.django_db
def test_wyslij_do_pbn_wywolana_bez_uprawnien_nic_nie_wysyla(rf):
    """Sprawdzenie wewnątrz akcji — także gdy ktoś pominie ``get_actions``."""
    from bpp.admin.actions import wyslij_do_pbn, wyslij_do_pbn_w_tle

    rekord = baker.make(Wydawnictwo_Ciagle)
    modeladmin = admin.site._registry[Wydawnictwo_Ciagle]
    request = _request(rf, _staff_z_prawami_modelu(Wydawnictwo_Ciagle))
    qs = Wydawnictwo_Ciagle.objects.filter(pk=rekord.pk)

    with (
        patch("bpp.admin.actions.sprobuj_wyslac_do_pbn_gui") as wysylka,
        patch("bpp.admin.actions.queue_pbn_export_batch") as kolejka,
    ):
        wyslij_do_pbn(modeladmin, request, qs)
        wyslij_do_pbn_w_tle(modeladmin, request, qs)

    wysylka.assert_not_called()
    kolejka.delay.assert_not_called()
    assert any("Niczego nie wysłano" in str(m) for m in request._messages)


@pytest.mark.django_db
def test_wyslij_ponownie_sentdata_bez_uprawnien_nic_nie_wysyla(rf):
    modeladmin = admin.site._registry[SentData]
    request = _request(rf, _staff_z_prawami_modelu(SentData))

    with patch("pbn_api.admin.sentdata.sprobuj_wyslac_do_pbn_gui") as wysylka:
        modeladmin.wyslij_ponownie(request, [baker.prepare(SentData)])
        modeladmin.wyslij_ponownie_force(request, [baker.prepare(SentData)])

    wysylka.assert_not_called()


@pytest.mark.django_db
def test_kolejka_resend_bez_uprawnien_nic_nie_wysyla(rf, admin_user):
    wpis = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle),
        zamowil=admin_user,
        zakonczono_pomyslnie=False,
    )
    modeladmin = admin.site._registry[PBN_Export_Queue]
    request = _request(rf, _staff_z_prawami_modelu(PBN_Export_Queue))

    with patch.object(PBN_Export_Queue, "sprobuj_wyslac_do_pbn") as wysylka:
        modeladmin.resend_to_pbn_action(
            request, PBN_Export_Queue.objects.filter(pk=wpis.pk)
        )

    wysylka.assert_not_called()
    wpis.refresh_from_db()
    assert wpis.zakonczono_pomyslnie is False


# --- „Zapisz i wyślij do PBN” w formularzu rekordu ---------------------------

PRZYCISKI_PBN = ("_continue_and_pbn", "_continue_and_pbn_later")


def _request_z_przyciskiem(rf, user, przycisk):
    request = rf.post("/", {przycisk: "1"})
    request.user = user
    request.session = {}
    request._messages = FallbackStorage(request)
    return request


@pytest.mark.django_db
@pytest.mark.parametrize("przycisk", PRZYCISKI_PBN)
def test_zapisz_i_wyslij_do_pbn_bez_grupy_nic_nie_wysyla(rf, przycisk):
    rekord = baker.make(Wydawnictwo_Ciagle)
    modeladmin = admin.site._registry[Wydawnictwo_Ciagle]
    request = _request_z_przyciskiem(
        rf, _staff_z_prawami_modelu(Wydawnictwo_Ciagle), przycisk
    )

    with (
        patch("bpp.admin.helpers.pbn_api.gui.sprobuj_wyslac_do_pbn_gui") as wysylka,
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprobuj_utworzyc_zlecenie_eksportu_do_PBN_gui"
        ) as kolejka,
    ):
        res = modeladmin.response_post_save_change(request, rekord)

    assert res.status_code == 302
    wysylka.assert_not_called()
    kolejka.assert_not_called()
    assert any("nie wysłano do PBN" in str(m) for m in request._messages)


@pytest.mark.django_db
@pytest.mark.parametrize("przycisk", PRZYCISKI_PBN)
def test_zapisz_i_wyslij_do_pbn_z_grupa_wysyla(rf, przycisk):
    rekord = baker.make(Wydawnictwo_Ciagle)
    modeladmin = admin.site._registry[Wydawnictwo_Ciagle]
    user = _staff_z_prawami_modelu(Wydawnictwo_Ciagle)
    user.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    request = _request_z_przyciskiem(rf, user, przycisk)

    with (
        patch("bpp.admin.helpers.pbn_api.gui.sprobuj_wyslac_do_pbn_gui") as wysylka,
        patch(
            "bpp.admin.helpers.pbn_api.gui."
            "sprobuj_utworzyc_zlecenie_eksportu_do_PBN_gui"
        ) as kolejka,
    ):
        modeladmin.response_post_save_change(request, rekord)

    wywolana = wysylka if przycisk == "_continue_and_pbn" else kolejka
    wywolana.assert_called_once()


@pytest.mark.django_db
def test_przyciski_pbn_w_formularzu_tylko_dla_grupy(client):
    from django.urls import reverse

    from bpp.models import Uczelnia

    baker.make(Uczelnia, pbn_integracja=True, pbn_aktualizuj_na_biezaco=True)
    rekord = baker.make(Wydawnictwo_Ciagle)
    user = _staff_z_prawami_modelu(Wydawnictwo_Ciagle)
    client.force_login(user)
    url = reverse("admin:bpp_wydawnictwo_ciagle_change", args=(rekord.pk,))

    tresc = client.get(url).content.decode("utf-8")
    assert 'name="_save"' in tresc
    for przycisk in PRZYCISKI_PBN:
        assert f'name="{przycisk}"' not in tresc

    user.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    tresc = client.get(url).content.decode("utf-8")
    for przycisk in PRZYCISKI_PBN:
        assert f'name="{przycisk}"' in tresc


@pytest.mark.django_db
def test_kolejka_wyslij_ponownie_z_formularza_bez_uprawnien(rf, admin_user):
    """Przycisk „Wyślij ponownie do PBN” w formularzu wpisu kolejki
    (``_resend_to_pbn``) — ta sama bramka co akcja na liście."""
    wpis = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle),
        zamowil=admin_user,
        zakonczono_pomyslnie=False,
    )
    modeladmin = admin.site._registry[PBN_Export_Queue]
    request = _request_z_przyciskiem(
        rf, _staff_z_prawami_modelu(PBN_Export_Queue), "_resend_to_pbn"
    )

    with patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay") as zadanie:
        res = modeladmin.response_change(request, wpis)

    assert res.status_code == 302
    zadanie.assert_not_called()
    wpis.refresh_from_db()
    assert wpis.zakonczono_pomyslnie is False
    assert any("Niczego nie wysłano" in str(m) for m in request._messages)
