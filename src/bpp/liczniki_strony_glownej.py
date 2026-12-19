"""Liczniki na stronie głównej uczelni (FD#635).

Administrator wybiera w Uczelni (pole ``liczniki_strony_glownej``), które
liczniki pokazać. Pusta lista (domyślnie) = liczników nie ma i nie liczymy
niczego. JAK wyglądają, wybiera się w konfiguratorze wyglądu (opcja
``liczniki_styl`` w ``motyw-konfig.js``): szablon renderuje markup wszystkich
wersji, a CSS motywu pokazuje jedną. Dzięki temu podgląd konfiguratora,
który podmienia tylko CSS, pokazuje zmianę od razu, a strona nie potrzebuje
żadnego dodatkowego zapytania o ustawienia motywu.

Izolacja wielu uczelni: rekordy zawężamy tym samym ``scope_rekord_do_uczelni``
co reszta strony głównej, autorów i jednostki — po jednostkach tej uczelni.
Statusy korekty ukryte w kanale „podgląd” wykluczamy bezwarunkowo, bo wynik
trafia do cache'a współdzielonego z anonimami.

Same liczby liczy ``get_uczelnia_context_data`` (cache cacheops na godzinę,
unieważniany generacją strony głównej), więc zapytania lecą najwyżej raz na
godzinę na uczelnię, a nie przy każdym żądaniu. Teksty (etykiety, zdania)
składa ``liczniki_do_szablonu`` już po cache'u, przy każdym żądaniu, w języku
strony: polskim albo angielskim (FD#669). Cache kontekstu jest wspólny dla
obu języków, więc nie może trzymać gotowych tekstów.
"""

from django.contrib.contenttypes.models import ContentType
from django.db.models import Count, Max, Min, Q
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.translation import get_language

REKORDY = "rekordy"
ARTYKULY = "artykuly"
KSIAZKI = "ksiazki"
DOKTORATY = "doktoraty"
HABILITACJE = "habilitacje"
AUTORZY = "autorzy"
JEDNOSTKI = "jednostki"
ZRODLA = "zrodla"
WYDAWCY = "wydawcy"
LATA = "lata"

#: (klucz, etykieta w adminie) — kolejność = kolejność na stronie.
LICZNIKI_CHOICES = [
    (REKORDY, "Publikacje (wszystkie rekordy)"),
    (ARTYKULY, "Artykuły (wydawnictwa ciągłe)"),
    (KSIAZKI, "Książki i rozdziały (wydawnictwa zwarte)"),
    (DOKTORATY, "Prace doktorskie"),
    (HABILITACJE, "Prace habilitacyjne"),
    (AUTORZY, "Autorzy z uczelni"),
    (JEDNOSTKI, "Jednostki (widoczne)"),
    (ZRODLA, "Czasopisma (źródła z pracami uczelni)"),
    (WYDAWCY, "Wydawcy (z pracami uczelni)"),
    (LATA, "Zakres lat (od–do)"),
]

#: Liczniki rodzajów publikacji (część „w tym …” zdania o publikacjach).
RODZAJE = (ARTYKULY, KSIAZKI, DOKTORATY, HABILITACJE)

#: klucz → (tytuł, ikona Foundation, nazwa URL-a lub None).
_WYGLAD = {
    REKORDY: ("Publikacje", "fi-page-multiple", None),
    ARTYKULY: ("Artykuły", "fi-page-copy", None),
    KSIAZKI: ("Książki i rozdziały", "fi-book", None),
    DOKTORATY: ("Prace doktorskie", "fi-bookmark", None),
    HABILITACJE: ("Prace habilitacyjne", "fi-trophy", None),
    AUTORZY: ("Autorzy", "fi-torsos-all", "bpp:browse_autorzy"),
    JEDNOSTKI: ("Jednostki", "fi-home", "bpp:browse_jednostki"),
    ZRODLA: ("Czasopisma", "fi-book-bookmark", "bpp:browse_zrodla"),
    WYDAWCY: ("Wydawcy", "fi-print", "bpp:browse_wydawcy"),
    LATA: ("Lata", "fi-calendar", "bpp:browse_lata"),
}

