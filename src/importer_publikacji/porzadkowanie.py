"""Porządkowanie wyniku dostawcy, zanim importer go zapisze i dopasuje.

Dane pochodzą ze źródeł, którym nie ufamy: dowolna strona WWW, plik BibTeX,
rekord DSpace, a nawet API CrossRef czy PBN. Strona może podać tytuł jako
słownik, ISSN jako listę, wielomegabajtowy DOI, znak NUL albo 300 tysięcy
autorów. :func:`uporzadkuj_wynik` sprowadza ``FetchedPublication`` do tego,
co dalszy kod (zapis JSON w PostgreSQL, dopasowanie autorów, tworzenie
rekordu) przyjmie bez wyjątku:

* pola tekstowe są napisami bez znaków sterujących, przyciętymi do długości
  pól rekordu BPP; ISSN/ISBN/DOI/adres za długi na sensowną wartość jest
  odrzucany (przycięty byłby błędny), a nie przycinany;
* rok jest liczbą całkowitą z sensownego zakresu;
* autorzy i słowa kluczowe są listami w rozsądnej liczbie (za długie
  słowa kluczowe są pomijane) — praca z większą
  liczbą autorów niż :data:`MAX_AUTOROW` nie jest importowana
  (:class:`ZbytDuzoDanych` z komunikatem dla redaktora);
* ORCID autora ma postać ``0000-0000-0000-000X``, inaczej jest pusty;
* ``raw_data`` i ``extra`` nie zawierają znaku NUL (PostgreSQL ``jsonb`` go
  nie przyjmuje).

Funkcja zmienia obiekt w miejscu i jest idempotentna.
"""

import re

from django.utils.translation import gettext as _

#: Limit autorów jednej pracy. Prace z kolaboracji fizyki cząstek mają ich
#: kilka tysięcy; więcej to spreparowana strona, która zajęłaby workera
#: dopasowywaniem setek tysięcy osób.
MAX_AUTOROW = 5000
MAX_SLOW_KLUCZOWYCH = 200
#: Dłuższe „słowo kluczowe” to akapit tekstu, nie słowo — pomijamy je.
#: Krótsze zostają bez zmian: słownik języków słów (PBN) ma je za klucze,
#: a za długie na pole rekordu trafiają do adnotacji przy zapisie.
MAX_DLUGOSC_SLOWA_KLUCZOWEGO = 1000

#: Pola przycinane do podanej długości (zgodnej z polami rekordu BPP albo,
#: dla pól bez limitu w bazie, z rozsądną górną granicą).
PRZYCINANE = {
    "title": 2000,
    "abstract": 50_000,
    "source_title": 1000,
    "source_abbreviation": 256,
    "publisher": 256,
    "publication_type": 64,
    "language": 32,
    "volume": 50,
    "issue": 50,
    "pages": 250,
    "patent_number": 256,
    "patent_grant_number": 256,
    "filing_date": 64,
    "grant_date": 64,
    "patent_type": 256,
    "patent_holder": 1000,
    "jurisdiction": 256,
}

#: Pola, w których przycięta wartość byłaby błędna — za długie odrzucamy.
#: ISSN i ISBN najpierw próbujemy wyłuskać z dłuższego napisu
#: („1234-5678 (print), 2345-6789 (online)”).
ODRZUCANE_GDY_ZA_DLUGIE = {
    "doi": 300,
    "issn": 32,
    "e_issn": 32,
    "isbn": 64,
    "e_isbn": 64,
    "url": 1024,
    "license_url": 1024,
}

MAX_DLUGOSC_NAZWISKA = 255
MAX_DLUGOSC_PBN_UID = 32

ORCID_RE = re.compile(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]")
_ISSN_RE = re.compile(r"\d{4}-?\d{3}[\dXx]")
_ISBN_RE = re.compile(r"(?:97[89][- ]?)?\d{1,5}[- ]?\d{1,7}[- ]?\d{1,7}[- ]?[\dXx]")

#: Znaki sterujące poza tabulacją i końcem wiersza (oraz NUL).
_STERUJACE_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class ZbytDuzoDanych(Exception):
    """Wynik dostawcy przekracza limity importera; ``str(e)`` to komunikat
    dla redaktora."""


def oczysc_napis(wartosc) -> str | None:
    """Napis bez znaków sterujących albo ``None``, gdy ``wartosc`` nie jest
    napisem ani liczbą (słownik, lista, ``True``…)."""
    if isinstance(wartosc, bool):
        return None
    if isinstance(wartosc, int | float):
        wartosc = str(wartosc)
    if not isinstance(wartosc, str):
        return None
    return _STERUJACE_RE.sub("", wartosc)


