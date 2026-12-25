"""Przypinanie i odpinanie dyscypliny ze strony szczegółów metryki."""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from bpp.models import Cache_Punktacja_Autora, Rekord
from ewaluacja_metryki.models import MetrykaAutora

pytestmark = pytest.mark.django_db


@pytest.fixture
def praca(zwarte_z_dyscyplinami, denorms):
    denorms.flush()
    return zwarte_z_dyscyplinami


def _url(nazwa, praca, autor_id, dyscyplina_id, object_id=None):
    return reverse(
        f"ewaluacja_metryki:{nazwa}",
        args=[
            ContentType.objects.get_for_model(praca).pk,
            object_id or praca.pk,
            autor_id,
            dyscyplina_id,
        ],
    )


def _punktowani(praca):
    rekord = Rekord.objects.get_for_model(praca)
    return set(
        Cache_Punktacja_Autora.objects.filter(rekord_id=rekord.pk).values_list(
            "autor_id", flat=True
        )
    )


@pytest.mark.parametrize(
    "nazwa,przed,po", [("przypnij", False, True), ("odepnij", True, False)]
)
def test_zmiana_przypiecia(admin_client, praca, nazwa, przed, po):
    wa, inny = praca.autorzy_set.order_by("kolejnosc", "pk")[:2]
    type(wa).objects.filter(pk=wa.pk).update(przypieta=przed)

    res = admin_client.post(_url(nazwa, praca, wa.autor_id, wa.dyscyplina_naukowa_id))

    assert res.status_code == 302
    wa.refresh_from_db()
    inny.refresh_from_db()
    assert wa.przypieta is po
    # Przypięcie drugiego autora zostaje bez zmian.
    assert inny.przypieta is True
    # Cache punktacji policzono z nową wartością przypięcia.
    assert (wa.autor_id in _punktowani(praca)) is po
    assert inny.autor_id in _punktowani(praca)


@pytest.mark.parametrize("nazwa", ["przypnij", "odepnij"])
def test_przekierowanie_bez_metryki_prowadzi_na_liste(admin_client, praca, nazwa):
    wa = praca.autorzy_set.first()
    MetrykaAutora.objects.all().delete()

    res = admin_client.post(_url(nazwa, praca, wa.autor_id, wa.dyscyplina_naukowa_id))

    assert res.url == reverse("ewaluacja_metryki:lista")


@pytest.mark.parametrize("nazwa", ["przypnij", "odepnij"])
def test_nieistniejaca_publikacja_daje_404(admin_client, praca, nazwa):
    wa = praca.autorzy_set.first()

    res = admin_client.post(
        _url(nazwa, praca, wa.autor_id, wa.dyscyplina_naukowa_id, object_id=2**30)
    )

    assert res.status_code == 404


@pytest.mark.parametrize("nazwa", ["przypnij", "odepnij"])
def test_autor_spoza_publikacji_daje_404(admin_client, praca, nazwa):
    wa = praca.autorzy_set.first()
    przed = list(praca.autorzy_set.order_by("pk").values_list("pk", "przypieta"))

    res = admin_client.post(_url(nazwa, praca, 2**30, wa.dyscyplina_naukowa_id))

    assert res.status_code == 404
    po = list(praca.autorzy_set.order_by("pk").values_list("pk", "przypieta"))
    assert po == przed
