"""
Stale i wzorce regex dla modeli abstrakcyjnych.
"""

import re

from django.core.validators import URLValidator

ILOSC_ZNAKOW_NA_ARKUSZ = 40000.0

IF_MAX_DIGITS = 6
IF_DECIMAL_PLACES = 3

BRAK_PAGINACJI = ("[b. pag.]", "[b.pag.]", "[b. pag]", "[b. bag.]")

url_validator = URLValidator()

strony_regex = re.compile(
    r"(?P<parametr>s{1,2}\.)\s*"
    r"(?P<poczatek>(\w*\d+|\w+|\d+))"
    r"((-)(?P<koniec>(\w*\d+|\w+|\d+))|)",
    flags=re.IGNORECASE,
)

# Całe pole to numer artykułu „e” + cyfry, np. „e01726178” (importer
# z Crossrefu wpisuje tak „article-number”). Bez tego wzorca
# alt_strony_regex wyciąga same cyfry i gubi literę (FD#742).
# Celowo wąsko: zakresy („e79-e82”, „S12-S19”) i zapisy typu „s12”, „p12”
# to strony i idą zwykłą ścieżką (recenzja FD#742).
# Bez \s* na brzegach: spacje i kropkę na końcu obcina wez_zakres_stron
# (str.strip), bo sąsiednie \s*\.?\s* dawało wzorzec o czasie
# wielomianowym na długich ciągach spacji (alert CodeQL).
numer_artykulu_regex = re.compile(r"(?P<poczatek>e\d+)", flags=re.IGNORECASE)

# Całe pole to zakres stron z literami, np. „e79-e82”, „S12-S19” — to strony
# (nie numer artykułu), ale alt_strony_regex zgubiłby litery i koniec.
strony_z_litera_regex = re.compile(
    r"(?P<poczatek>[a-z]{1,3}\d+)-(?P<koniec>[a-z]{1,3}\d+)", flags=re.IGNORECASE
)

alt_strony_regex = re.compile(
    r"(?P<poczatek>\d+)(-(?P<koniec>\d+)|)(\s*s.|)", flags=re.IGNORECASE
)

parsed_informacje_regex = re.compile(
    r"(\[online\])?\s*"
    r"(?P<rok>\d\d+)"
    r"(\s*(vol|t|r|bd)\.*\s*\[?(?P<tom>[A-Za-z]?\d+)\]?)?"
    # To poniżej to była kiedyś jedna długa linia
    r"(\s*(iss|nr|z|h|no)?\.*\s*(?P<numer>((\d+\w*([\/-]\d*\w*)?)\s*((e-)?(suppl|supl)?\.?(\s*\d+|\w+)?)|"
    r"((e-)?(suppl|supl)?\.?\s*\d+(\/\d+)?)|(\d+\w*([\/-]\d*\w*)?))|\[?(suppl|supl)\.\]?))?",
    flags=re.IGNORECASE,
)
