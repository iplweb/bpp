"""Połączenie bezpośrednie z serwerem repozytorium DSpace po adresie IP.

Gdy uczelnia ma wpisany ``Uczelnia.dspace_adres_ip``, każde żądanie HTTP do
hosta z ``dspace_api_endpoint`` łączy się z tym adresem IP zamiast z adresem
z DNS — przydatne, gdy nazwa repozytorium wskazuje na publiczny adres (NAT),
a sieć, w której stoi BPP, nie ma do niego drogi (brak hairpin NAT).

Na sesji ``requests`` montujemy adapter tylko dla prefiksu
``schemat://host[:port]/`` z adresu API. Adapter wysyła żądanie wewnątrz
:func:`bpp.util.przypinanie_dns.przypnij_host`, czyli podmienia wyłącznie
rozwiązanie nazwy przy nawiązywaniu połączenia. URL się nie zmienia, więc
nagłówek ``Host``, SNI i weryfikacja certyfikatu TLS idą po nazwie hosta,
a ciasteczka sesji DSpace (XSRF) zachowują domenę. Żądania do innych hostów
(także przekierowania) idą zwykłą drogą.
"""

from urllib.parse import urlparse

from requests.adapters import HTTPAdapter

from bpp.util.przypinanie_dns import przypnij_host

DOMYSLNE_PORTY = {"https": 443, "http": 80}


class AdapterPrzypietegoAdresu(HTTPAdapter):
    """Adapter ``requests`` łączący się z ``hostname`` pod adresem ``ip``."""

    def __init__(self, hostname, ip, **kwargs):
        self.hostname = hostname.lower().rstrip(".")
        self.ip = ip
        super().__init__(**kwargs)

    def send(self, request, **kwargs):
        host = (urlparse(request.url).hostname or "").rstrip(".")
        if host != self.hostname:
            return super().send(request, **kwargs)
        with przypnij_host(self.hostname, [self.ip]):
            return super().send(request, **kwargs)


def adres_ip_dspace(uczelnia) -> str:
    """Adres IP połączenia bezpośredniego uczelni albo pusty napis."""
    return str(getattr(uczelnia, "dspace_adres_ip", None) or "").strip()


def przypnij_adres(session, api_endpoint, ip):
    """Zamontuj na ``session`` adapter łączący host z ``api_endpoint``
    z adresem ``ip``. Pusty ``ip`` albo adres — sesja bez zmian. Zwraca
    ``session``."""
    if not ip or not api_endpoint:
        return session
    parsed = urlparse(api_endpoint.strip())
    hostname = parsed.hostname
    if not hostname or parsed.scheme not in DOMYSLNE_PORTY:
        return session
    adapter = AdapterPrzypietegoAdresu(hostname, ip)
    netloc = hostname if ":" not in hostname else f"[{hostname}]"
    port = parsed.port or DOMYSLNE_PORTY[parsed.scheme]
    prefiksy = [f"{parsed.scheme}://{netloc}:{port}/"]
    if port == DOMYSLNE_PORTY[parsed.scheme]:
        prefiksy.append(f"{parsed.scheme}://{netloc}/")
    for prefiks in prefiksy:
        session.mount(prefiks, adapter)
    return session


def przypnij_adres_uczelni(session, uczelnia):
    """:func:`przypnij_adres` z ustawień uczelni."""
    return przypnij_adres(
        session,
        getattr(uczelnia, "dspace_api_endpoint", "") or "",
        adres_ip_dspace(uczelnia),
    )
