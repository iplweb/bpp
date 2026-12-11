import pytest
from model_bakery import baker

from bpp.models import Dyscyplina_Naukowa
from bpp.models.fields import OpcjaWyswietlaniaField
from osiagniecia_artystyczne.models import (
    Kraj,
    Osiagniecie_Artystyczne,
    Rodzaj_Osiagniecia,
    StatusOsiagniecia,
    Typ_Osiagniecia,
    Zasieg_Osiagniecia,
)


@pytest.fixture
def dyscyplina_filmowa(db):
    obj, _ = Dyscyplina_Naukowa.objects.get_or_create(
        kod="8.1", defaults={"nazwa": "sztuki filmowe i teatralne"}
    )
    return obj


@pytest.fixture
def rodzaj_filmowy(db):
    return Rodzaj_Osiagniecia.objects.get(kod="R01N1.1")


@pytest.fixture
def typ_filmowy(rodzaj_filmowy):
    return Typ_Osiagniecia.objects.get(kod="R01N1.1.1")


@pytest.fixture
def polska(db):
    return Kraj.objects.get(kod="PL")


@pytest.fixture
def zasieg_miedzynarodowy(db):
    return Zasieg_Osiagniecia.objects.get(kod="international")


@pytest.fixture
def uczelnia_ze_zglaszaniem(uczelnia):
    uczelnia.pokazuj_formularz_zglaszania_osiagniec_artystycznych = (
        OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM
    )
    uczelnia.save()
    return uczelnia


@pytest.fixture
def zrob_osiagniecie(dyscyplina_filmowa, rodzaj_filmowy, typ_filmowy):
    def _zrob(autor, **kw):
        kw.setdefault("tytul", "Film o Krakowie")
        kw.setdefault("rok_realizacji", 2025)
        kw.setdefault("status", StatusOsiagniecia.ZAAKCEPTOWANE)
        obj = Osiagniecie_Artystyczne.objects.create(
            dyscyplina=dyscyplina_filmowa,
            rodzaj=rodzaj_filmowy,
            typ=typ_filmowy,
            **kw,
        )
        obj.autorzy_set.create(autor=autor)
        return obj

    return _zrob


@pytest.fixture
def autor(db):
    return baker.make("bpp.Autor", nazwisko="Wajda", imiona="Anna")