#: Wersja angielska (FD#669): klucz → (tytuł, l.poj., l.mn.). Teksty są tu,
#: a nie w pliku tłumaczeń, bo liczniki składają zdania z odmienionych form,
#: a po polsku form jest więcej niż dwie (patrz ``FORMY``).
WYGLAD_EN = {
    REKORDY: ("Publications", "publication", "publications"),
    ARTYKULY: ("Articles", "article", "articles"),
    KSIAZKI: ("Books and chapters", "book or chapter", "books and chapters"),
    DOKTORATY: ("Doctoral theses", "doctoral thesis", "doctoral theses"),
    HABILITACJE: (
        "Habilitation theses",
        "habilitation thesis",
        "habilitation theses",
    ),
    AUTORZY: ("Authors", "author", "authors"),
    JEDNOSTKI: ("Units", "unit", "units"),
    ZRODLA: ("Journals", "journal", "journals"),
    WYDAWCY: ("Publishers", "publisher", "publishers"),
    LATA: ("Years", "year", "years"),
}

#: Stałe teksty liczników w obu językach.
TEKSTY = {
    "pl": {
        "naglowek": "Baza w liczbach",
        "rok": "rok",
        "lata": "lata",
        "z_roku": "z roku {}",
        "z_lat": "z lat {}–{}",
        "i": "i",
        "w_tym": ", w tym {}",
        "obejmuje": "Baza obejmuje {}{}{}.",
        "obejmuje_rodzaje": "Baza obejmuje {}{}.",
        "obejmuje_lata": "Baza obejmuje publikacje{}.",
        "struktura": "Znajdziesz w niej {}.",
    },
    "en": {
        "naglowek": "Database in numbers",
        "rok": "year",
        "lata": "years",
        "z_roku": "from {}",
        "z_lat": "from {}–{}",
        "i": "and",
        "w_tym": ", including {}",
        "obejmuje": "The database covers {}{}{}.",
        "obejmuje_rodzaje": "The database covers {}{}.",
        "obejmuje_lata": "The database covers publications{}.",
        "struktura": "It includes {}.",
    },
}


def jezyk():
    """„en” na angielskiej wersji strony, w każdym innym przypadku „pl”."""
    return "en" if (get_language() or "").startswith("en") else "pl"


#: Formy rzeczownika po liczbie: (1, 2–4, 5+, biernik l.poj.). Biernik
#: l.mn. tych rzeczowników jest równy mianownikowi, więc wystarcza jedna
#: dodatkowa forma — do zdań „Baza obejmuje …”, „Znajdziesz w niej …”.
FORMY = {
    REKORDY: ("publikacja", "publikacje", "publikacji", "publikację"),
    ARTYKULY: ("artykuł", "artykuły", "artykułów", "artykuł"),
    KSIAZKI: (
        "książka lub rozdział",
        "książki i rozdziały",
        "książek i rozdziałów",
        "książkę lub rozdział",
    ),
    DOKTORATY: (
        "praca doktorska",
        "prace doktorskie",
        "prac doktorskich",
        "pracę doktorską",
    ),
    HABILITACJE: (
        "praca habilitacyjna",
        "prace habilitacyjne",
        "prac habilitacyjnych",
        "pracę habilitacyjną",
    ),
    AUTORZY: ("autor", "autorów", "autorów", "autora"),
    JEDNOSTKI: ("jednostka", "jednostki", "jednostek", "jednostkę"),
    ZRODLA: ("czasopismo", "czasopisma", "czasopism", "czasopismo"),
    WYDAWCY: ("wydawca", "wydawców", "wydawców", "wydawcę"),
}

#: Liczniki publikacji prowadzą do wyszukiwania precyzyjnego (multiseek):
#: klucz → wartość pola „Rodzaj wydawnictwa” (puste = całą bazę). Formularz
#: buduje ``BuildSearch`` z POST-a; strona ma ukryty formularz na każdy taki
#: licznik, a link z ``data-liczniki-szukaj`` wysyła go
#: (``liczniki-strony-glownej.js``). Bez JS link otwiera samą wyszukiwarkę.
SZUKAJ = {
    REKORDY: "",
    ARTYKULY: "wydawnictwo ciągłe",
    KSIAZKI: "wydawnictwo zwarte",
    DOKTORATY: "praca doktorska",
    HABILITACJE: "praca habilitacyjna",
}

