"""Adres URL serwera Redisa, z opcjonalnym hasłem."""

from urllib.parse import quote


def redis_url(host, port, haslo=None):
    """Zwraca ``redis://[:haslo@]host:port`` (bez numeru bazy).

    Hasło jest kodowane do URL-a, więc może zawierać dowolne znaki
    (``@``, ``/``, ``:``…). Puste albo ``None`` oznacza brak uwierzytelniania.
    """
    autoryzacja = f":{quote(haslo, safe='')}@" if haslo else ""
    return f"redis://{autoryzacja}{host}:{port}"
