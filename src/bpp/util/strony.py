"""Rozbijanie pola „strony” rekordu na pierwszą i ostatnią stronę.

Pole jest wpisywane ręcznie (albo przychodzi z importów) w wielu konwencjach:
półpauza zamiast dywizu, prefiksy ``s.``/``p.``/``pp.``, nawiasy, numer
artykułu zamiast stron (``e70158``, ``art. 16579 [1-5]``). Metadane cytowań
(Google Scholar ``citation_firstpage``/``citation_lastpage``, PRISM, JSON-LD)
i COinS potrzebują z tego dwóch czystych wartości.

Zasady:

- zakres stron → ``(pierwsza, ostatnia)``,
- pojedyncza strona albo numer artykułu → ``(numer, None)``; numer artykułu
  wygrywa z zakresem stron podanym obok (``e70158: 1-13`` → ``e70158``), bo
  tak cytuje się artykuły z numerem i tak dopasowuje je Google Scholar,
- wartość nie do rozszyfrowania → ``(None, None)``: lepiej nie podać stron,
  niż podać śmieci.
"""

import re

# Dywiz, dywiz niełamiący, figure dash, półpauza, pauza, pozioma kreska, minus.
_KRESKI = str.maketrans(dict.fromkeys("‐‑‒–—―−", "-"))

_STRONA = r"[A-Za-z]{0,2}\d+[A-Za-z]?"
_ZLOZONA = rf"{_STRONA}[.\-]{_STRONA}"

_ZAKRES = re.compile(rf"^({_STRONA})\s*-\s*({_STRONA})$")
# „160-1 - 160-15”: strona-podstrona; zakres musi mieć spacje wokół kreski.
_ZAKRES_ZLOZONY = re.compile(rf"^({_ZLOZONA})\s+-\s+({_ZLOZONA})$")
# „311.e1-311.e15”
_ZAKRES_Z_KROPKA = re.compile(rf"^(\d+\.{_STRONA})-(\d+\.{_STRONA})$")
# „181 195” — zakres, w którym zgubiła się kreska.
_ZAKRES_SPACJA = re.compile(r"^(\d+)\s+(\d+)$")
_POJEDYNCZA = re.compile(rf"^({_STRONA})$")

# Prefiks musi kończyć się kropką albo spacją, żeby nie zjeść „S” z „S59”.
_PREFIKS = re.compile(r"^(?:s|ss|p|pp|str)(?:\.\s*|\s+)", re.IGNORECASE)

_NUMER_ARTYKULU = re.compile(
    r"(?:\b(?:art|article|artykułu)\b\.?\s*:?\s*"
    r"(?:(?:id|nr|no|number)\b\.?\s*)*(?:art\b\.?\s*)?"
    r"|\bID\s+article\s+)"
    rf"({_STRONA})\b",
    re.IGNORECASE,
)
# „e70158: 1-13” — numer elektroniczny, po nim zakres stron w PDF-ie.
_E_NUMER = re.compile(r"^(e\d+)\s*[:,]", re.IGNORECASE)

_LICZBA_STRON = re.compile(r"^(\d+)\s*(?:s|ss|str|p|pp)?\.?$", re.IGNORECASE)


def _normalizuj(strony):
    s = str(strony).translate(_KRESKI)
    s = re.sub(r"-{2,}", "-", s)
    s = s.replace("[", "").replace("]", "")
    return " ".join(s.split()).rstrip(".").strip()


def rozbij_strony(strony):
    """Zwróć ``(pierwsza, ostatnia)`` z pola „strony”; patrz docstring modułu."""
    if not strony:
        return None, None

    s = _normalizuj(strony)
    if not s:
        return None, None

    numer = _NUMER_ARTYKULU.search(s) or _E_NUMER.match(s)
    if numer:
        return numer.group(1), None

    s = _PREFIKS.sub("", s)

    for wzorzec in (_ZAKRES, _ZAKRES_ZLOZONY, _ZAKRES_Z_KROPKA, _ZAKRES_SPACJA):
        zakres = wzorzec.match(s)
        if zakres:
            return zakres.group(1), zakres.group(2)

    pojedyncza = _POJEDYNCZA.match(s)
    if pojedyncza:
        return pojedyncza.group(1), None

    return None, None


def liczba_stron(strony):
    """Objętość książki z pola „strony” (``270``, ``270 s.``) albo ``None``."""
    if not strony:
        return None
    dopasowanie = _LICZBA_STRON.match(" ".join(str(strony).split()))
    if dopasowanie:
        return int(dopasowanie.group(1))
    return None
