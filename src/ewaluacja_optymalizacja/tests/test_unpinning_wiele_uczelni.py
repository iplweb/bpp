"""Analiza odpinania na instalacji wielouczelnianej: kasuje i przelicza
metryki wyłącznie uczelni z żądania — metryki innej uczelni zostają."""

from decimal import Decimal
from unittest.mock import patch

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Dyscyplina_Naukowa
from ewaluacja_common.okres import KLUCZ_SESJI
from ewaluacja_metryki.models import MetrykaAutora

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _zezwol_na_hosty_testowe(settings):
    settings.ALLOWED_HOSTS = ["*"]


def _metryka(dyscyplina, okres, uczelnia):
    return baker.make(
        MetrykaAutora,
        autor=baker.make(Autor),
        dyscyplina_naukowa=dyscyplina,
        okres=okres,
        uczelnia=uczelnia,
        slot_maksymalny=Decimal("4.0"),
        slot_nazbierany=Decimal("4.0"),
        _fill_optional=False,
    )


def test_analyze_unpinning_nie_rusza_metryk_innej_uczelni(
    admin_client, site1, uczelnia1, uczelnia2, okres_2026
):
    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Wielouczelniana", kod="9.8")
    metryka_u1 = _metryka(dyscyplina, okres_2026, uczelnia1)
    metryka_u2 = _metryka(dyscyplina, okres_2026, uczelnia2)
    sesja = admin_client.session
    sesja[KLUCZ_SESJI] = okres_2026.pk
    sesja.save()

    with patch("celery.chain") as chain:
        res = admin_client.post(
            reverse("ewaluacja_optymalizacja:analyze-unpinning"),
            HTTP_HOST=site1.domain,
        )

    assert res.status_code == 302
    assert not MetrykaAutora.objects.filter(pk=metryka_u1.pk).exists()
    assert MetrykaAutora.objects.filter(pk=metryka_u2.pk).exists()

    # Przeliczenie metryk i analiza dotyczą tej samej uczelni z żądania.
    metryki_sig, unpinning_sig = chain.call_args.args
    assert metryki_sig.kwargs["uczelnia_id"] == uczelnia1.pk
    assert unpinning_sig.kwargs["uczelnia_id"] == uczelnia1.pk


def test_analyze_unpinning_tylko_post(admin_client, site1, uczelnia1, okres_2026):
    res = admin_client.get(
        reverse("ewaluacja_optymalizacja:analyze-unpinning"), HTTP_HOST=site1.domain
    )

    assert res.status_code == 405


def test_analyze_unpinning_wymaga_wprowadzania_danych(
    client, site1, uczelnia1, okres_2026
):
    from bpp.models import BppUser

    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Chroniona", kod="9.7")
    metryka = _metryka(dyscyplina, okres_2026, uczelnia1)
    client.force_login(baker.make(BppUser, is_staff=True))

    with patch("celery.chain"):
        res = client.post(
            reverse("ewaluacja_optymalizacja:analyze-unpinning"),
            HTTP_HOST=site1.domain,
        )

    assert res.status_code == 403
    assert MetrykaAutora.objects.filter(pk=metryka.pk).exists()
