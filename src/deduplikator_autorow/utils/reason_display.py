"""Mapowanie powodów podobieństwa autorów na ikony Foundation i ton koloru.

Logika żyje w module Pythona zamiast w Django template-tag library, bo
auto-discovery template-tagów wykonuje się raz, przy starcie procesu —
świeżo dodany pakiet `templatetags/` nie zostaje zauważony bez restartu.
Zwykły moduł utils ładuje się przy każdym auto-reloadzie pliku.

Powody liczy skanowanie (zadanie Celery) i zapisuje je po polsku
w ``DuplicateCandidate.reasons``. Tłumaczymy je dopiero przy wyświetlaniu
(``przetlumacz_powod``): każdy wzorzec niżej odpowiada dokładnie jednemu
tekstowi z ``analysis.py`` / ``analysis_meta.py``, a zmienne części trafiają
do placeholderów. Tekst spoza listy zostaje bez zmian.
"""

import re

from django.utils.translation import gettext, gettext_noop

# (fragment, icon_class, tone)
# tone: match (zielony, mocna przesłanka), info (niebieski, neutralna),
#       weak (szary, słaba), warn (pomarańczowy, ostrożnie).
# Kolejność ma znaczenie — pierwszy pasujący wzorzec wygrywa, więc
# specyficzne frazy idą przed ogólnymi.
_PATTERNS: list[tuple[str, str, str]] = [
    # PBN przypisuje pracę duplikatu osobie głównego autora (FD#727)
    ("PBN potwierdza", "fi-check", "match"),
    # ORCID — najmocniejsze przesłanki tożsamości
    ("identyczny ORCID", "fi-key", "match"),
    ("różny ORCID", "fi-x-circle", "warn"),
    ("brak ORCID", "fi-key", "weak"),
    # Nazwiska
    ("identyczne nazwisko", "fi-checkbox", "match"),
    ("identyczne człony nazwiska", "fi-checkbox", "match"),
    ("podobne nazwisko", "fi-magnifying-glass", "info"),
    # Imiona
    ("zamianę imienia z nazwiskiem", "fi-loop", "warn"),
    ("wspólne imię", "fi-torsos-female-male", "match"),
    ("podobne imię", "fi-torso", "info"),
    ("pasujące inicjały", "fi-text-color", "info"),
    ("brak imion", "fi-prohibited", "weak"),
    # Tytuł naukowy
    ("identyczny tytuł naukowy", "fi-trophy", "match"),
    ("różny tytuł naukowy", "fi-trophy", "warn"),
    ("brak tytułu naukowego", "fi-trophy", "weak"),
    # Liczba publikacji
    ("mało publikacji", "fi-page", "info"),
    ("średnio publikacji", "fi-page-multiple", "info"),
    ("wiele publikacji", "fi-page-copy", "weak"),
    # Lata publikacji
    ("wspólne lata publikacji", "fi-calendar", "match"),
    ("bliskie lata publikacji", "fi-calendar", "info"),
    ("średnia odległość lat", "fi-calendar", "weak"),
    ("duża odległość lat", "fi-calendar", "warn"),
    # Fallbacki - szersze frazy
    ("ORCID", "fi-key", "info"),
    ("nazwisk", "fi-magnifying-glass", "info"),
    ("imię", "fi-torsos-female-male", "info"),
    ("imion", "fi-torsos-female-male", "info"),
    ("publikacj", "fi-page", "info"),
    ("lata", "fi-calendar", "info"),
    ("tytuł", "fi-trophy", "info"),
]


