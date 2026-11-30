from django.conf import settings

from django_bpp.version import VERSION


def sentry_client(request):
    """Konfiguracja zgłaszania błędów z przeglądarki do Sentry/GlitchTip.

    Zwraca dane tylko przy ustawionym ``SENTRY_CLIENT_DSN`` — celowo NIE
    sięga po ``SENTRY_DSN``, bo ta wartość trafia do HTML-a. Środowisko
    i wersja (release) są wspólne z backendem (:mod:`bpp.sentry_config`).
    NIE dołącza danych użytkownika.
    """
    dsn = getattr(settings, "SENTRY_CLIENT_DSN", "")
    if not dsn:
        return {}
    return {
        "SENTRY_CLIENT": {
            "dsn": dsn,
            "environment": getattr(settings, "SENTRY_ENVIRONMENT", "")
            or settings.ROLLBAR.get("environment", "development"),
            "release": VERSION,
            "hostname": getattr(settings, "DJANGO_BPP_HOSTNAME", "unknown"),
        }
    }
