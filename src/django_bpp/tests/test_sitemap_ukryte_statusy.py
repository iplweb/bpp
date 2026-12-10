"""Mapa strony nie wymienia publikacji o statusach korekty ukrytych w podglądzie
— anonim dostaje na ich stronach 404, a mapa jest wspólna dla wszystkich
hostów (statusy ukryte w którejkolwiek uczelni)."""

import pytest
from model_bakery import baker

from bpp.models import (
    Patent,
    Status_Korekty,
    Ukryj_Status_Korekty,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
)
from django_bpp.sitemaps import (
    PatentSitemap,
    Wydawnictwo_CiagleSitemap,
    Wydawnictwo_ZwarteSitemap,
)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "klass,sitemap",
    [
        (Wydawnictwo_Ciagle, Wydawnictwo_CiagleSitemap),
        (Wydawnictwo_Zwarte, Wydawnictwo_ZwarteSitemap),
        (Patent, PatentSitemap),
    ],
)
@pytest.mark.parametrize("litera", ["", "m"])
def test_sitemapa_pomija_ukryte_statusy(uczelnia, klass, sitemap, litera):
    ukryty = baker.make(Status_Korekty, nazwa="ukryty-mapa")
    jawny = baker.make(Status_Korekty, nazwa="jawny-mapa")
    Ukryj_Status_Korekty.objects.create(
        uczelnia=uczelnia, status_korekty=ukryty, podglad=True
    )
    schowana = baker.make(
        klass, tytul_oryginalny="Mapa schowana", status_korekty=ukryty
    )
    widoczna = baker.make(klass, tytul_oryginalny="Mapa widoczna", status_korekty=jawny)

    items = sitemap(litera).items()

    assert widoczna in items
    assert schowana not in items
