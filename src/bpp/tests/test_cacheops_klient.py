import redis
from django.conf import settings
from funcy import LazyObject

from bpp.cacheops_klient import utworz_klienta_cacheops


def test_klient_cacheops_utworzony_przy_starcie():
    """AppConfig.ready() tworzy klienta, zanim worker obsłuży pierwsze żądanie."""
    from cacheops.redis import redis_client

    assert type(redis_client) is not LazyObject
    assert isinstance(redis_client, redis.Redis)


def test_utworz_klienta_cacheops_nie_laczy_sie_z_redisem():
    utworzone = []

    def init():
        # Port, na którym nic nie słucha: każda próba połączenia by się wywróciła.
        klient = redis.Redis(host="127.0.0.1", port=1)
        utworzone.append(klient)
        return klient

    klient = LazyObject(init)
    wynik = utworz_klienta_cacheops(klient)

    assert len(utworzone) == 1
    assert type(wynik) is redis.Redis
    assert wynik.connection_pool._created_connections == 0


def test_utworz_klienta_cacheops_drugi_raz_bez_zmian():
    klient = utworz_klienta_cacheops(LazyObject(lambda: redis.Redis(port=1)))
    pula = klient.connection_pool

    assert utworz_klienta_cacheops(klient).connection_pool is pula


def test_cacheops_degraduje_przy_braku_redisa():
    assert settings.CACHEOPS_DEGRADE_ON_FAILURE is True
