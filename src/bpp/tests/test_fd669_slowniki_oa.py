"""FD 669: angielskie nazwy słowników Open Access i rodzajów jednostek."""

import pytest
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils import translation
from model_bakery import baker

from bpp.models import Licencja_OpenAccess, RodzajJednostki, Wersja_Tekstu_OpenAccess
from bpp.multiseek_registry.djangoql_export import _value_list_leaf
from bpp.multiseek_registry.fields import OpenaccessWersjaTekstuQueryObject
from multiseek.logic import EQUAL


@pytest.mark.django_db
def test_slownik_oa_nazwa_wg_jezyka():
    wersja = baker.make(
        Wersja_Tekstu_OpenAccess,
        nazwa="Wersja FD669",
        skrot="WFD669",
        nazwa_en="Version FD669",
    )
    with translation.override("en"):
        assert str(wersja) == "Version FD669"
        assert wersja.skrot_wyswietlany == "WFD669"
    with translation.override("pl"):
        assert str(wersja) == "Wersja FD669"


@pytest.mark.django_db
def test_rodzaj_jednostki_nazwa_wg_jezyka():
    rodzaj = baker.make(RodzajJednostki, nazwa="Klinika FD669", nazwa_en="Clinic")
    pusty = baker.make(RodzajJednostki, nazwa="Pracownia FD669")
    with translation.override("en"):
        assert str(rodzaj) == "Clinic"
        assert str(pusty) == "Pracownia FD669"
    with translation.override("pl"):
        assert str(rodzaj) == "Klinika FD669"


@pytest.mark.django_db
def test_strona_pracy_licencja_po_angielsku(client, wydawnictwo_ciagle):
    licencja = baker.make(
        Licencja_OpenAccess,
        nazwa="Licencja FD669",
        skrot="L-FD669",
        nazwa_en="Licence FD669",
    )
    wydawnictwo_ciagle.openaccess_licencja = licencja
    wydawnictwo_ciagle.save()
    ct = ContentType.objects.get_for_model(wydawnictwo_ciagle)
    url = reverse("bpp:browse_praca", args=(ct.pk, wydawnictwo_ciagle.pk))
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    tresc = client.get(url, follow=True).content.decode("utf-8")
    assert "Licence FD669" in tresc
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "pl"
    tresc = client.get(url, follow=True).content.decode("utf-8")
    assert "Licencja FD669" in tresc


@pytest.mark.django_db
def test_wyszukiwarka_przyjmuje_nazwe_angielska():
    """Lista wartości w wyszukiwarce jest w języku strony — formularz
    zbudowany po angielsku przysyła nazwę angielską."""
    wersja = baker.make(
        Wersja_Tekstu_OpenAccess,
        nazwa="Wersja FD669",
        skrot="WFD669",
        nazwa_en="Version FD669",
    )
    pole = OpenaccessWersjaTekstuQueryObject()
    assert pole.value_from_web("Version FD669") == wersja
    assert pole.value_from_web("Wersja FD669") == wersja
    with translation.override("en"):
        assert pole.value_to_web("Wersja FD669") == "Version FD669"
    # DjangoQL dostaje polską nazwę (tak jest w bazie).
    frag = _value_list_leaf(pole, "Version FD669", EQUAL)
    assert '"Wersja FD669"' in str(frag)
