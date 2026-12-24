"""Wykrywanie zmian wprowadzonych w DSpace w polach, którymi zarządza BPP.

Przy aktualizacji istniejącego itemu BPP porównuje bieżące metadane itemu
w DSpace z tym, co samo wysłało ostatnim udanym eksportem
(``SentToDSpace.baza_porownania``). Pole zarządzane, w którym DSpace się
różni (inna wartość, język albo authority, dopisana lub usunięta wartość),
oznacza, że ktoś je zmienił w repozytorium — BPP nie nadpisuje go bez
potwierdzenia (konflikt).
"""

from dspace_api.pola import jak_zapisze_dspace


def pola_zarzadzane(mapowanie_pol, baza, dc):
    """Pola DSpace, którymi BPP zarządza przy tej aktualizacji: włączone
    w mapowaniu pól uczelni ORAZ wysłane przez BPP ostatnio (``baza``) albo
    wysyłane teraz (``dc``).

    Pole zmapowane, którego BPP dla tej pracy nigdy nie wysłało (np.
    ``dc.publisher`` artykułu — mapowany dla książek), nie jest zarządzane:
    wpisane w DSpace zostaje nietknięte."""
    wlaczone = {pole for pole in mapowanie_pol.values() if pole}
    return wlaczone & (set(baza or {}) | set(dc or {}))


def _pusty(x):
    return None if x in (None, "") else x


def _wartosc(wpis):
    """Wartość metadanej bez dodatków, które DSpace wprowadza sam
    (``place``, ``confidence``, kolejność kluczy, brak ``language`` zamiast
    ``None``, znaki sterujące zamienione na spacje — patrz
    :func:`dspace_api.pola.jak_zapisze_dspace`; dzięki temu rekordy wysłane,
    zanim BPP zaczęło tak czyścić wartości, nie dają fałszywych
    konfliktów)."""
    value = jak_zapisze_dspace(wpis.get("value"))
    if isinstance(value, str):
        value = value.strip()
    return {
        "value": value,
        "language": _pusty(wpis.get("language")),
        "authority": _pusty(wpis.get("authority")),
    }


def wartosci(metadane, pole):
    """Lista znormalizowanych wartości pola (w kolejności DSpace —
    ``place``)."""
    lista = list((metadane or {}).get(pole) or [])
    if all(isinstance(w, dict) and "place" in w for w in lista):
        lista.sort(key=lambda w: w["place"])
    return [_wartosc(w) for w in lista if isinstance(w, dict)]


def roznice(w_dspace, baza, dc, zarzadzane):
    """Pola zarządzane, w których DSpace różni się od tego, co BPP wysłało
    ostatnio: ``{pole: {"wyslane": […], "w_dspace": […], "do_wyslania": […]}}``.
    Pusty słownik — sprawa czysta, można wysyłać."""
    wynik = {}
    for pole in sorted(zarzadzane):
        obecne = wartosci(w_dspace, pole)
        wyslane = wartosci(baza, pole)
        if obecne != wyslane:
            wynik[pole] = {
                "wyslane": wyslane,
                "w_dspace": obecne,
                "do_wyslania": wartosci(dc, pole),
            }
    return wynik


def opis_konfliktu(pola):
    """Krótki komunikat do wyniku eksportu."""
    return (
        "w DSpace zmieniono pola, którymi zarządza BPP ("
        + ", ".join(sorted(pola))
        + "); nie wysłano, żeby nie nadpisać tych zmian. Przejrzyj różnice "
        "i potwierdź nadpisanie w panelu administracyjnym (Informacje "
        "o wysłaniu do DSpace)"
    )
