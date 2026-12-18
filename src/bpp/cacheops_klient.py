"""Klient Redisa dla cacheops tworzony od razu przy starcie procesu.

``cacheops.redis.redis_client`` to ``funcy.LazyObject``: prawdziwy
``redis.Redis`` powstaje dopiero przy pierwszym użyciu, a ``LazyObject`` nie ma
żadnej blokady. Gdy pierwsze żądania trafiają do świeżego workera naraz
(sync-kod biegnie tu w wątkach, m.in. ``sync_to_async(thread_sensitive=False)``),
każdy wątek tworzy własnego klienta i podmienia nim ``__dict__`` obiektu
współdzielonego (sprawdzone: 16 wątków naraz to 16 klientów). Tymczasowy
obiekt ``redis.Redis`` z ``_setup()`` jest sprzątany zaraz po podmianie, a
jego ``__del__`` → ``close()`` → ``connection_pool.disconnect()`` zamyka
wszystkie połączenia puli, także **w użyciu** — a ta pula, przez wspólny
``__dict__``, jest już pulą, z której korzystają inne wątki.

Tak wyglądał start bpp.umlub.pl 18.12.2026 o 01:15:54, po przerwie
serwisowej: sześć żądań w ciągu 0,4 s zakończyło się 500 z
``AttributeError: 'NoneType' object has no attribute 'readline'`` albo
``ValueError: I/O operation on closed file`` w ``on_connect_check_health``
(GlitchTip BPP-5G…BPP-5L). Redis działał już od 40 s. Dokładnego przeplotu
nie udało się odtworzyć lokalnie (okno jest wąskie), ale to jedyna droga w
kodzie, jaką znaleźliśmy, która zamyka cudze połączenie w trakcie handshake'u.

Utworzenie klienta w ``AppConfig.ready()``, jeszcze zanim worker obsłuży
pierwsze żądanie, zamyka to okno. Nie łączy się przy tym z Redisem (pula
otwiera połączenia dopiero przy pierwszej komendzie), więc start nie zależy
od tego, czy Redis już wstał.
"""

from funcy import LazyObject


def utworz_klienta_cacheops(klient=None):
    """Wymuś utworzenie leniwego klienta Redisa cacheops w bieżącym wątku.

    Bez argumentu bierze ``cacheops.redis.redis_client``. Klient już
    utworzony zostaje bez zmian.
    """
    if klient is None:
        from cacheops.redis import redis_client as klient

    if type(klient) is LazyObject:
        # Dowolny odczyt atrybutu woła ``LazyObject._setup()``; ``connection_pool``
        # nie wykonuje żadnej komendy, więc nie łączy się z serwerem.
        klient.connection_pool  # noqa: B018
    return klient
