from django.utils.translation import gettext_lazy

from crossref_bpp.core import Komparator

#: Pola CrossRef, które ``Komparator`` uznaje za ignorowane, a importer
#: publikacji jednak odczytuje (FD#638).
UZYWANE_PRZEZ_IMPORTER = frozenset(
    {
        "created",  # → „Dostęp dnia” (płatny albo wolny, zależnie od licencji)
        "issued",  # → rok, gdy brak ``published``
        "published",  # → rok
        "published-online",  # → rok, gdy brak wcześniejszych dat
        "published-print",  # → rok, gdy brak wcześniejszych dat
        "relation",  # ``is-part-of`` → podpowiedź wydawnictwa nadrzędnego
        "subtitle",  # → dopisywany do tytułu
    }
)

#: Pola CrossRef pomijane celowo — techniczne metadane rejestru CrossRef albo
#: dane, których BPP nie przechowuje. Klucz → powód pokazywany redaktorowi.
POMINIETE_CELOWO = {
    "content-domain": gettext_lazy("ustawienia usługi Crossmark wydawcy"),
    "deposited": gettext_lazy("data ostatniej aktualizacji metadanych w CrossRef"),
    "indexed": gettext_lazy("data zaindeksowania rekordu przez CrossRef"),
    "is-referenced-by-count": gettext_lazy(
        "liczba cytowań wyłącznie wśród członków CrossRef — zmienna w czasie, "
        "to nie liczba cytowań z WoS/Scopus"
    ),
    "journal-issue": gettext_lazy(
        "daty wydania zeszytu; numer zeszytu jest brany z „issue”"
    ),
    "member": gettext_lazy("numer wydawcy jako członka CrossRef"),
    "prefix": gettext_lazy("prefiks DOI wydawcy"),
    "reference": gettext_lazy(
        "lista literatury cytowanej w pracy — BPP jej nie przechowuje"
    ),
    "reference-count": gettext_lazy("liczba pozycji literatury cytowanej w pracy"),
    "references-count": gettext_lazy("liczba pozycji literatury cytowanej w pracy"),
    "score": gettext_lazy("trafność wyniku wyszukiwania w API CrossRef"),
    "short-title": gettext_lazy("skrócony tytuł — BPP nie ma na niego pola"),
    "source": gettext_lazy("nazwa bazy, z której pochodzi rekord (zawsze „Crossref”)"),
}


def _pusta_kategoryzacja():
    return {
        "wyodrebnione": [],
        "pominiete": [],
        "ignorowane": [],
        "obce": [],
    }


def categorize_crossref_fields(raw_data: dict) -> dict:
    """Kategoryzuj klucze raw_data z CrossRef API na cztery grupy.

    Zwraca {"wyodrebnione": [...], "pominiete": [...], "ignorowane": [...],
    "obce": [...]}, gdzie listy są posortowane po kluczu.

    - wyodrebnione: (key, value) — pola, które BPP odczytuje,
    - pominiete: (key, value, powod) — pola pominięte celowo (metadane
      techniczne CrossRef, dane bez odpowiednika w BPP),
    - ignorowane: (key, value) — pola znane BPP, ale nieużywane i bez
      opisanego powodu (obecnie żadne),
    - obce: (key, value) — pola nierozpoznane przez BPP.
    """
    if not raw_data or not isinstance(raw_data, dict):
        return _pusta_kategoryzacja()

    znane = (
        set(Komparator.atrybuty.do_zmatchowania)
        | set(Komparator.atrybuty.do_skopiowania)
        | UZYWANE_PRZEZ_IMPORTER
    )
    ignorowane_set = set(Komparator.atrybuty.ignorowane)
    wszystkie = set(Komparator.atrybuty.wszystkie) | znane | set(POMINIETE_CELOWO)

    wynik = _pusta_kategoryzacja()

    for key in sorted(raw_data.keys()):
        value = raw_data[key]
        if key in znane:
            wynik["wyodrebnione"].append((key, value))
        elif key in POMINIETE_CELOWO:
            wynik["pominiete"].append((key, value, POMINIETE_CELOWO[key]))
        elif key in ignorowane_set:
            wynik["ignorowane"].append((key, value))
        elif key not in wszystkie:
            wynik["obce"].append((key, value))

    return wynik