_TYPY_REKORDOW = {
    ARTYKULY: "wydawnictwo_ciagle",
    KSIAZKI: "wydawnictwo_zwarte",
    DOKTORATY: "praca_doktorska",
    HABILITACJE: "praca_habilitacyjna",
}


def odmiana_liczebnika(liczba, jeden, kilka, wiele):
    """Forma rzeczownika po liczbie: 1 publikacja, 2–4 publikacje,
    5+ publikacji; 12–14 jak 5+ („12 publikacji”), 22–24 jak 2–4."""
    if liczba == 1:
        return jeden
    if liczba % 10 in (2, 3, 4) and liczba % 100 not in (12, 13, 14):
        return kilka
    return wiele


def formatuj_liczbe(liczba, jez="pl"):
    """12345 → „12 345” (twarda spacja); po angielsku „12,345”."""
    if jez == "en":
        return f"{liczba:,}"
    return f"{liczba:,}".replace(",", "\u00a0")


def wybrane_liczniki(uczelnia):
    """Wybrane klucze w kolejności z ``LICZNIKI_CHOICES`` (bez nieznanych)."""
    wybrane = set(uczelnia.liczniki_strony_glownej or [])
    return [klucz for klucz, _ in LICZNIKI_CHOICES if klucz in wybrane]


def _agregaty_rekordow(rekordy, klucze):
    """Jedno zapytanie na wszystkie liczniki oparte o ``Rekord``."""
    agregaty = {}
    if REKORDY in klucze:
        agregaty[REKORDY] = Count("id")
    for klucz, model in _TYPY_REKORDOW.items():
        if klucz in klucze:
            ct = ContentType.objects.get_by_natural_key("bpp", model)
            agregaty[klucz] = Count("id", filter=Q(id__0=ct.pk))
    if ZRODLA in klucze:
        agregaty[ZRODLA] = Count("zrodlo", distinct=True)
    if WYDAWCY in klucze:
        agregaty[WYDAWCY] = Count("wydawca", distinct=True)
    if LATA in klucze:
        agregaty["rok_od"] = Min("rok")
        agregaty["rok_do"] = Max("rok")
    if not agregaty:
        return {}
    return rekordy.order_by().aggregate(**agregaty)


def _liczba_autorow(uczelnia):
    """Autorzy z co najmniej jedną widoczną pracą zapisaną na jednostkę tej
    uczelni skupiającą pracowników (bez jednostek obcych)."""
    from bpp.models.cache import Autorzy
    from bpp.util.ukryte_statusy import wyklucz_ukryte_statusy

    qs = Autorzy.objects.filter(
        jednostka__uczelnia=uczelnia,
        jednostka__skupia_pracownikow=True,
        autor__pokazuj_w_indeksie=True,
    )
    qs = wyklucz_ukryte_statusy(
        qs, None, uczelnia=uczelnia, lookup="rekord__status_korekty_id"
    )
    return qs.order_by().values("autor_id").distinct().count()


def _liczba_jednostek(uczelnia):
    """Tyle, ile pokazuje indeks jednostek tej uczelni (``JednostkiView``)."""
    from bpp.models import Jednostka

    qs = Jednostka.objects.filter(widoczna=True, uczelnia=uczelnia)
    if uczelnia.pokazuj_tylko_jednostki_nadrzedne:
        qs = qs.filter(parent=None)
    return qs.count()


