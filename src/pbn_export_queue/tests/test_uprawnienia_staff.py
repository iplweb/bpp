"""Operacje na kolejce eksportu PBN wymagają grupy „wprowadzanie danych”
(albo superużytkownika); samo ``is_staff`` z inną rolą nie wystarcza."""

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH, GR_ZGLOSZENIA_PUBLIKACJI
from bpp.models import BppUser
from pbn_export_queue.models import PBN_Export_Queue, RodzajBledu


def _uzytkownik(grupa):
    user = baker.make(BppUser, is_staff=True)
    user.groups.add(Group.objects.get_or_create(name=grupa)[0])
    return user


@pytest.fixture
def wpis(uczelnia):
    return baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=baker.make("bpp.Wydawnictwo_Ciagle", rok=2024),
        zamowil=baker.make(BppUser),
        uczelnia=uczelnia,
        zakonczono_pomyslnie=False,
        rodzaj_bledu=RodzajBledu.TECHNICZNY,
    )


@pytest.mark.django_db
def test_staff_innej_roli_nie_usunie_wpisu(client, wpis):
    client.force_login(_uzytkownik(GR_ZGLOSZENIA_PUBLIKACJI))

    client.post(reverse("pbn_export_queue:export-queue-delete", args=[wpis.pk]))

    assert PBN_Export_Queue.objects.filter(pk=wpis.pk).exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa", ["export-queue-try-send", "export-queue-resend", "export-queue-wake-up"]
)
def test_staff_innej_roli_nie_uruchomi_wysylki(client, wpis, mocker, nazwa):
    delay = mocker.patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay")
    wyslij = mocker.patch.object(PBN_Export_Queue, "sprobuj_wyslac_do_pbn")
    przygotuj = mocker.patch.object(PBN_Export_Queue, "prepare_for_resend")
    client.force_login(_uzytkownik(GR_ZGLOSZENIA_PUBLIKACJI))

    args = [] if nazwa == "export-queue-wake-up" else [wpis.pk]
    client.post(reverse(f"pbn_export_queue:{nazwa}", args=args))

    delay.assert_not_called()
    wyslij.assert_not_called()
    przygotuj.assert_not_called()


@pytest.mark.django_db
def test_wprowadzanie_danych_budzi_kolejke(client, wpis, mocker):
    delay = mocker.patch("pbn_export_queue.tasks.task_sprobuj_wyslac_do_pbn.delay")
    client.force_login(_uzytkownik(GR_WPROWADZANIE_DANYCH))

    client.post(reverse("pbn_export_queue:export-queue-wake-up"))

    delay.assert_called_once_with(wpis.pk)


@pytest.mark.django_db
def test_staff_innej_roli_nie_widzi_listy(client, wpis):
    client.force_login(_uzytkownik(GR_ZGLOSZENIA_PUBLIKACJI))

    res = client.get(reverse("pbn_export_queue:export-queue-list"))

    assert res.status_code == 403


@pytest.mark.django_db
def test_wprowadzanie_danych_usuwa_wpis(client, wpis):
    client.force_login(_uzytkownik(GR_WPROWADZANIE_DANYCH))

    client.post(reverse("pbn_export_queue:export-queue-delete", args=[wpis.pk]))

    assert not PBN_Export_Queue.objects.filter(pk=wpis.pk).exists()
