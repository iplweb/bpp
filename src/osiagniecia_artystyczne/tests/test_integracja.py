"""FD 697: osiągnięcia artystyczne w menu, uprawnieniach grup i stronie głównej."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models.fields import OpcjaWyswietlaniaField
from bpp.system import groups
from django_bpp.menu import OSIAGNIECIA_ARTYSTYCZNE_URL, REDAKTOR_MENU
from osiagniecia_artystyczne.models import Osiagniecie_Artystyczne, Typ_Osiagniecia


def test_menu_redaktora():
    adresy = [u for _, u in REDAKTOR_MENU]
    assert OSIAGNIECIA_ARTYSTYCZNE_URL in adresy
    assert (
        reverse("admin:osiagniecia_artystyczne_osiagniecie_artystyczne_changelist")
        == OSIAGNIECIA_ARTYSTYCZNE_URL
    )


def test_grupa_wprowadzanie_danych_ma_uprawnienia():
    assert Osiagniecie_Artystyczne in groups[GR_WPROWADZANIE_DANYCH]
    assert Typ_Osiagniecia in groups[GR_WPROWADZANIE_DANYCH]


@pytest.mark.django_db
def test_przycisk_na_stronie_glownej(client, uczelnia):
    url = reverse("osiagniecia_artystyczne:zglos")
    assert url not in client.get("/").content.decode()

    uczelnia.pokazuj_formularz_zglaszania_osiagniec_artystycznych = (
        OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM
    )
    uczelnia.save()
    user = baker.make("bpp.BppUser")
    client.force_login(user)
    tresc = client.get("/").content.decode()
    assert url in tresc
    assert reverse("osiagniecia_artystyczne:moje") in tresc