def _licznik(klucz, wartosci, jez="pl"):
    """Słownik licznika do szablonu albo None (zero / brak lat)."""
    t = TEKSTY[jez]
    tytul, ikona, nazwa_url = _WYGLAD[klucz]
    if jez == "en":
        tytul = WYGLAD_EN[klucz][0]
    szukaj = klucz in SZUKAJ
    if szukaj:
        url = reverse("bpp-multiseek-index")
    else:
        url = reverse(nazwa_url) if nazwa_url else None
    wspolne = {
        "klucz": klucz,
        "tytul": tytul,
        "ikona": ikona,
        "url": url,
        # id ukrytego formularza wyszukiwania (``formularze_szukaj``).
        "szukaj": f"liczniki-szukaj-{klucz}" if szukaj else None,
        # Liczba publikacji — można do niej dopisać „z lat …”.
        "publikacje": klucz == REKORDY or klucz in RODZAJE,
    }
    if klucz == LATA:
        od, do = wartosci.get("rok_od"), wartosci.get("rok_do")
        if od is None:
            return None
        jeden_rok = od == do
        return {
            **wspolne,
            "liczba": None,
            "wartosc": str(od) if jeden_rok else f"{od}–{do}",
            "html_wartosc": str(od) if jeden_rok else f"{od}–{do}",
            "opis": t["rok"] if jeden_rok else t["lata"],
            "z_lat": t["z_roku"].format(od) if jeden_rok else t["z_lat"].format(od, do),
        }
    liczba = wartosci.get(klucz)
    if not liczba:
        return None
    if jez == "en":
        _tytul, jeden, wiele = WYGLAD_EN[klucz]
        opis = jeden if liczba == 1 else wiele
        biernik = opis
    else:
        jeden, kilka, wiele, biernik = FORMY[klucz]
        opis = odmiana_liczebnika(liczba, jeden, kilka, wiele)
        if liczba != 1:
            biernik = opis
    return {
        **wspolne,
        "liczba": liczba,
        "wartosc": formatuj_liczbe(liczba, jez),
        "html_wartosc": html_liczby(liczba, jez),
        "opis": opis,
        "opis_biernik": biernik,
    }


def html_liczby(liczba, jez="pl"):
    """Liczba do szablonu z wartością w ``data-liczba`` — z niej odlicza
    animacja liczników (opcja konfiguratora „Animuj liczniki”)."""
    return format_html(
        '<span class="liczniki__liczba" data-liczba="{}">{}</span>',
        liczba,
        formatuj_liczbe(liczba, jez),
    )


def _link(licznik, tekst):
    if licznik["szukaj"]:
        return format_html(
            '<a href="{}" data-liczniki-szukaj="{}">{}</a>',
            licznik["url"],
            licznik["szukaj"],
            tekst,
        )
    if licznik["url"]:
        return format_html('<a href="{}">{}</a>', licznik["url"], tekst)
    return format_html("<b>{}</b>", tekst)


def _fraza(licznik):
    """„2 452 publikacje” w bierniku — link, gdy licznik ma swoją stronę."""
    return _link(
        licznik,
        format_html("{} {}", licznik["html_wartosc"], licznik["opis_biernik"]),
    )


def _wylicz(frazy, jez="pl"):
    """„a”, „a i b”, „a, b i c” (po angielsku „a, b and c”)."""
    if len(frazy) == 1:
        return frazy[0]
    return format_html(
        "{} {} {}",
        format_html_join(", ", "{}", ((f,) for f in frazy[:-1])),
        TEKSTY[jez]["i"],
        frazy[-1],
    )


def zdanie_o_publikacjach(po_kluczu, jez="pl"):
    """„Baza obejmuje 2 452 publikacje z lat 2003–2027, w tym 1 330
    artykułów i 1 121 książek i rozdziałów.” Gramatyczne przy dowolnym
    podzbiorze liczników; pusty tekst, gdy nie ma z czego go złożyć."""
    t = TEKSTY[jez]
    rekordy = po_kluczu.get(REKORDY)
    lata = po_kluczu.get(LATA)
    rodzaje = [_fraza(po_kluczu[k]) for k in RODZAJE if k in po_kluczu]
    z_lat = format_html(" {}", _link(lata, lata["z_lat"])) if lata else ""

    if rekordy:
        # xss-ok: szablon ze stałego słownika TEKSTY, dane jako argumenty
        w_tym = format_html(t["w_tym"], _wylicz(rodzaje, jez)) if rodzaje else ""
        # xss-ok: szablon ze stałego słownika TEKSTY, dane jako argumenty
        return format_html(t["obejmuje"], _fraza(rekordy), z_lat, w_tym)
    if rodzaje:
        # xss-ok: szablon ze stałego słownika TEKSTY, dane jako argumenty
        return format_html(t["obejmuje_rodzaje"], _wylicz(rodzaje, jez), z_lat)
    if lata:
        # xss-ok: szablon ze stałego słownika TEKSTY, dane jako argumenty
        return format_html(t["obejmuje_lata"], z_lat)
    return ""


