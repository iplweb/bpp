import pytest
from django.core.cache import cache
from djangoql.llm import describe_schema_for_llm

from ai_search import schema_export
from bpp.djangoql_schema import RekordLLMSchema
from bpp.views.zapytanie import MODELS


@pytest.fixture(autouse=True)
def _locmem_cache(settings):
    # W ustawieniach testowych domyślny backend cache to DummyCache (nic nie
    # przechowuje) — podmieniamy na LocMemCache, żeby móc zweryfikować
    # rzeczywiste ponowne użycie z cache. Ten sam wzorzec co w test_fx.py.
    caches = dict(settings.CACHES)
    caches["default"] = {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
    settings.CACHES = caches
    from django.core.cache import cache as cache_module

    cache_module.clear()
    yield cache_module
    cache_module.clear()


@pytest.fixture(autouse=True)
def _clear():
    cache.delete(schema_export.CACHE_KEY)
    yield


@pytest.mark.django_db
def test_schemat_pozwala_zaczac_od_prac_i_od_autorow():
    data = schema_export.schema_for_llm()
    assert "# DjangoQL schema" in data
    assert schema_export.START_DOWOLNY in data
    assert "\nbpp.rekord:\n" in data
    assert "\nbpp.autor:\n" in data


@pytest.mark.django_db
def test_opisy_obu_modeli_roznia_sie_tylko_poczatkiem():
    """Dzięki temu wystarcza jeden opis. Gdy ten test padnie, model przestał
    widzieć część pól dostępnych z autora."""

    def linie(model):
        opis = describe_schema_for_llm(RekordLLMSchema(model), format="compact")
        return sorted(w for w in opis.splitlines() if "start model:" not in w)

    assert linie(MODELS["rekord"]) == linie(MODELS["autor"])


@pytest.mark.django_db
def test_schema_does_not_leak_password_field():
    assert "password" not in schema_export.schema_for_llm().lower()


@pytest.mark.django_db
def test_cache_reused(mocker):
    budowanie = mocker.spy(schema_export, "_build")
    schema_export.schema_for_llm()
    schema_export.schema_for_llm()
    assert budowanie.call_count == 1
