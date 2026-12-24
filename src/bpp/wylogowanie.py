"""Komunikat po wylogowaniu."""

from django.contrib import messages

KOMUNIKAT = "Prawidłowo wylogowano z systemu."


def komunikat_po_wylogowaniu(sender, request, user, **kwargs):
    """Handler ``user_logged_out``: potwierdź wylogowanie komunikatem.

    Jeden handler zamiast kodu w widokach, bo ``/logout/`` obsługują —
    zależnie od konfiguracji — trzy różne widoki (Django, OIDC, Microsoft),
    a do tego dochodzi ``admin:logout``.

    ``logout()`` woła też kod, w którym użytkownik o wylogowanie nie prosił
    (wygaśnięcie sesji w ``session_security``, powrót z „zaloguj jako”
    w ``loginas``) — stąd warunek na nazwę URL-a.

    Komunikat przeżywa skasowanie sesji i przejście przez serwer SSO, bo
    niesie go ciasteczko, zapisywane dopiero do odpowiedzi.
    """
    if request is None or user is None:
        return
    dopasowanie = getattr(request, "resolver_match", None)
    if dopasowanie is None or dopasowanie.url_name != "logout":
        return
    # fail_silently: auth_server nie ma MessageMiddleware.
    messages.success(request, KOMUNIKAT, fail_silently=True)