def zdanie_o_strukturze(po_kluczu, jez="pl"):
    """„Znajdziesz w niej 164 autorów, 43 jednostki, 281 czasopism
    i 167 wydawców.”"""
    frazy = [
        _fraza(po_kluczu[k])
        for k in (AUTORZY, JEDNOSTKI, ZRODLA, WYDAWCY)
        if k in po_kluczu
    ]
    if not frazy:
        return ""
    # xss-ok: szablon ze stałego słownika TEKSTY, dane jako argumenty
    return format_html(TEKSTY[jez]["struktura"], _wylicz(frazy, jez))


def policz_liczniki(uczelnia, widoczne_rekordy):
    """Same liczby liczników (bez tekstów) albo ``None``, gdy uczelnia nic
    nie wybrała — wtedy bez żadnych zapytań. Wynik trafia do cache'a
    kontekstu strony głównej; teksty składa ``liczniki_do_szablonu``.

    ``widoczne_rekordy`` — queryset ``Rekord`` już zawężony do uczelni
    i bez ukrytych statusów (ten sam, z którego strona liczy
    ``total_rekord_count``).
    """
    klucze = wybrane_liczniki(uczelnia)
    if not klucze:
        return None

    wartosci = _agregaty_rekordow(widoczne_rekordy, klucze)
    if AUTORZY in klucze:
        wartosci[AUTORZY] = _liczba_autorow(uczelnia)
    if JEDNOSTKI in klucze:
        wartosci[JEDNOSTKI] = _liczba_jednostek(uczelnia)
    return {"klucze": klucze, "wartosci": wartosci}


def liczniki_do_szablonu(policzone, jez=None):
    """Dane liczników do szablonu w języku strony albo ``None``, gdy nie ma
    czego pokazać. Liczniki z wartością 0 są pomijane."""
    if not policzone:
        return None
    jez = jez or jezyk()
    wartosci = policzone["wartosci"]
    lista = [
        x
        for x in (_licznik(k, wartosci, jez) for k in policzone["klucze"])
        if x is not None
    ]
    if not lista:
        return None
    po_kluczu = {x["klucz"]: x for x in lista}

    # Wersja „Duża liczba”: na pierwszym planie publikacje (albo pierwszy
    # licznik z liczbą), pasek proporcji, gdy są artykuły i książki.
    z_liczba = [x for x in lista if x["liczba"] is not None]
    duza = po_kluczu.get(REKORDY) or (z_liczba[0] if z_liczba else None)
    art, ksi = po_kluczu.get(ARTYKULY), po_kluczu.get(KSIAZKI)
    proporcje = None
    if art and ksi:
        proporcje = {
            "artykuly": art,
            "ksiazki": ksi,
            "procent": round(100 * art["liczba"] / (art["liczba"] + ksi["liczba"])),
        }
    pomin = set()
    if duza:
        pomin.add(duza["klucz"])
    if duza is None or duza["publikacje"]:
        pomin.add(LATA)  # lata są przy dużej liczbie
    if proporcje:
        pomin |= {ARTYKULY, KSIAZKI}

    zdania = [
        z
        for z in (
            zdanie_o_publikacjach(po_kluczu, jez),
            zdanie_o_strukturze(po_kluczu, jez),
        )
        if z
    ]
    return {
        "naglowek": TEKSTY[jez]["naglowek"],
        # Ukryte formularze POST do ``BuildSearch`` — po jednym na licznik
        # publikacji; linki liczników wskazują je przez ``data-liczniki-szukaj``.
        "formularze_szukaj": [
            {"id": x["szukaj"], "rodzaj": SZUKAJ[x["klucz"]], "tytul": x["tytul"]}
            for x in lista
            if x["szukaj"]
        ],
        "lata_opis": TEKSTY[jez]["lata"],
        "lista": lista,
        "po_kluczu": po_kluczu,
        "zdanie": format_html_join(" ", "{}", ((z,) for z in zdania)),
        # Wersja „W kafelkach”: autorzy, jednostki, czasopisma, wydawcy i lata
        # trafiają do kafli; nad kaflami zostaje zdanie o publikacjach.
        "zdanie_nad_kaflami": zdanie_o_publikacjach(po_kluczu, jez),
        "duza": duza,
        "lata": po_kluczu.get(LATA),
        "lata_przy_duzej": bool(duza and duza["publikacje"] and LATA in po_kluczu),
        "proporcje": proporcje,
        "pozostale": [x for x in lista if x["klucz"] not in pomin],
    }
