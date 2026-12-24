"""Multi-hosted: kolejka eksportu PBN tylko dla uczelni, do których
użytkownik ma dostęp (``accessible_uczelnie``; puste = wszystkie).

Ścieżka kolejki nie leży pod ``/admin/``, więc ``SiteResolutionMiddleware``
jej nie chroni — redaktor uczelni X wchodzący na domenę uczelni Y nie może
oglądać ani ponawiać wpisów Y. Instalacji z jedną uczelnią to nie dotyczy.
"""

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import BppUser
from pbn_export_queue.models import PBN_Export_Queue, RodzajBledu


def _wpis(uczelnia, user):
    return baker.make(
        PBN_Export_Queue,
        rekord_do_wysylki=baker.make("bpp.Wydawnictwo_Ciagle", rok=2024),
        zamowil=user,
        uczelnia=uczelnia,
        zakonczono_pomyslnie=False,
        rodzaj_bledu=RodzajBledu.TECHNICZNY,
    )


def _redaktor(username, *uczelnie):
    user = BppUser.objects.create_user(username=username, is_staff=True)
    grupa, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    user.groups.add(grupa)
    user.accessible_uczelnie.add(*uczelnie)
    return user


@pytest.fixture
def klient(client, settings):
    settings.ALLOWED_HOSTS = ["*"]
    return client


@pytest.fixture
def wpisy(uczelnia1, uczelnia2, superuser_multisite):
    return {
        "u1": _wpis(uczelnia1, superuser_multisite),
        "u2": _wpis(uczelnia2, superuser_multisite),
    }


@pytest.mark.django_db
def test_lista_pusta_na_domenie_uczelni_bez_dostepu(klient, wpisy, uczelnia1, site2):
    klient.force_login(_redaktor("red_u1", uczelnia1))

    res = klient.get(
        reverse("pbn_export_queue:export-queue-list"), HTTP_HOST=site2.domain
    )

    assert res.status_code == 200
    assert list(res.context["export_queue_items"]) == []
    assert res.context["total_count"] == 0


@pytest.mark.django_db
def test_lista_na_domenie_wlasnej_uczelni(klient, wpisy, uczelnia1, site1):
    klient.force_login(_redaktor("red_u1", uczelnia1))

    res = klient.get(
        reverse("pbn_export_queue:export-queue-list"), HTTP_HOST=site1.domain
    )

    assert list(res.context["export_queue_items"]) == [wpisy["u1"]]


@pytest.mark.django_db
def test_szczegoly_i_liczniki_bez_dostepu(klient, wpisy, uczelnia1, site2):
    klient.force_login(_redaktor("red_u1", uczelnia1))

    url = reverse("pbn_export_queue:export-queue-detail", args=[wpisy["u2"].pk])
    assert klient.get(url, HTTP_HOST=site2.domain).status_code == 404

    dane = klient.get(
        reverse("pbn_export_queue:export-queue-counts"), HTTP_HOST=site2.domain
    ).json()
    assert dane["total_count"] == 0


@pytest.mark.django_db
def test_ponowna_wysylka_bez_dostepu(klient, wpisy, uczelnia1, site2, mocker):
    wysylka = mocker.patch.object(PBN_Export_Queue, "sprobuj_wyslac_do_pbn")
    klient.force_login(_redaktor("red_u1", uczelnia1))

    url = reverse("pbn_export_queue:export-queue-resend", args=[wpisy["u2"].pk])
    assert klient.post(url, HTTP_HOST=site2.domain).status_code == 404

    klient.post(
        reverse("pbn_export_queue:export-queue-resend-all-errors"),
        HTTP_HOST=site2.domain,
    )
    wysylka.assert_not_called()


@pytest.mark.django_db
def test_puste_accessible_uczelnie_bez_ograniczenia(klient, wpisy, site2):
    klient.force_login(_redaktor("red_wszystkie"))

    res = klient.get(
        reverse("pbn_export_queue:export-queue-list"), HTTP_HOST=site2.domain
    )

    assert list(res.context["export_queue_items"]) == [wpisy["u2"]]


@pytest.mark.django_db
def test_jedna_uczelnia_bez_zmian(client, uczelnia1, superuser_multisite):
    """Instalacja jednouczelniana: cała kolejka (także wpisy bez uczelni)
    jak dotąd."""
    wpis = _wpis(uczelnia1, superuser_multisite)
    legacy = _wpis(None, superuser_multisite)
    client.force_login(_redaktor("red_u1", uczelnia1))

    res = client.get(reverse("pbn_export_queue:export-queue-list"))

    assert set(res.context["export_queue_items"]) == {wpis, legacy}
