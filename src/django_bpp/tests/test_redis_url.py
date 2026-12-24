import importlib

import pytest

from django_bpp.redis_url import redis_url


def test_bez_hasla():
    assert redis_url("redis", 6379) == "redis://redis:6379"
    assert redis_url("redis", 6379, "") == "redis://redis:6379"


def test_z_haslem_kodowanym():
    haslo = "a@b/c:d" + "%e"
    assert redis_url("redis", 6379, haslo) == "redis://:a%40b%2Fc%3Ad%25e@redis:6379"


def test_haslo_odczytywane_przez_redis_py():
    from redis.connection import parse_url

    haslo = "a@b/c:d" + "%e"
    kwargs = parse_url(redis_url("redis", 6379, haslo) + "/3")
    assert kwargs["password"] == haslo
    assert kwargs["host"] == "redis"
    assert kwargs["db"] == 3


@pytest.fixture
def ustawienia_z_haslem(monkeypatch):
    import django_bpp.settings.base as base

    monkeypatch.setenv("DJANGO_BPP_REDIS_PASSWORD", "taj" + "ne1")
    monkeypatch.setenv("DJANGO_BPP_REDIS_HOST", "redis")
    monkeypatch.setenv("DJANGO_BPP_REDIS_PORT", "6379")
    yield importlib.reload(base)
    monkeypatch.undo()
    importlib.reload(base)


def test_haslo_trafia_do_wszystkich_polaczen(ustawienia_z_haslem):
    base = ustawienia_z_haslem
    haslo = "taj" + "ne1"
    assert base.CELERY_BROKER_URL.startswith(f"redis://:{haslo}@redis:6379/")
    assert base.CELERY_RESULT_BACKEND.startswith(f"redis://:{haslo}@redis:6379/")
    assert base.CHANNEL_LAYERS["default"]["CONFIG"]["hosts"] == [
        f"redis://:{haslo}@redis:6379"
    ]
    assert base.CACHEOPS_REDIS["password"] == haslo
    assert base.SESSION_REDIS_PASSWORD == haslo
