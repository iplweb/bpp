"""Tests for pbn_export_queue list and table views"""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Wydawnictwo_Ciagle
from fixtures.conftest_models import current_rok
from pbn_export_queue.models import PBN_Export_Queue, RodzajBledu
from pbn_export_queue.views import PBNExportQueuePermissionMixin

User = get_user_model()


# ============================================================================
# PERMISSION MIXIN TESTS
# ============================================================================


@pytest.mark.django_db
class TestPBNExportQueuePermissionMixin:
    """Tests for PBNExportQueuePermissionMixin"""

    def test_test_func_returns_true_for_superuser(self):
        """Test that superuser passes permission test"""
        superuser = baker.make(User, is_superuser=True, is_staff=True)
        request = RequestFactory().get("/")
        request.user = superuser

        mixin = PBNExportQueuePermissionMixin()
        mixin.request = request

        assert mixin.test_func() is True

    def test_test_func_returns_false_for_staff_bez_grupy(self):
        """Samo ``is_staff`` (bez grupy „wprowadzanie danych”) nie wystarcza."""
        staff_user = baker.make(User, is_staff=True)
        request = RequestFactory().get("/")
        request.user = staff_user

        mixin = PBNExportQueuePermissionMixin()
        mixin.request = request

        assert mixin.test_func() is False

    def test_test_func_returns_true_for_gr_wprowadzanie_danych_group(self):
        """Test that user in GR_WPROWADZANIE_DANYCH group passes"""
        group, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
        user = baker.make(User)
        user.groups.add(group)

        request = RequestFactory().get("/")
        request.user = user

        mixin = PBNExportQueuePermissionMixin()
        mixin.request = request

        assert mixin.test_func() is True

    def test_test_func_returns_false_for_normal_user(self):
        """Test that normal user fails permission test"""
        user = baker.make(User)
        request = RequestFactory().get("/")
        request.user = user

        mixin = PBNExportQueuePermissionMixin()
        mixin.request = request

        assert mixin.test_func() is False


# ============================================================================
# LIST VIEW TESTS
# ============================================================================


@pytest.mark.django_db
def test_pbnexportqueuelistview_requires_login(client):
    """Test that unauthenticated users are redirected"""
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url)

    assert response.status_code == 302
    assert "/login/" in response.url


@pytest.mark.django_db
def test_pbnexportqueuelistview_requires_permission(client):
    """Test that users without permission get 403"""
    user = baker.make(User)
    client.force_login(user)

    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url)

    assert response.status_code == 403


@pytest.mark.django_db
def test_pbnexportqueuelistview_accessible_to_staff(client, admin_user):
    """Test that staff users can access the list view"""
    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url)

    assert response.status_code == 200


@pytest.mark.django_db
def test_pbnexportqueuelistview_filter_by_success_true(
    client, admin_user, wydawnictwo_ciagle
):
    """Test filtering by zakonczono_pomyslnie=true"""
    queue_item = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_ciagle,
        zamowil=admin_user,
        zakonczono_pomyslnie=True,
    )
    baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle),
        zamowil=admin_user,
        zakonczono_pomyslnie=False,
    )

    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url + "?zakonczono_pomyslnie=true")

    assert response.status_code == 200
    assert queue_item in response.context["export_queue_items"]


@pytest.mark.django_db
def test_pbnexportqueuelistview_filter_by_success_false(
    client, admin_user, wydawnictwo_ciagle
):
    """Test filtering by zakonczono_pomyslnie=false"""
    queue_item = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_ciagle,
        zamowil=admin_user,
        zakonczono_pomyslnie=False,
    )
    baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle),
        zamowil=admin_user,
        zakonczono_pomyslnie=True,
    )

    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url + "?zakonczono_pomyslnie=false")

    assert response.status_code == 200
    assert queue_item in response.context["export_queue_items"]


