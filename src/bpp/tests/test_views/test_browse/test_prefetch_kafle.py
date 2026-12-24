"""Pobieranie stron kafli strony głównej z wyprzedzeniem (Speculation Rules)."""

import json
import re

import pytest
from django.urls import reverse

from bpp.speculation_rules import reguly as reguly_wspolne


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
    # Kafle obejmują wspólne reguły (``{% speculation_rules %}`` w bare.html,
    # przełącznik ``przyspieszaj_nawigacje``) — strona główna nie ma już
    # osobnego, bezwarunkowego bloku tylko dla kafli.
    assert json.loads(reguly[0]) == reguly_wspolne()

    # Kafle prowadzą pod /bpp/, a żaden nie jest na liście wykluczeń.
    kafle = re.findall(r'<a href="([^"]+)" class="browse-tile">', content)
    assert kafle == [
        "/bpp/autorzy/",
        reverse("bpp:browse_wydzialy") if wydzialy else "/bpp/jednostki/",
        "/bpp/zrodla/",
        reverse("bpp:browse_wydawcy"),
        reverse("bpp:browse_lata"),
    ]
