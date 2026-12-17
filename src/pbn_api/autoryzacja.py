"""Wspólna ścieżka zapisu tokenu PBN użytkownika.

Używana przez callback ``/pbn_api/callback`` (``TokenLandingPage``) oraz
komendę ``pbn_ott_na_token``.
"""

import logging

import requests
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from pbn_client.conf import settings as pbn_defaults

from .client import OAuthMixin
from .exceptions import (
    AccessDeniedException,
    AuthenticationResponseError,
    HttpException,
)
from .signals import token_set_successfully

logger = logging.getLogger(__name__)


def zapisz_token(user, uczelnia, token):
    """Zapisuje token PBN użytkownika dla aplikacji PBN danej uczelni i (po
    commicie) uruchamia ponowną wysyłkę prac tej uczelni oczekujących na
    zalogowanie. Tokenów innych uczelni nie rusza."""
    user.zapisz_pbn_token(uczelnia, token)

    transaction.on_commit(
        lambda: token_set_successfully.send(sender=user, uczelnia=uczelnia)
    )
    from pbn_export_queue.tasks import kolejka_ponow_wysylke_prac_po_zalogowaniu

    transaction.on_commit(
        lambda user_pk=user.pk, uczelnia_pk=uczelnia.pk: (
            kolejka_ponow_wysylke_prac_po_zalogowaniu.delay(user_pk, uczelnia_pk)
        )
    )


def zapisz_token_z_ott(user, uczelnia, ott):
    """Wymienia jednorazowy ``ott`` na token PBN i zapisuje go użytkownikowi.

    Wyjątki ``AuthenticationConfigurationError`` /
    ``AuthenticationResponseError`` z klienta PBN są przepuszczane dalej.
    Zwraca token."""
    token = OAuthMixin.get_user_token(
        uczelnia.pbn_api_root,
        uczelnia.pbn_app_name,
        uczelnia.pbn_app_token,
        ott,
        timeout=getattr(
            settings,
            "PBN_CLIENT_HTTP_TIMEOUT",
            pbn_defaults.PBN_CLIENT_HTTP_TIMEOUT,
        ),
    )
    if not token:
        # PBN odpowiada JSON-em bez X-User-Token np. dla nieważnego ott.
        raise AuthenticationResponseError("Odpowiedź PBN nie zawiera tokenu.")
    zapisz_token(user, uczelnia, token)
    return token


def uczelnie_przyjmujace_token(uczelnie, token):
    """Lokalne uczelnie, których aplikacja PBN przyjmuje ``token``.

    Jedno zapytanie tylko-odczytowe na uczelnię (``sprawdz_token``) — tak
    rozstrzygamy, do której aplikacji należy stary, jeden-na-konto token
    (sprzed tokenów osobnych dla każdej uczelni), zamiast zgadywać."""
    from . import logowanie_lokalne as ll

    przyjmujace = []
    for uczelnia in uczelnie:
        try:
            ll.sprawdz_token(uczelnia, token)
        except (
            AccessDeniedException,
            HttpException,
            ImproperlyConfigured,
            requests.RequestException,
        ) as e:
            # Odrzucenie (403), brak konfiguracji albo błąd sieci — tej
            # uczelni nie przypisujemy. Bez treści wyjątku (może nieść token).
            logger.info(
                "Stary token PBN nie działa dla uczelni %s (%s).",
                uczelnia.skrot,
                type(e).__name__,
            )
            continue
        przyjmujace.append(uczelnia)
    return przyjmujace