@pytest.mark.django_db
def test_pbnexportqueuelistview_filter_by_success_none(
    client, admin_user, wydawnictwo_ciagle
):
    """Test filtering by zakonczono_pomyslnie=none"""
    queue_item = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_ciagle,
        zamowil=admin_user,
        zakonczono_pomyslnie=None,
    )
    baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle),
        zamowil=admin_user,
        zakonczono_pomyslnie=True,
    )

    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url + "?zakonczono_pomyslnie=none")

    assert response.status_code == 200
    assert queue_item in response.context["export_queue_items"]


@pytest.mark.django_db
def test_pbnexportqueuelistview_search_by_komunikat(
    client, admin_user, wydawnictwo_ciagle
):
    """Test searching by komunikat"""
    queue_item = baker.make(
        PBN_Export_Queue,
        zamowil=admin_user,
        rekord_do_wysylki=wydawnictwo_ciagle,
        komunikat="Test search query",
    )

    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url + "?q=Test")

    assert response.status_code == 200
    assert queue_item in response.context["export_queue_items"]


@pytest.mark.django_db
@pytest.mark.serial
def test_pbnexportqueuelistview_sort_by_pk(client, admin_user, wydawnictwo_ciagle):
    """Test sorting by pk"""
    # Oba rekordy dostają `rok=current_rok()`, żeby przeszły domyślny filtr
    # widoku (`rok_od=2022`). Bez tego bare `baker.make(Wydawnictwo_Ciagle)`
    # losuje `rok` (nierzadko ujemny — model_bakery ignoruje MinValueValidator),
    # rekord wypadał z listy i asercja robiła IndexError (flake zależny od seedu).
    item_a = baker.make(
        PBN_Export_Queue, rekord_do_wysylki=wydawnictwo_ciagle, zamowil=admin_user
    )
    item_b = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle, rok=current_rok()),
        zamowil=admin_user,
    )
    own_pks = [item_a.pk, item_b.pk]

    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url + "?sort=pk")

    assert response.status_code == 200
    # Zawężamy do własnych wierszy — odporność na ewentualne dane z innych testów.
    items = [i.pk for i in response.context["export_queue_items"] if i.pk in own_pks]
    assert items == sorted(own_pks)


@pytest.mark.django_db
def test_pbnexportqueuelistview_sort_by_reverse_pk(
    client, admin_user, wydawnictwo_ciagle
):
    """Test sorting by reverse pk"""
    # Patrz komentarz w test_pbnexportqueuelistview_sort_by_pk — `rok=current_rok()`
    # gwarantuje, że oba rekordy przejdą domyślny filtr `rok_od=2022`.
    item_a = baker.make(
        PBN_Export_Queue, rekord_do_wysylki=wydawnictwo_ciagle, zamowil=admin_user
    )
    item_b = baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle, rok=current_rok()),
        zamowil=admin_user,
    )
    own_pks = [item_a.pk, item_b.pk]

    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url + "?sort=-pk")

    assert response.status_code == 200
    # Zawężamy do własnych wierszy — odporność na ewentualne dane z innych testów.
    items = [i.pk for i in response.context["export_queue_items"] if i.pk in own_pks]
    assert items == sorted(own_pks, reverse=True)


@pytest.mark.django_db
def test_pbnexportqueuelistview_invalid_sort_parameter_ignored(
    client, admin_user, wydawnictwo_ciagle
):
    """Test that invalid sort parameter is ignored"""
    baker.make(
        PBN_Export_Queue, rekord_do_wysylki=wydawnictwo_ciagle, zamowil=admin_user
    )

    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url + "?sort=invalid_sort")

    assert response.status_code == 200


@pytest.mark.django_db
@pytest.mark.serial
def test_pbnexportqueuelistview_context_has_counts(
    client, admin_user, wydawnictwo_ciagle
):
    """Test that context has count variables"""
    baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=wydawnictwo_ciagle,
        zamowil=admin_user,
        zakonczono_pomyslnie=True,
    )
    baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle),
        zamowil=admin_user,
        zakonczono_pomyslnie=False,
    )
    baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle),
        zamowil=admin_user,
        zakonczono_pomyslnie=None,
    )

    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url)

    assert response.status_code == 200
    assert response.context["total_count"] == 3
    assert response.context["success_count"] == 1
    assert response.context["error_count"] == 1
    assert response.context["pending_count"] == 1
    assert response.context["error_count"] == 1
    assert response.context["waiting_count"] == 0


