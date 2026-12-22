"""Teksty pochodzące z MCL OPI / POL-on, zanim trafią na ekran albo do bazy.

Opis błędu z serwera logowania (``error_description``), treść odpowiedzi
w wyjątku HTTP czy nazwa instytucji to dane z zewnątrz: mogą być dowolnie
długie i zawierać znaki sterujące. Django escapuje je przy wyświetlaniu
(HTML nie przejdzie), ale długość i śmieci trzeba ograniczyć tutaj.
"""

import re

#: Domyślny limit długości komunikatu z POL-on pokazywanego użytkownikowi.
LIMIT_KOMUNIKATU = 300

_ZNAKI_STERUJACE = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e]")
_BIALE = re.compile(r"\s+")


def tekst_z_polon(wartosc, limit=LIMIT_KOMUNIKATU) -> str:
    """Jednoliniowy, przycięty tekst bez znaków sterujących.

    ``wartosc`` może być czymkolwiek (wyjątek, ``None``, napis); dłuższy od
    ``limit`` kończy się wielokropkiem."""
    if wartosc is None:
        return ""
    # Przycinamy wcześnie: nie przetwarzamy wyrażeniami regularnymi całego
    # (potencjalnie ogromnego) napisu.
    tekst = str(wartosc)[: limit * 4]
    tekst = _ZNAKI_STERUJACE.sub(" ", tekst)
    tekst = _BIALE.sub(" ", tekst).strip()
    if len(tekst) > limit:
        tekst = tekst[: limit - 1].rstrip() + "…"
    return tekst
