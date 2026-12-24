"""Usuwanie i edycja wpisów PBN w adminie (oświadczenia instytucji, przesłane
dane, niepożądane odpowiedzi PBN, niespójności importu) według uprawnień do
modelu — samo ``is_staff`` nie wystarcza."""

from unittest import mock

import pytest
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import BppUser, Wydawnictwo_Ciagle
from pbn_api.models import OswiadczenieInstytucji, PBNOdpowiedziNiepozadane, SentData
from pbn_import.models import ImportInconsistency

SKASUJ_Z_PBN = "pbn_api.models.OswiadczenieInstytucji.sprobuj_skasowac_z_pbn"


def _niepozadana_odpowiedz():
    # Jawny typ rekordu: losowy ContentType z bakera trafiał czasem w model
    # z kluczem złożonym i strona zmiany kończyła się błędem bazy.
    praca = baker.make(Wydawnictwo_Ciagle)
    return baker.make(
        PBNOdpowiedziNiepozadane,
        content_type=ContentType.objects.get_for_model(Wydawnictwo_Ciagle),
        object_id=praca.pk,
    )


def _redaktor(*codenames):
    from bpp.models import Uczelnia

    user = baker.make(BppUser, username="redaktor", is_staff=True)
    for uczelnia in Uczelnia.objects.all():
        user.zapisz_pbn_token(uczelnia, "tok" + "en-pbn")
    user.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    for codename in codenames:
        user.user_permissions.add(Permission.objects.get(codename=codename))
    return user


@pytest.fixture
def oswiadczenie(uczelnia):
    return baker.make(OswiadczenieInstytucji, uczelnia=uczelnia)


@pytest.fixture
def sent_data(uczelnia, wydawnictwo_ciagle):
    return baker.make(
        SentData,
        uczelnia=uczelnia,
        content_type=ContentType.objects.get_for_model(wydawnictwo_ciagle),
        object_id=wydawnictwo_ciagle.pk,
        data_sent={"tytul": "x"},
    )


@pytest.mark.django_db
def test_redaktor_bez_uprawnien_nie_usunie_oswiadczenia(client, oswiadczenie):
    client.force_login(_redaktor())
    url = reverse("admin:pbn_api_oswiadczenieinstytucji_delete", args=[oswiadczenie.pk])

    with mock.patch(SKASUJ_Z_PBN) as skasuj:
        res = client.post(url, {"post": "yes"})

    assert res.status_code == 403
    skasuj.assert_not_called()
    assert OswiadczenieInstytucji.objects.filter(pk=oswiadczenie.pk).exists()


@pytest.mark.django_db
def test_uprawniony_usunie_oswiadczenie(client, oswiadczenie):
    client.force_login(
        _redaktor("view_oswiadczenieinstytucji", "delete_oswiadczenieinstytucji")
    )
    url = reverse("admin:pbn_api_oswiadczenieinstytucji_delete", args=[oswiadczenie.pk])

    with mock.patch(SKASUJ_Z_PBN) as skasuj:
        res = client.post(url, {"post": "yes"})

    assert res.status_code == 302
    skasuj.assert_called_once()
    assert not OswiadczenieInstytucji.objects.filter(pk=oswiadczenie.pk).exists()


@pytest.mark.django_db
def test_redaktor_bez_uprawnien_nie_widzi_ani_nie_zmieni_sentdata(client, sent_data):
    client.force_login(_redaktor())

    assert client.get(reverse("admin:pbn_api_sentdata_changelist")).status_code == 403

    url = reverse("admin:pbn_api_sentdata_change", args=[sent_data.pk])
    assert client.post(url, {"data_sent": '{"tytul": "y"}'}).status_code == 403

    url = reverse("admin:pbn_api_sentdata_delete", args=[sent_data.pk])
    assert client.post(url, {"post": "yes"}).status_code == 403

    sent_data.refresh_from_db()
    assert sent_data.data_sent == {"tytul": "x"}


@pytest.mark.django_db
def test_uprawniony_usunie_sentdata(client, sent_data):
    client.force_login(_redaktor("view_sentdata", "delete_sentdata"))

    url = reverse("admin:pbn_api_sentdata_delete", args=[sent_data.pk])
    assert client.post(url, {"post": "yes"}).status_code == 302

    assert not SentData.objects.filter(pk=sent_data.pk).exists()


@pytest.mark.django_db
def test_redaktor_bez_uprawnien_nie_usunie_niepozadanej_odpowiedzi(client):
    wpis = _niepozadana_odpowiedz()
    client.force_login(_redaktor())

    url = reverse("admin:pbn_api_pbnodpowiedziniepozadane_delete", args=[wpis.pk])
    assert client.post(url, {"post": "yes"}).status_code == 403

    assert PBNOdpowiedziNiepozadane.objects.filter(pk=wpis.pk).exists()


@pytest.mark.django_db
def test_redaktor_bez_uprawnien_nie_usunie_niespojnosci_importu(client):
    wpis = baker.make(ImportInconsistency)
    client.force_login(_redaktor())

    url = reverse("admin:pbn_import_importinconsistency_delete", args=[wpis.pk])
    assert client.post(url, {"post": "yes"}).status_code == 403

    assert ImportInconsistency.objects.filter(pk=wpis.pk).exists()


@pytest.mark.django_db
def test_niepozadane_odpowiedzi_tylko_do_odczytu(admin_client):
    """Superużytkownik nadal przegląda dziennik, ale bez edycji."""
    wpis = _niepozadana_odpowiedz()

    url = reverse("admin:pbn_api_pbnodpowiedziniepozadane_change", args=[wpis.pk])
    res = admin_client.get(url)

    assert res.status_code == 200
    assert not res.context["has_change_permission"]