@pytest.mark.django_db
def test_pbnexportqueuelistview_pomija_nieaktualne_bledy_techniczne(
    client, admin_user, wydawnictwo_ciagle
):
    """Licznik i filtr „TECH" nie pokazują błędu, którego rekord wysłano
    później pomyślnie."""
    teraz = timezone.now()
    wspolne = {"zamowil": admin_user, "rekord_do_wysylki": wydawnictwo_ciagle}
    baker.make(
        PBN_Export_Queue,
        zakonczono_pomyslnie=False,
        rodzaj_bledu=RodzajBledu.TECHNICZNY,
        wysylke_zakonczono=teraz - timedelta(days=30),
        **wspolne,
    )
    baker.make(
        PBN_Export_Queue,
        zakonczono_pomyslnie=True,
        wysylke_zakonczono=teraz,
        **wspolne,
    )
    aktualny = baker.make(
        PBN_Export_Queue,
        zamowil=admin_user,
        rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle),
        zakonczono_pomyslnie=False,
        rodzaj_bledu=RodzajBledu.TECHNICZNY,
        wysylke_zakonczono=teraz,
    )

    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url, {"rodzaj_bledu": "TECH", "rok_od": ""})

    assert response.status_code == 200
    assert response.context["error_techniczny_count"] == 1
    assert [w.pk for w in response.context["object_list"]] == [aktualny.pk]


@pytest.mark.django_db
def test_pbnexportqueuelistview_licznik_tech_liczy_rekordy(client, admin_user):
    """Licznik błędów technicznych liczy rekordy; lista nadal pokazuje wpisy."""
    rekord = baker.make(Wydawnictwo_Ciagle)
    teraz = timezone.now()
    for dni in (3, 2, 1):
        baker.make(
            PBN_Export_Queue,
            zamowil=admin_user,
            rekord_do_wysylki=rekord,
            zakonczono_pomyslnie=False,
            rodzaj_bledu=RodzajBledu.TECHNICZNY,
            wysylke_zakonczono=teraz - timedelta(days=dni),
        )

    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-list")
    response = client.get(url, {"rodzaj_bledu": "TECH", "rok_od": ""})

    assert response.status_code == 200
    assert response.context["error_techniczny_count"] == 1
    assert response.context["error_techniczny_wpisy_count"] == 3
    assert len(response.context["object_list"]) == 3
    assert 'rekordy: <span class="js-tech-rekordy">1</span>' in response.content.decode()


# ============================================================================
# TABLE VIEW TESTS
# ============================================================================


@pytest.mark.django_db
def test_pbnexportqueuetableview_requires_login(client):
    """Test that unauthenticated users are redirected"""
    url = reverse("pbn_export_queue:export-queue-table")
    response = client.get(url)

    assert response.status_code == 302


@pytest.mark.django_db
def test_pbnexportqueuetableview_requires_permission(client):
    """Test that users without permission get 403"""
    user = baker.make(User)
    client.force_login(user)

    url = reverse("pbn_export_queue:export-queue-table")
    response = client.get(url)

    assert response.status_code == 403


@pytest.mark.django_db
def test_pbnexportqueuetableview_accessible_to_staff(
    client, admin_user, wydawnictwo_ciagle
):
    """Test that staff users can access the table view"""
    baker.make(
        PBN_Export_Queue, rekord_do_wysylki=wydawnictwo_ciagle, zamowil=admin_user
    )

    client.force_login(admin_user)
    url = reverse("pbn_export_queue:export-queue-table")
    response = client.get(url)

    assert response.status_code == 200
