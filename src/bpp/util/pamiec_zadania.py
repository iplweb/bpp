"""Pamięć na czas jednego żądania HTTP.

Dla danych, które jedna strona odczytuje wiele razy, a które nie zmieniają się
w trakcie żądania — np. ``Jednostka.__str__`` czyta flagę
``uczelnia.uzywaj_wydzialow`` dla KAŻDEJ wyświetlanej jednostki, co na
stronie głównej dawało siedem identycznych zapytań (po cacheops: siedem
podróży do Redisa, ~0,3 ms każda).

Pamięć żyje w ``ContextVar`` ustawianym przez ``PamiecZadaniaMiddleware``,
więc działa także tam, gdzie nie ma dostępu do ``request`` (metody modeli,
filtry szablonów). Poza żądaniem (zadania Celery, komendy, testy bez
klienta) ``zapamietaj`` po prostu liczy wartość od nowa — nic nie zostaje
zapamiętane na dłużej niż jedno żądanie, więc nie ma ryzyka nieaktualnych
danych między żądaniami.
"""

from contextvars import ContextVar

_pamiec: ContextVar[dict | None] = ContextVar("bpp_pamiec_zadania", default=None)


def zapamietaj(klucz, oblicz):
    """Wartość ``oblicz()`` zapamiętana pod ``klucz`` do końca żądania.

    ``klucz`` musi być hashowalny i jednoznaczny w obrębie całej aplikacji —
    zaczynaj go od nazwy tego, co liczysz, np. ``("uczelnia", pk)``.
    """
    pamiec = _pamiec.get()
    if pamiec is None:
        return oblicz()
    try:
        return pamiec[klucz]
    except KeyError:
        wartosc = pamiec[klucz] = oblicz()
        return wartosc


class PamiecZadaniaMiddleware:
    """Zakłada pustą pamięć na czas żądania i sprząta ją po odpowiedzi."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _pamiec.set({})
        try:
            return self.get_response(request)
        finally:
            _pamiec.reset(token)