def _bez_nul(dane, glebokosc=0):
    """Kopia struktury JSON bez znaku NUL w napisach i kluczach."""
    if glebokosc > 50:
        # Głębiej nie zejdzie żaden prawdziwy rekord; wczytaj_json i tak
        # odrzuca dokumenty głębsze niż limit rekurencji.
        return None
    if isinstance(dane, str):
        return dane.replace("\x00", "")
    if isinstance(dane, dict):
        return {
            (k.replace("\x00", "") if isinstance(k, str) else k): _bez_nul(
                v, glebokosc + 1
            )
            for k, v in dane.items()
        }
    if isinstance(dane, list | tuple):
        return [_bez_nul(v, glebokosc + 1) for v in dane]
    return dane


def _identyfikator(pole: str, wartosc: str, limit: int) -> str | None:
    wartosc = wartosc.strip()
    if len(wartosc) <= limit:
        return wartosc or None
    wzorzec = {"issn": _ISSN_RE, "e_issn": _ISSN_RE}.get(pole)
    if wzorzec is None and pole in ("isbn", "e_isbn"):
        wzorzec = _ISBN_RE
    if wzorzec is not None:
        dopasowanie = wzorzec.search(wartosc[:10_000])
        if dopasowanie and len(dopasowanie.group(0)) <= limit:
            return dopasowanie.group(0)
    return None


def _rok(wartosc) -> int | None:
    if isinstance(wartosc, bool):
        return None
    if isinstance(wartosc, str) and wartosc.strip().isdigit():
        wartosc = int(wartosc.strip())
    if isinstance(wartosc, int) and 1000 <= wartosc <= 2999:
        return wartosc
    return None


def oczysc_orcid(wartosc) -> str:
    """ORCID w postaci ``0000-0000-0000-000X`` albo pusty napis."""
    from import_common.normalization import normalize_orcid

    orcid = normalize_orcid(oczysc_napis(wartosc) or "") or ""
    return orcid if ORCID_RE.fullmatch(orcid) else ""


def _autor(dane) -> dict | None:
    if not isinstance(dane, dict):
        return None
    autor = _bez_nul(dane)
    for klucz in ("family", "given"):
        autor[klucz] = (oczysc_napis(autor.get(klucz)) or "")[:MAX_DLUGOSC_NAZWISKA]
    if "orcid" in autor:
        autor["orcid"] = oczysc_orcid(autor.get("orcid"))
    if "pbn_uid" in autor:
        autor["pbn_uid"] = (oczysc_napis(autor.get("pbn_uid")) or "").strip()[
            :MAX_DLUGOSC_PBN_UID
        ]
    if "pochodzenie" in autor and not isinstance(autor["pochodzenie"], dict):
        autor["pochodzenie"] = {}
    return autor


def uporzadkuj_wynik(result, sprawdz_limity=True):
    """Uporządkuj ``FetchedPublication`` w miejscu (patrz opis modułu).

    ``sprawdz_limity`` — przy ``True`` za dużo autorów kończy się
    :class:`ZbytDuzoDanych`; przy ``False`` lista jest przycinana (drugie
    przejście, po dołączeniu danych z innych źródeł)."""
    result.title = (oczysc_napis(result.title) or "")[: PRZYCINANE["title"]]
    for pole, limit in PRZYCINANE.items():
        if pole == "title" or not hasattr(result, pole):
            continue
        wartosc = oczysc_napis(getattr(result, pole))
        setattr(result, pole, wartosc[:limit] if wartosc is not None else None)
    for pole, limit in ODRZUCANE_GDY_ZA_DLUGIE.items():
        wartosc = oczysc_napis(getattr(result, pole))
        setattr(
            result,
            pole,
            _identyfikator(pole, wartosc, limit) if wartosc is not None else None,
        )
    result.year = _rok(result.year)

    autorzy = result.authors if isinstance(result.authors, list) else []
    if len(autorzy) > MAX_AUTOROW:
        if sprawdz_limity:
            raise ZbytDuzoDanych(
                _(
                    "Źródło podaje %(liczba)s autorów tej pracy — importer "
                    "przyjmuje najwyżej %(limit)s. Sprawdź, czy adres "
                    "wskazuje stronę jednej publikacji."
                )
                % {"liczba": len(autorzy), "limit": MAX_AUTOROW}
            )
        autorzy = autorzy[:MAX_AUTOROW]
    result.authors = [a for a in (_autor(a) for a in autorzy) if a is not None]

    slowa = result.keywords if isinstance(result.keywords, list) else []
    result.keywords = [
        s
        for s in (oczysc_napis(s) for s in slowa[: MAX_SLOW_KLUCZOWYCH * 2])
        if s and s.strip() and len(s) <= MAX_DLUGOSC_SLOWA_KLUCZOWEGO
    ][:MAX_SLOW_KLUCZOWYCH]

    result.raw_data = _bez_nul(result.raw_data)
    result.extra = _bez_nul(result.extra) if isinstance(result.extra, dict) else {}
    return result
