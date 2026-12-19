import threading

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


def test_klient_utworzony_wczesniej_nie_powstaje_ponownie_w_watkach():
    """Po ``utworz_klienta_cacheops`` równoległe pierwsze użycia nie tworzą
    kolejnych klientów (bez wcześniejszego utworzenia: zwykle kilka na 16)."""
    utworzone = []

    def init():
        klient = redis.Redis(host="127.0.0.1", port=1)
        utworzone.append(klient)
        return klient

    klient = utworz_klienta_cacheops(LazyObject(init))
    bariera = threading.Barrier(16)
    bledy = []

    def watek():
        bariera.wait(timeout=10)
        try:
            klient.connection_pool  # noqa: B018
        except AttributeError as e:  # objaw wyścigu w LazyObject
            bledy.append(e)

    watki = [threading.Thread(target=watek) for _ in range(16)]
    for w in watki:
        w.start()
    for w in watki:
        w.join(timeout=10)

    assert not any(w.is_alive() for w in watki)
    assert bledy == []
    assert len(utworzone) == 1


def test_cacheops_bez_degradacji_przy_braku_redisa():
    """Awaria Redisa ma być widoczna (500/503 i GlitchTip), a nie maskowana
    cichym czytaniem z bazy — na tym opiera się m.in. ``mcp_server.routing``."""
    assert not getattr(settings, "CACHEOPS_DEGRADE_ON_FAILURE", False)
