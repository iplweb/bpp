"""Czy osoba z danych źródła to ten sam człowiek co autor w BPP.

Identyfikatory osób w danych źródeł bywają błędne: GROBID potrafi przypiąć
ORCID jednej osoby z PDF-a także następnej na liście, a wydawcy wysyłają do
CrossRef zamienione numery ORCID współautorów (BPP-3V). ORCID albo
identyfikator osoby w PBN, który wskazuje autora o zupełnie innym nazwisku
lub imieniu, nie może więc sam rozstrzygać o dopasowaniu.

Porównanie jest celowo łagodne — ma odsiać tylko wyraźnie różne osoby:

- nazwisko: wystarczy jeden wspólny człon (``Preizner-Rzucidło`` ↔
  ``Rzucidło``) albo zgodność z poprzednim nazwiskiem autora w BPP,
- imiona: wystarczy jedno wspólne imię (``Marcin Waldemar`` ↔ ``Waldemar``),
  a gdy któraś strona podaje inicjał — zgodność inicjału,
- brak nazwiska albo imion po którejś stronie = brak podstaw do sprzeciwu.
"""

from import_common.normalization import normalize_nazwisko_do_porownania


def _czlony(tekst):
    return normalize_nazwisko_do_porownania((tekst or "").replace(".", " ")).split()


def _nazwiska_autora(autor):
    nazwiska = [autor.nazwisko or ""]
    nazwiska += (getattr(autor, "poprzednie_nazwiska", "") or "").split(",")
    return {czlon for nazwisko in nazwiska for czlon in _czlony(nazwisko)}


def _imiona_zgodne(imiona_a, imiona_b) -> bool:
    if not imiona_a or not imiona_b:
        return True
    pelne_a = {i for i in imiona_a if len(i) > 1}
    pelne_b = {i for i in imiona_b if len(i) > 1}
    if pelne_a & pelne_b:
        return True
    # Inicjał po którejkolwiek stronie: porównujemy pierwsze litery.
    inicjaly_a = {i[0] for i in imiona_a if len(i) == 1}
    inicjaly_b = {i[0] for i in imiona_b if len(i) == 1}
    if inicjaly_a & {i[0] for i in imiona_b} or inicjaly_b & {i[0] for i in imiona_a}:
        return True
    return False


def zapisy_zgodne(family_a, given_a, family_b, given_b) -> bool:
    """``False`` tylko wtedy, gdy imię albo nazwisko wyraźnie się różni."""
    nazwisko_a, nazwisko_b = set(_czlony(family_a)), set(_czlony(family_b))
    if nazwisko_a and nazwisko_b and not nazwisko_a & nazwisko_b:
        return False
    return _imiona_zgodne(_czlony(given_a), _czlony(given_b))


def zgodna_z_autorem(family, given, autor) -> bool:
    """Jak :func:`zapisy_zgodne`, z uwzględnieniem poprzednich nazwisk
    autora w BPP."""
    if autor is None:
        return True
    nazwisko = set(_czlony(family))
    if nazwisko and not nazwisko & _nazwiska_autora(autor):
        return False
    return _imiona_zgodne(_czlony(given), _czlony(autor.imiona))


def opis_niezgodnosci(family, given, autor, identyfikator, skad="w danych źródła"):
    """Komunikat dla redaktora, gdy identyfikator wskazuje kogoś innego.

    ``skad`` mówi, skąd przyszedł identyfikator (np. „w danych z Crossrefu”)."""
    zapis = f"{family} {given}".strip()
    return (
        f"{identyfikator} {skad} stoi przy „{zapis}”, a w BPP ma go autor "
        f"{autor} — to najpewniej błąd w danych, z których importujesz. "
        "Wybierz właściwą osobę ręcznie."
    )
