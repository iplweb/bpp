"""Przypinanie rozwiązywania nazw hostów do konkretnych adresów IP.

Owijamy ``socket.getaddrinfo`` (wołane przez urllib3 w ``create_connection``)
w wersję świadomą thread-local mapy host->[IP]. Nazwa hosta w URL pozostaje
nietknięta, więc SNI (``server_hostname``), walidacja certyfikatu TLS
względem nazwy hosta, nagłówek ``Host`` i ciasteczka są zachowane —
pinujemy tylko warstwę rozwiązywania nazw, nie sam URL.

Używane przez:

* importer publikacji (``importer_publikacji.providers.www.network``) —
  ochrona przed DNS rebindingiem: połączenie idzie na adres sprawdzony
  przy walidacji;
* klientów DSpace (``dspace_api.polaczenie``) — połączenie bezpośrednie
  z serwerem repozytorium po adresie IP wpisanym w ustawieniach uczelni.

Owijka instaluje się przy imporcie modułu (idempotentnie). Poza blokiem
:func:`przypnij_host` deleguje do systemowego resolvera bez zmian.
"""

import socket
import threading
from contextlib import contextmanager

#: Realny resolver, zachowany przed podmianą. Osobny seam (testy mogą udawać
#: rebinding, podmieniając to na resolver zwracający adres wewnętrzny).
_system_getaddrinfo = socket.getaddrinfo

#: Thread-local mapa host->[IP] aktywna tylko w obrębie ``przypnij_host``.
#: Dzięki thread-local pinowanie jednego wątku nie wpływa na równoległe
#: połączenia.
_pin = threading.local()

_UNSET = object()


def _pinning_getaddrinfo(host, *args, **kwargs):
    """Owijka ``socket.getaddrinfo``: dla hostów pinowanych w tym wątku zwraca
    rozwiązanie po przypiętym IP (numeryczne — bez sieciowego DNS);
    pozostałe delegują do realnego resolvera."""
    pinned = getattr(_pin, "hosts", None)
    if pinned and host in pinned:
        results = []
        for ip in pinned[host]:
            results.extend(_system_getaddrinfo(ip, *args, **kwargs))
        return results
    if getattr(_pin, "wylacznie", False):
        # Tryb wyłączny: w trakcie zapytania wolno rozwiązać tylko przypięte
        # nazwy. Inna nazwa oznacza, że biblioteka łączy się z innym hostem
        # niż sprawdzony — odmawiamy zamiast pytać systemowy DNS.
        raise socket.gaierror(socket.EAI_NONAME, f"Nazwa {host!r} nie jest przypięta")
    return _system_getaddrinfo(host, *args, **kwargs)


def _install_pinning_resolver():
    """Zainstaluj owijkę ``socket.getaddrinfo`` raz (idempotentnie)."""
    current = socket.getaddrinfo
    if getattr(current, "_bpp_ssrf_pin", False):
        return
    _pinning_getaddrinfo._bpp_ssrf_pin = True
    socket.getaddrinfo = _pinning_getaddrinfo


_install_pinning_resolver()


@contextmanager
def przypnij_host(hostname: str, ips: list[str], *, wylacznie: bool = False):
    """Na czas bloku pinuj rozwiązywanie ``hostname`` do ``ips`` (w tym wątku).
    Zagnieżdżenie i współbieżność są bezpieczne (thread-local + restore).

    ``wylacznie=True``: w bloku rozwiązanie każdej INNEJ nazwy kończy się
    ``socket.gaierror`` (fail-closed) — używa tego bezpieczny klient HTTP
    importera, żeby rozbieżność w parsowaniu adresu nie skończyła się
    połączeniem z niesprawdzonym hostem."""
    hosts = getattr(_pin, "hosts", None)
    if hosts is None:
        hosts = {}
        _pin.hosts = hosts
    prev = hosts.get(hostname, _UNSET)
    prev_wylacznie = getattr(_pin, "wylacznie", False)
    hosts[hostname] = ips
    if wylacznie:
        _pin.wylacznie = True
    try:
        yield
    finally:
        _pin.wylacznie = prev_wylacznie
        if prev is _UNSET:
            hosts.pop(hostname, None)
        else:
            hosts[hostname] = prev
