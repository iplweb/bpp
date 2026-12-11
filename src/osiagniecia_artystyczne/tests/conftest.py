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
from osiagniecia_artystyczne.slowniki import (
    modele_biezace,
    wczytaj_kopie,
    zastosuj,
)


@pytest.fixture(autouse=True)
def slowniki_polon(request):
    """Słowniki wczytuje migracja 0002, ale testy transakcyjne (flush bazy)
    uruchomione wcześniej na tym samym workerze kasują te dane — wtedy
    wczytujemy kopię jeszcze raz."""
    if (
        request.node.get_closest_marker("django_db") is None
        and "db" not in request.fixturenames
    ):
        return
    request.getfixturevalue("_django_db_helper")
    if not Rodzaj_Osiagniecia.objects.exists():
        zastosuj(wczytaj_kopie(), modele_biezace())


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
