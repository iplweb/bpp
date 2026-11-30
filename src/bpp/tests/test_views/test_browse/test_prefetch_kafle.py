"""Pobieranie stron kafli strony głównej z wyprzedzeniem (Speculation Rules)."""

import json
import re

import pytest
from django.urls import reverse


@pytest.mark.django_db
@pytest.mark.parametrize("wydzialy", [False, True])
def test_prefetch_kafli_na_stronie_glownej(client, uczelnia, wydzialy):
    uczelnia.kafel_wydzialy_zamiast_jednostek = wydzialy
    uczelnia.save()

    content = client.get("/", follow=True).content.decode()

    reguly = re.findall(
        r'<script type="speculationrules">(.*?)</script>', content, re.DOTALL
    )
    assert len(reguly) == 1
    # Niepoprawny JSON przeglądarka pomija po cichu — musi się parsować.
    assert json.loads(reguly[0]) == {
        "prefetch": [
            {
                "where": {"selector_matches": "a.browse-tile"},
                "eagerness": "moderate",
            }
        ]
    }

    # Selektor z reguły obejmuje każdy kafel sekcji „Przeglądaj”.
    kafle = re.findall(r'<a href="([^"]+)" class="browse-tile">', content)
    assert kafle == [
        "/bpp/autorzy/",
        reverse("bpp:browse_wydzialy") if wydzialy else "/bpp/jednostki/",
        "/bpp/zrodla/",
        reverse("bpp:browse_wydawcy"),
        reverse("bpp:browse_lata"),
    ]
