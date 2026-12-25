"""Metadane stron publicznych dla wyszukiwarek: opis, adres kanoniczny,
Open Graph i JSON-LD (schema.org).

Widok buduje :class:`StronaSeo` i wkłada go do kontekstu pod kluczem ``seo``;
``bare.html`` wypisuje resztę. Strona bez ``seo`` dostaje ogólny opis
i żadnego adresu kanonicznego.

``StronaSeo`` zależy od hosta i języka żądania, więc nie wolno trzymać go
w cache'u współdzielonym między hostami (np. ``get_uczelnia_context_data``).

Do metadanych trafia wyłącznie to, co strona i tak pokazuje anonimowemu
czytelnikowi — bez danych ukrytych ustawieniami uczelni albo autora.
"""

import re
from dataclasses import dataclass, field

from django.utils.text import Truncator

from bpp.models import Uczelnia
from bpp.util.text import tekst_bez_html

#: Google pokazuje ok. 155-160 znaków opisu.
MAKS_DLUGOSC_OPISU = 160

#: Znaczniki rozdzielające tekst: „<p>a</p><p>b</p>” ma dać „a b”, nie „ab”.
#: Znaczniki w obrębie słowa („H<sub>2</sub>O”) spacji nie dostają.
_ZNACZNIK_BLOKOWY = re.compile(
    r"(?=</?(?:p|div|br|hr|li|ul|ol|dl|dt|dd|h[1-6]|table|tr|td|th|blockquote"
    r"|section|article)\b)",
    re.IGNORECASE,
)


def tekst_seo(wartosc, maks=None):
    """Czysty tekst w jednej linii: bez HTML-a, encji i zbędnych spacji."""
    html = _ZNACZNIK_BLOKOWY.sub(" ", str(wartosc or ""))
    tekst = " ".join(tekst_bez_html(html).split())
    return Truncator(tekst).chars(maks) if maks else tekst


def bez_pustych(slownik):
    """Słownik bez wartości pustych — schema.org nie chce ``""`` ani ``null``."""
    return {k: v for k, v in slownik.items() if v not in (None, "", [], {}, ())}


def adres_strony(request, sciezka):
    """Pełny adres ``sciezka`` na bieżącym hoście."""
    return request.build_absolute_uri(sciezka)


def id_uczelni(request):
    """Wspólny ``@id`` węzła uczelni — łączy ją między stronami serwisu."""
    return adres_strony(request, "/#uczelnia")


def odnosnik_uczelni(request, uczelnia):
    """Skrócony węzeł uczelni do ``affiliation``, ``parentOrganization`` itp.

    Pełny opis uczelni (logo, ROR) jest na stronie głównej pod tym samym
    ``@id``.
    """
    return {
        "@type": "CollegeOrUniversity",
        "@id": id_uczelni(request),
        "name": tekst_seo(uczelnia.nazwa_wyswietlana),
        "url": adres_strony(request, "/"),
    }


def okruszki_jsonld(request, okruszki):
    """``BreadcrumbList`` z par ``(nazwa, ścieżka)``, bez strony głównej.

    Stronę główną dodajemy tu pod skrótem uczelni — jak w widocznych
    okruszkach (``base.html``).
    """
    uczelnia = Uczelnia.objects.get_for_request(request)
    glowna = uczelnia.skrot if uczelnia is not None else "BPP"
    pozycje = [(glowna, "/"), *okruszki]
    return {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": numer,
                "name": tekst_seo(nazwa),
                "item": adres_strony(request, sciezka),
            }
            for numer, (nazwa, sciezka) in enumerate(pozycje, start=1)
        ],
    }


@dataclass
class StronaSeo:
    """Metadane jednej strony.

    ``sciezka`` to adres kanoniczny względem hosta (z ``reverse()``), bez
    parametrów, które nie zmieniają treści. ``okruszki`` to pary
    ``(nazwa, ścieżka)`` bez strony głównej, z bieżącą stroną na końcu.
    ``wezly`` to węzły schema.org bez ``@context``.
    """

    request: object
    tytul: str
    opis: str
    sciezka: str
    okruszki: list = field(default_factory=list)
    wezly: list = field(default_factory=list)
    typ_og: str = "website"
    obraz: str = ""

    def __post_init__(self):
        self.tytul = tekst_seo(self.tytul)
        self.opis = tekst_seo(self.opis, MAKS_DLUGOSC_OPISU)
        self.url = adres_strony(self.request, self.sciezka)
        if self.obraz:
            self.obraz = adres_strony(self.request, self.obraz)

    @property
    def jsonld(self):
        graf = list(self.wezly)
        if self.okruszki:
            graf.append(okruszki_jsonld(self.request, self.okruszki))
        if not graf:
            return None
        return {"@context": "https://schema.org", "@graph": graf}
