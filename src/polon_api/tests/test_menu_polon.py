"""Kolumna „POL-on” w menu „integracje”: kolejność i grupy pozycji."""

import re

import pytest
from django.contrib.auth.models import Group
from model_bakery import baker

from bpp.models.profile import BppUser

# Kolumna POL-on to jedyna z nagłówkiem importów XLSX (widzi go każdy,
# kto widzi tę kolumnę).
ZNACZNIK = "(przestarzałe)</li>"


def _kolumna_polon(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.content.decode()
    start = html.rindex("<ul", 0, html.index(ZNACZNIK))
    kolumna = html[start : html.index("</ul>", start)]
    # Etykiety pozycji, nagłówki i separatory w kolejności z menu.
    elementy = []
    for li in re.findall(r"<li[^>]*>.*?</li>", kolumna, re.S):
        if "menu-separator" in li:
            elementy.append("---")
        else:
            tekst = re.sub(r"<[^>]+>", "", li).strip()
            elementy.append(tekst)
    return elementy


@pytest.mark.django_db
def test_menu_polon_kolejnosc_dla_superuzytkownika(admin_client, uczelnia):
    assert _kolumna_polon(admin_client) == [
        "POL-on",
        "połączenie i pobieranie danych",
        "import dyscyplin z POL-on",
        "import autorów",
        "import nieobecności",
        "---",
        "pobrane rekordy",
        "Import POL-on XLSX (przestarzałe)",
        "import dyscyplin z XLS",
        "import nieobecności z pliku XLS",
    ]


@pytest.mark.django_db
def test_menu_polon_tylko_xlsx_bez_separatora_i_naglowka(client, uczelnia):
    user = baker.make(BppUser)
    user.groups.add(Group.objects.get_or_create(name="wprowadzanie danych")[0])
    client.force_login(user)

    assert _kolumna_polon(client) == [
        "Import POL-on XLSX (przestarzałe)",
        "import dyscyplin z XLS",
        "import nieobecności z pliku XLS",
    ]
