"""Kosz BPP → wycofanie (withdraw) itemu w DSpace, przywrócenie → reinstate.

Rozmowa z DSpace idzie wyłącznie przez atrapę ``RawDSpaceClient`` —
żadnego prawdziwego repozytorium.
"""

from unittest import mock

import pytest
from model_bakery import baker

UUID = "11111111-2222-3333-4444-555555555555"
API = "https://repo.x/server/api"


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


@pytest.fixture(autouse=True)
def bez_pbn():
    """Kosz kolejkuje też PBN — odcinamy wysyłkę (testy biegną eager)."""
    with mock.patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn"):
        yield


@pytest.fixture
def uczelnia(fernet_key):
    u = baker.make("bpp.Uczelnia", dspace_aktywny=True)
    u.dspace_api_endpoint = API
    u.dspace_api_username = "api@x"
    u.dspace_api_password = "haslo"
    u.save()
    return u


@pytest.fixture
def rekord():
    return baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="T", rok=2024)


@pytest.fixture
def wysylka(uczelnia, rekord):
    from dspace_api.models import SentToDSpace

    return SentToDSpace.objects.create(
        object=rekord,
        uczelnia=uczelnia,
        data_sent={},
        submitted_successfully=True,
        dspace_uuid=UUID,
    )


@pytest.fixture
def raw():
    with mock.patch("dspace_api.client.RawDSpaceClient") as RawCls:
        r = RawCls.return_value
        r.authenticate.return_value = True
        r.api_patch.return_value = mock.Mock(status_code=200, text="{}")
        yield r


def _patch_withdrawn(wartosc):
    return mock.call(f"{API}/core/items/{UUID}", "replace", "/withdrawn", wartosc)