# Pełne teksty powodów; ``%(nazwa)s`` to zmienna część. Dłuższe warianty
# przed krótszymi o tym samym początku.
_WZORCE_POWODOW: list[str] = [
    gettext_noop(
        "RÓŻNA PŁEĆ: główny autor to %(plec_glowny)s (%(imiona_glowny)s), "
        "duplikat to %(plec_duplikat)s (%(imiona_duplikat)s) "
        "- NIE MOGĄ być tą samą osobą"
    ),
    gettext_noop(
        "duplikat ma więcej publikacji (%(duplikat)s) niż główny "
        "(%(glowny)s) - prawdopodobnie NIE jest duplikatem"
    ),
    gettext_noop("wiele publikacji (%(liczba)s) - mało prawdopodobny duplikat"),
    gettext_noop("średnio publikacji (%(liczba)s) - możliwy duplikat"),
    gettext_noop("mało publikacji (%(liczba)s) - prawdopodobny duplikat"),
    gettext_noop("brak tytułu naukowego - prawdopodobny duplikat"),
    gettext_noop("brak tytułu naukowego u kandydata - prawdopodobny duplikat"),
    gettext_noop("identyczny tytuł naukowy"),
    gettext_noop("różny tytuł naukowy - mniej prawdopodobny duplikat"),
    gettext_noop("różny tytuł naukowy"),
    gettext_noop("brak ORCID - prawdopodobny duplikat"),
    gettext_noop("brak ORCID u kandydata - prawdopodobny duplikat"),
    gettext_noop("identyczny ORCID - to ten sam autor"),
    gettext_noop("różny ORCID - to różni autorzy"),
    gettext_noop("identyczne nazwisko"),
    gettext_noop("podobne nazwisko (zawieranie)"),
    gettext_noop("podobne nazwisko"),
    gettext_noop("identyczne człony nazwiska złożonego (permutacja)"),
    gettext_noop("wspólny człon nazwiska złożonego (%(czlony)s)"),
    gettext_noop("nazwisko figuruje w poprzednich nazwiskach drugiego autora"),
    gettext_noop("wspólne poprzednie nazwisko (%(nazwiska)s)"),
    gettext_noop(
        "wykryto pełną zamianę imienia z nazwiskiem ('%(glowny)s' ↔ '%(duplikat)s')"
    ),
    gettext_noop("wykryto pełną zamianę imienia z nazwiskiem"),
    gettext_noop("wspólne imię (%(liczba)s)"),
    gettext_noop("podobne imię (%(liczba)s)"),
    gettext_noop("pasujące inicjały (%(liczba)s)"),
    gettext_noop("brak imion w duplikacie"),
    gettext_noop("brak imion u kandydata"),
    gettext_noop(
        "odrzucono: zupełnie różne imiona ('%(imiona_a)s' vs '%(imiona_b)s') "
        "— to różni autorzy"
    ),
    gettext_noop("wspólne lata publikacji: %(lata)s"),
    gettext_noop(
        "bliskie lata publikacji (różnica %(lat)s lat) - prawdopodobny duplikat"
    ),
    gettext_noop("bliskie lata publikacji (różnica %(lat)s)"),
    gettext_noop("średnia odległość lat publikacji (%(lat)s lat) - możliwy duplikat"),
    gettext_noop("średnia odległość lat publikacji (%(lat)s)"),
    gettext_noop(
        "duża odległość lat publikacji (%(lat)s lat) - mało prawdopodobny duplikat"
    ),
    gettext_noop("duża odległość lat publikacji (%(lat)s)"),
    gettext_noop(
        "PBN potwierdza: praca duplikatu przypisana w PBN do głównego autora "
        "(%(potwierdzone)s z %(wszystkich)s prac w PBN) - to ten sam autor"
    ),
]

# Wartości płci wstawiane do powodu „RÓŻNA PŁEĆ”.
_PLCIE = (gettext_noop("mężczyzna"), gettext_noop("kobieta"))

_PLACEHOLDER = re.compile(r"%\((\w+)\)s")


def _wzorzec_na_regex(msgid: str) -> re.Pattern:
    czesci = []
    poprzedni = 0
    for m in _PLACEHOLDER.finditer(msgid):
        czesci.append(re.escape(msgid[poprzedni : m.start()]))
        czesci.append(f"(?P<{m.group(1)}>.+?)")
        poprzedni = m.end()
    czesci.append(re.escape(msgid[poprzedni:]))
    return re.compile("".join(czesci))


_REGEXY_POWODOW = [(_wzorzec_na_regex(w), w) for w in _WZORCE_POWODOW]


def przetlumacz_powod(text: str) -> str:
    """Tłumaczy zapisany po polsku powód na bieżący język (przy wyświetlaniu)."""
    for regex, msgid in _REGEXY_POWODOW:
        m = regex.fullmatch(text)
        if m is None:
            continue
        tlumaczenie = gettext(msgid)
        if tlumaczenie == msgid:
            return text
        wartosci = {
            nazwa: gettext(wartosc) if wartosc in _PLCIE else wartosc
            for nazwa, wartosc in m.groupdict().items()
        }
        return tlumaczenie % wartosci
    return text


def enrich_reason(reason: str) -> dict:
    """Zwraca dict {text, icon, tone} dla pojedynczego powodu podobieństwa.

    Dla pustego/None reason zwraca neutralny chip z ikoną fi-info.
    """
    text = (reason or "").strip()
    if not text:
        return {"text": "", "icon": "fi-info", "tone": "info"}

    # Ikonę i ton dobieramy po polskim oryginale, wyświetlamy tłumaczenie.
    lowered = text.lower()
    wyswietlany = przetlumacz_powod(text)
    for needle, icon, tone in _PATTERNS:
        if needle.lower() in lowered:
            return {"text": wyswietlany, "icon": icon, "tone": tone}
    return {"text": wyswietlany, "icon": "fi-info", "tone": "info"}


def enrich_reasons(reasons) -> list[dict]:
    """Wzbogaca listę powodów. Akceptuje None, listę stringów lub iterowalne."""
    if not reasons:
        return []
    return [enrich_reason(r) for r in reasons]
