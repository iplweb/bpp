"""Klient Redisa dla cacheops tworzony od razu przy starcie procesu.

``cacheops.redis.redis_client`` to ``funcy.LazyObject``: prawdziwy
``redis.Redis`` powstaje dopiero przy pierwszym użyciu, a ``LazyObject`` nie ma
żadnej blokady. Gdy pierwsze żądania trafiają do świeżego workera naraz
(sync-kod biegnie tu w wątkach, m.in. ``sync_to_async(thread_sensitive=False)``),
kilka wątków naraz woła ``_setup()`` i każdy tworzy własnego klienta (16
wątków naraz to zwykle kilka do 16 klientów). Wystarczy jeden zbędny:
``_setup()`` podmienia ``__dict__`` obiektu współdzielonego na ``__dict__``
nowego klienta, a tymczasowy obiekt ``redis.Redis`` ginie zaraz po powrocie z
``_setup()``. Jego ``__del__`` → ``close()`` → ``connection_pool.disconnect()``
zamyka wszystkie połączenia puli, także **w użyciu** — a przez wspólny
``__dict__`` to już pula, z której korzystają inne wątki. Wątek w trakcie
handshake'u dostaje wtedy zamknięty bufor parsera.

Tak wyglądał start bpp.umlub.pl 18.12.2026 o 01:15:54, po przerwie
serwisowej: sześć żądań w ciągu 0,4 s zakończyło się 500 z
``AttributeError: 'NoneType' object has no attribute 'readline'`` albo
``ValueError: I/O operation on closed file`` w ``on_connect_check_health``
(GlitchTip BPP-5G…BPP-5L). Redis działał już od 40 s. Oba wyjątki, z tymi
samymi ramkami, dają się odtworzyć lokalnie przy częstym przełączaniu wątków
(``sys.setswitchinterval(5e-5)``); z produkcji nie ma śladu wątków, więc to
bardzo prawdopodobna przyczyna, nie dowód.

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