@pytest.mark.django_db
def test_kosz_wycofuje_item_w_dspace(
    wysylka, rekord, raw, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        rekord.delete()
        # przed commitem nic nie poszło do DSpace
        raw.api_patch.assert_not_called()

    assert callbacks
    assert raw.api_patch.call_args_list == [_patch_withdrawn(True)]
    wysylka.refresh_from_db()
    assert wysylka.wycofany is True
    assert wysylka.wycofany_at is not None
    assert wysylka.blad_wycofania == ""


@pytest.mark.django_db
def test_przywrocenie_z_kosza_przywraca_item(
    wysylka, rekord, raw, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        rekord.delete()
    raw.api_patch.reset_mock()

    rekord.refresh_from_db()
    with django_capture_on_commit_callbacks(execute=True):
        rekord.restore()

    assert raw.api_patch.call_args_list == [_patch_withdrawn(False)]
    wysylka.refresh_from_db()
    assert wysylka.wycofany is False
    assert wysylka.wycofany_at is None


@pytest.mark.django_db
def test_rekord_bez_wysylki_nic_nie_robi(
    uczelnia, rekord, raw, django_capture_on_commit_callbacks
):
    from dspace_api.models import SentToDSpace

    # nieudana wysyłka — item w DSpace nie powstał (brak uuid)
    SentToDSpace.objects.create(
        object=rekord, uczelnia=uczelnia, data_sent={}, submitted_successfully=False
    )
    inny = baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="X", rok=2024)

    with django_capture_on_commit_callbacks(execute=True):
        rekord.delete()
        inny.delete()

    raw.api_patch.assert_not_called()


@pytest.mark.django_db
def test_odpowiednik_dspace_nie_jest_wycofywany(
    uczelnia, rekord, raw, django_capture_on_commit_callbacks
):
    from dspace_api.models import Odpowiednik_DSpace

    Odpowiednik_DSpace.objects.create(
        rekord=rekord, uczelnia=uczelnia, handle="11089/9", dspace_uuid=UUID
    )

    with django_capture_on_commit_callbacks(execute=True):
        rekord.delete()

    raw.api_patch.assert_not_called()


@pytest.mark.django_db
def test_nieaktywny_eksport_uczelni_nic_nie_robi(
    wysylka, uczelnia, rekord, raw, django_capture_on_commit_callbacks
):
    uczelnia.dspace_aktywny = False
    uczelnia.save()

    with django_capture_on_commit_callbacks(execute=True):
        rekord.delete()

    raw.api_patch.assert_not_called()


@pytest.mark.django_db
def test_blad_dspace_nie_blokuje_kosza_i_jest_zapisany(
    wysylka, rekord, raw, django_capture_on_commit_callbacks
):
    raw.api_patch.return_value = mock.Mock(status_code=500, text="awaria")

    with (
        mock.patch("dspace_api.tasks.capture_exception") as capture,
        django_capture_on_commit_callbacks(execute=True),
    ):
        rekord.delete()

    rekord.refresh_from_db()
    assert rekord.deleted_at is not None

    # pierwsza próba nieudana → zlecone ponowienie (bez raportu błędu)
    assert raw.api_patch.call_count == 1
    capture.assert_not_called()
    wysylka.refresh_from_db()
    assert wysylka.wycofany is False
    assert "500" in wysylka.blad_wycofania


@pytest.mark.django_db
def test_ostatnia_proba_raportuje_blad(wysylka, rekord, raw):
    from celery.exceptions import Retry

    from dspace_api.client import DSpaceApiError
    from dspace_api.tasks import synchronizuj_wycofanie_w_dspace as task

    raw.api_patch.return_value = mock.Mock(status_code=500, text="awaria")
    rekord.delete()

    with mock.patch("dspace_api.tasks.capture_exception") as capture:
        with pytest.raises(Retry):
            task.apply(args=[wysylka.pk], retries=task.max_retries - 1).get()
        capture.assert_not_called()

        with pytest.raises(DSpaceApiError):
            task.apply(args=[wysylka.pk], retries=task.max_retries).get()
        capture.assert_called_once()

    wysylka.refresh_from_db()
    assert "500" in wysylka.blad_wycofania


@pytest.mark.django_db
def test_brak_polaczenia_z_dspace_jest_zapisany(wysylka, rekord, raw):
    import requests

    from dspace_api.wycofanie import synchronizuj_wycofanie

    raw.api_patch.side_effect = requests.ConnectionError("brak sieci")
    # bez wykonania on_commit — task wołamy niżej ręcznie
    rekord.delete()

    with pytest.raises(requests.ConnectionError):
        synchronizuj_wycofanie(wysylka.pk)

    wysylka.refresh_from_db()
    assert wysylka.wycofany is False
    assert "brak sieci" in wysylka.blad_wycofania


@pytest.mark.django_db
def test_ponowna_wysylka_rekordu_w_koszu_nie_idzie(
    wysylka, rekord, raw, django_capture_on_commit_callbacks
):
    from dspace_api.eksport import eksportuj_rekord

    with django_capture_on_commit_callbacks(execute=True):
        rekord.delete()

    rekord.refresh_from_db()
    with mock.patch("dspace_api.eksport.uczelnie_rekordu") as uczelnie:
        uczelnie.return_value = {wysylka.uczelnia}
        with mock.patch("dspace_api.eksport.DSpaceClient") as ClientCls:
            wyniki = eksportuj_rekord(rekord)

    assert [w["status"] for w in wyniki] == ["pominieto"]
    assert "kosz" in wyniki[0]["powod"]
    ClientCls.assert_not_called()


@pytest.mark.django_db
def test_klient_patch_withdrawn_blad_dostepu(uczelnia, raw):
    from dspace_api.client import DSpaceBrakDostepu, DSpaceClient

    raw.api_patch.return_value = mock.Mock(status_code=403, text="Forbidden")
    with pytest.raises(DSpaceBrakDostepu):
        DSpaceClient(uczelnia).ustaw_wycofanie(UUID, True)


@pytest.mark.django_db
def test_admin_po_usunieciu_mowi_o_wycofaniu(
    wysylka, rekord, raw, superuser_client, django_capture_on_commit_callbacks
):
    from django.contrib.messages import get_messages
    from django.urls import reverse

    url = reverse("admin:bpp_wydawnictwo_ciagle_delete", args=[rekord.pk])
    with django_capture_on_commit_callbacks(execute=True):
        resp = superuser_client.post(url, {"post": "yes"})

    assert resp.status_code == 302
    komunikaty = [str(m) for m in get_messages(resp.wsgi_request)]
    assert any("wycofana z repozytorium DSpace" in k for k in komunikaty)
    assert raw.api_patch.call_args_list == [_patch_withdrawn(True)]
