import pytest


@pytest.fixture(autouse=True)
def _repozytorium_pod_adresem_publicznym(monkeypatch):
    """Wyszukiwarka DSpace idzie przez ``bpp.util.bezpieczny_http``, który
    rozwiązuje nazwę repozytorium i wymaga adresu publicznego. Testy mockują
    HTTP, nie DNS — podstawiamy publiczny adres w wąskim seamie
    (``rozwiaz_ipv4``), nie w globalnym ``socket.getaddrinfo``."""
    monkeypatch.setattr(
        "bpp.util.bezpieczny_http.rozwiaz_ipv4",
        lambda hostname: ["93.184.216.34"],
    )
