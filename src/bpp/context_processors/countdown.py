"""Odliczanie do zamknięcia serwisu — zapamiętane na czas żądania."""

from django_countdown.context_processors import (
    countdown_context as _countdown_context,
)


def countdown_context(request):
    """``django_countdown.context_processors.countdown_context`` liczony raz
    na żądanie.

    Procesory kontekstu biegną przy KAŻDYM renderze z ``RequestContext`` —
    także przy szablonach renderowanych wewnątrz strony (np. pasek cookielaw),
    więc odliczanie pobierane było z bazy dwa razy na stronę.
    """
    try:
        return request._bpp_countdown_context
    except AttributeError:
        wynik = request._bpp_countdown_context = _countdown_context(request)
        return wynik
