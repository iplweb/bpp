"""``/health/`` odpowiada mimo blokady przerwy technicznej (django-countdown)."""

from datetime import timedelta

import pytest
from django.utils import timezone
from model_bakery import baker


@pytest.fixture(autouse=True)
def _dozwolone_hosty(settings):
    settings.ALLOWED_HOSTS = ["*"]


@pytest.fixture
def aktywna_blokada(site1):
    """Odliczanie minęło, przerwa trwa — blokada aktywna dla ``site1``."""
    return baker.make(
        "django_countdown.SiteCountdown",
        site=site1,
        countdown_time=timezone.now() - timedelta(minutes=5),
        maintenance_until=timezone.now() + timedelta(hours=1),
    )


@pytest.mark.django_db
def test_health_odpowiada_mimo_blokady(client, site1, uczelnia1, aktywna_blokada):
    res = client.get("/health/", HTTP_HOST=site1.domain)
    assert res.status_code != 503
    assert res.status_code == 200


@pytest.mark.django_db
def test_zwykla_strona_zablokowana(client, site1, uczelnia1, aktywna_blokada):
    res = client.get("/", HTTP_HOST=site1.domain)
    assert res.status_code == 503
