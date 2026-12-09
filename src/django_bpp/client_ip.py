"""Ekstrakcja IP klienta zza reverse-proxy (nginx).

Podpinane przez ``AXES_CLIENT_IP_CALLABLE`` — axes woła ``get_client_ip(request)``
przy każdej próbie logowania, żeby wyznaczyć komponent ``ip_address`` lockoutu.
Tej samej funkcji używają limity (throttling API ``/api/v1/``, rejestracja
klientów OAuth, zgłoszenia publikacji, eksport autora).

Dlaczego własna funkcja zamiast django-ipware:

W deploymencie BPP (bpp-deploy) nginx jest BRZEGIEM (terminuje TLS, publikuje
80/443), a appserver/authserver nie są wystawione na hosta — cały ruch wchodzi
przez nginx, który ustawia::

    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;

``$proxy_add_x_forwarded_for`` = ``<XFF od klienta>, <remote_addr>``. nginx zawsze
DOKLEJA realny ``$remote_addr`` (faktyczny TCP-peer) na KOŃCU listy. Dlatego
prawdziwym IP klienta jest OSTATNI (najbardziej prawy) wpis — i tylko on, bo
wszystko po lewej przysłał (i mógł sfałszować) klient. Standardowy ipware domyślnie
ufa wpisowi NAJBARDZIEJ LEWEMU, więc bez dokładnej konfiguracji ufałby wartości
sterowanej przez atakującego. Czytanie prawego wpisu jest tu niefalsyfikowalne
i nie wymaga dodatkowej zależności.

Bez tego axes używa ``REMOTE_ADDR`` = IP nginxa → wszyscy klienci mają to samo IP
i komponent ``ip_address`` w ``AXES_LOCKOUT_PARAMETERS`` traci sens.

Liczbę zaufanych proxy (każde dokleja jeden wpis na końcu nagłówka) ustala
``BPP_TRUSTED_PROXY_COUNT`` (zmienna ``DJANGO_BPP_TRUSTED_PROXY_COUNT``,
domyślnie 1 — sam nginx z bpp-deploy). Przy N proxy IP klienta to N-ty wpis
od prawej (jak ``NUM_PROXIES`` w DRF). 0 = Django wystawione bezpośrednio,
nagłówek jest ignorowany i liczy się ``REMOTE_ADDR``. Za dużo (np. 2, gdy
przed BPP stoi tylko nginx) oddaje klucz w ręce klienta — dlatego domyślne 1.
"""

from django.conf import settings
from django.http import HttpRequest


def get_client_ip(request: HttpRequest) -> str | None:
    """Zwróć realne IP klienta: wpis X-Forwarded-For doklejony przez
    najdalsze zaufane proxy (domyślnie ostatni, od nginx z ``$remote_addr``),
    a w razie braku — ``REMOTE_ADDR``.
    """
    liczba_proxy = getattr(settings, "BPP_TRUSTED_PROXY_COUNT", 1)
    if liczba_proxy <= 0:
        return request.META.get("REMOTE_ADDR")
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    parts = [ip.strip() for ip in forwarded.split(",") if ip.strip()]
    if not parts:
        return request.META.get("REMOTE_ADDR")
    return parts[-min(liczba_proxy, len(parts))]
