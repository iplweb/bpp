"""Wysyłka maili w imieniu konkretnej uczelni (FD#672).

W instalacji wielouczelnianej każda uczelnia może mieć własnego nadawcę
(``DEFAULT_FROM_EMAIL_<SKROT>``), własny adres dla maili do administratorów
(``SERVER_EMAIL_<SKROT>``) i własny serwer SMTP (``EMAIL_URL_<SKROT>``).
Gdy zmiennej z sufiksem nie ma, obowiązuje ustawienie ogólne
(``DEFAULT_FROM_EMAIL``, ``SERVER_EMAIL``, ``EMAIL_URL``).

Serwer i nadawca muszą do siebie pasować: np. konektor Microsoft 365
uczelni przyjmie tylko nadawcę z jej domeny, a relay Google Workspace
iplweb — tylko z domeny iplweb.pl. Dlatego ``EMAIL_URL_<SKROT>`` ustawia
się razem z ``DEFAULT_FROM_EMAIL_<SKROT>``.

Funkcje przyjmują ``uczelnia=None`` (brak kontekstu uczelni — zadanie
w tle, polecenie CLI) i wtedy używają ustawień ogólnych.
"""

from django.conf import settings
from django.core import mail
from templated_email import get_connection as templated_get_connection

from django_bpp.poczta_env import sufiks_dla_skrotu

# Klucze ``environ.Env.email_url_config`` → argumenty ``EmailBackend``
# z wartością, gdy klucza brak albo jest ``None``. Wartość jawna jest
# konieczna: ``smtp.EmailBackend`` dla ``None`` bierze ustawienie ogólne
# (``EMAIL_URL``), więc np. serwer uczelni bez logowania dostałby login
# i hasło serwera ogólnego oraz jego STARTTLS.
_ARGUMENTY_POLACZENIA = {
    "EMAIL_HOST": ("host", None),
    "EMAIL_PORT": ("port", None),
    "EMAIL_HOST_USER": ("username", ""),
    "EMAIL_HOST_PASSWORD": ("password", ""),
    "EMAIL_USE_TLS": ("use_tls", False),
    "EMAIL_USE_SSL": ("use_ssl", False),
}


def _ustawienia_uczelni(uczelnia):
    if uczelnia is None:
        return {}
    sufiks = sufiks_dla_skrotu(uczelnia.skrot)
    if sufiks is None:
        return {}
    return getattr(settings, "POCZTA_UCZELNI", {}).get(sufiks, {})


def nadawca(uczelnia):
    """Adres nadawcy maili do użytkowników (``DEFAULT_FROM_EMAIL[_<SKROT>]``)."""
    return _ustawienia_uczelni(uczelnia).get(
        "DEFAULT_FROM_EMAIL", settings.DEFAULT_FROM_EMAIL
    )


def nadawca_serwera(uczelnia):
    """Adres nadawcy maili do administratorów (``SERVER_EMAIL[_<SKROT>]``)."""
    return _ustawienia_uczelni(uczelnia).get("SERVER_EMAIL", settings.SERVER_EMAIL)


def polaczenie(uczelnia, fail_silently=False):
    """Połączenie z serwerem SMTP uczelni albo ``None`` (= połączenie
    domyślne z ``EMAIL_URL``).

    Klasa backendu zostaje ogólna (``EMAIL_BACKEND``; na produkcji kolejka
    Celery) — z ``EMAIL_URL_<SKROT>`` brane są tylko parametry serwera, które
    kolejka przekazuje dalej do backendu SMTP.
    """
    konfiguracja = _ustawienia_uczelni(uczelnia).get("EMAIL_CONFIG")
    if not konfiguracja:
        return None
    argumenty = {}
    for klucz, (argument, domyslna) in _ARGUMENTY_POLACZENIA.items():
        wartosc = konfiguracja.get(klucz)
        argumenty[argument] = domyslna if wartosc is None else wartosc
    # ``?timeout=…`` w adresie trafia do ``OPTIONS``.
    opcje = {k.lower(): v for k, v in konfiguracja.get("OPTIONS", {}).items()}
    timeout = opcje.get("timeout")
    if timeout is not None:
        argumenty["timeout"] = int(timeout)
    return mail.get_connection(fail_silently=fail_silently, **argumenty)


def wyslij_szablon(uczelnia, template_name, recipient_list, context, headers=None):
    """``send_templated_mail`` z nadawcą i serwerem uczelni."""
    return templated_get_connection().send(
        template_name,
        nadawca(uczelnia),
        recipient_list,
        context,
        headers=headers,
        connection=polaczenie(uczelnia),
    )


def _adresy(lista):
    # ``ADMINS`` w BPP to lista par (imię, adres) z ``getaddresses``;
    # Django 6 dopuszcza też same adresy.
    return [a if isinstance(a, str) else a[1] for a in lista]


def mail_admins_uczelni(uczelnia, subject, message, fail_silently=False):
    """``django.core.mail.mail_admins`` z nadawcą i serwerem uczelni."""
    if not settings.ADMINS:
        return
    wiadomosc = mail.EmailMultiAlternatives(
        f"{settings.EMAIL_SUBJECT_PREFIX}{subject}",
        message,
        nadawca_serwera(uczelnia),
        _adresy(settings.ADMINS),
        connection=polaczenie(uczelnia, fail_silently=fail_silently),
    )
    wiadomosc.send(fail_silently=fail_silently)
