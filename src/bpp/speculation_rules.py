"""Reguły Speculation Rules API (pobieranie stron z wyprzedzeniem).

Szablon ``bare.html`` wstawia blok ``<script type="speculationrules">``
(tag ``{% speculation_rules %}``), gdy uczelnia ma włączone
``przyspieszaj_nawigacje``. Przeglądarka (Chromium) pobiera wtedy stronę,
na której linku odwiedzający zatrzymał kursor (``eagerness: moderate`` —
ok. 200 ms najechania albo rozpoczęcie kliknięcia), więc po kliknięciu
ładuje się ona z pamięci przeglądarki.

ZAŁOŻENIA
=========

* Tylko ``prefetch`` (sam HTML), NIGDY ``prerender`` — prerender uruchamia
  JS strony w ukrytej karcie (wykresy, wyszukiwarka, dymki), a te nie są na
  to przygotowane.
* Lista dozwolona, nie zakazana: pobieramy tylko publiczne strony
  przeglądania pod ``/bpp/``. Moduły redagowania, raporty, ewaluacja,
  wyszukiwarka (multiseek) i pliki z ``/media/`` są poza nią.
* Z ``/bpp/`` wyłączamy wszystko, co pobiera pliki, generuje eksporty lub
  raporty, zmienia stan przez GET albo jest ciężkie po stronie serwera.
* Autor szablonu może wyłączyć pojedynczy link (albo cały
  fragment strony) klasą ``no-prefetch`` lub atrybutem ``data-no-prefetch``.

Żądania prefetch mają nagłówek ``Sec-Purpose: prefetch`` (starsze
przeglądarki: ``Purpose: prefetch``) — patrz :func:`czy_prefetch`.
"""

import json

#: Publiczna część BPP — tylko te adresy w ogóle bierzemy pod uwagę.
DOZWOLONE_SCIEZKI = ["/bpp/*"]

#: Ścieżki (wzorce URLPattern) wyłączone z pobierania z wyprzedzeniem.
WYKLUCZONE_SCIEZKI = [
    # Moduł redagowania, logowanie, wylogowanie, zmiana hasła. Leżą poza
    # ``/bpp/``, ale wymieniamy je jawnie — na wypadek poszerzenia listy
    # dozwolonej.
    "/admin/*",
    "/accounts/*",
    "/login/*",
    "/logout/*",
    "/password_*",
    "/multiseek/*",
    "/media/*",
    # Endpointy API (BibTeX ``?pobierz=1``, ``ustaw-*``, PBN).
    "/bpp/api/*",
    # Edytor zapytań i jego eksporty.
    "/bpp/zapytanie/*",
    # Profil zalogowanego użytkownika (edycja, podglądy).
    "/bpp/profil/*",
    # Konfigurator wyglądu (przymiarka motywu zapisuje stan w sesji).
    "/bpp/konfigurator-wygladu/*",
    "/bpp/motyw-*",
    # Eksport dorobku autora (BibTeX, RIS, XLSX) i jego pobieranie.
    "/bpp/autor/*/eksport*",
    "/bpp/eksport-autora/*",
    # Oryginał zdjęcia autora (plik).
    "/bpp/autor/*/zdjecie-oryginal/*",
    # Sieć powiązań autorów: ciężkie zapytania i dane JSON.
    "/bpp/autor/*/powiazania/*",
    # OAI-PMH, raporty generowane na żądanie, wyszukiwanie (POST).
    "/bpp/oai/*",
    "/bpp/raporty/*",
    "/bpp/build_search/*",
    "/bpp/update-multiseek-title/*",
    "/bpp/microsoft-auth-redirect/*",
    "/bpp/xlsx-issn-chunks/*",
    "/bpp/*autocomplete*",
    # Pliki do pobrania po rozszerzeniu.
    "/*.pdf",
    "/*.xlsx",
    "/*.xls",
    "/*.csv",
    "/*.bib",
    "/*.ris",
    "/*.docx",
    "/*.doc",
    "/*.odt",
    "/*.zip",
    "/*.json",
    "/*.xml",
    "/*.txt",
    "/*.css",
    "/*.js",
]

#: Fragmenty parametrów zapytania oznaczające eksport, wydruk lub plik
#: (``?format=``, ``?_export=xlsx``, ``?eksport=``, ``?pobierz=1``…).
WYKLUCZONE_PARAMETRY = [
    "format=",
    "export",
    "eksport",
    "pobierz",
    "download",
    "print",
    "wydruk",
]

#: Linki, których nie pobieramy niezależnie od adresu.
WYKLUCZONE_SELEKTORY = [
    "[target=_blank]",
    "[download]",
    ".no-prefetch",
    ".no-prefetch *",
    "[data-no-prefetch]",
    "[data-no-prefetch] *",
    "[rel~=nofollow]",
]


def reguly():
    """Reguły w postaci słownika (do ``json.dumps``)."""
    # ``pathname`` MUSI zaczynać się od ``/``: sam ``*`` jest rozwiązywany
    # względem ścieżki bieżącej strony i dopasowałby tylko jej podstrony
    # (sprawdzone w Chromium, test w ``integration_tests``).
    wykluczone_href = list(WYKLUCZONE_SCIEZKI) + [
        {"pathname": "/*", "search": f"*{fragment}*"}
        for fragment in WYKLUCZONE_PARAMETRY
    ]
    return {
        "prefetch": [
            {
                "source": "document",
                "where": {
                    "and": [
                        {"href_matches": DOZWOLONE_SCIEZKI},
                        {"not": {"href_matches": wykluczone_href}},
                        {"not": {"selector_matches": ", ".join(WYKLUCZONE_SELEKTORY)}},
                    ]
                },
                "eagerness": "moderate",
            }
        ]
    }


def reguly_json():
    """JSON reguł, bezpieczny do wstawienia w ``<script>``.

    ``<``, ``>`` i ``&`` zamieniamy na sekwencje ``\\uXXXX`` (JSON je
    rozumie), żeby żaden wzorzec nie zamknął znacznika ``</script>``.
    """
    tekst = json.dumps(reguly(), ensure_ascii=False)
    return tekst.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def czy_prefetch(request):
    """Czy żądanie to pobieranie z wyprzedzeniem, a nie wejście na stronę.

    Chromium wysyła ``Sec-Purpose: prefetch`` (także
    ``prefetch;prerender`` i ``prefetch;anonymous-client-ip``), starsze
    przeglądarki i Firefox — ``Purpose: prefetch`` lub ``X-Moz: prefetch``.
    """
    for naglowek in ("HTTP_SEC_PURPOSE", "HTTP_PURPOSE", "HTTP_X_MOZ"):
        wartosc = request.META.get(naglowek, "")
        if "prefetch" in wartosc.lower():
            return True
    return False
