"""Liczniki na stronie głównej uczelni (FD#635).

Administrator wybiera w Uczelni (pole ``liczniki_strony_glownej``), które
liczniki pokazać w pasku nad sekcją „Przeglądaj bazę publikacji”. Pusta
lista (domyślnie) = paska nie ma i nie liczymy niczego.

Izolacja wielu uczelni: rekordy zawężamy tym samym ``scope_rekord_do_uczelni``
co reszta strony głównej (licznik „Rekordy w bazie” równa się więc liczbie,
od której zależy przycisk „Przeglądaj najnowsze prace”), autorów i jednostki
— po jednostkach tej uczelni. Statusy korekty ukryte w kanale „podgląd”
wykluczamy bezwarunkowo, bo wynik trafia do cache'a współdzielonego
z anonimami.

Liczy ``get_uczelnia_context_data`` (cache cacheops na godzinę,
unieważniany generacją strony głównej), więc zapytania lecą najwyżej raz na
godzinę na uczelnię, a nie przy każdym żądaniu.
"""

from django.contrib.contenttypes.models import ContentType
from django.db.models import Count, Max, Min, Q
from django.urls import reverse

REKORDY = "rekordy"
ARTYKULY = "artykuly"
KSIAZKI = "ksiazki"
DOKTORATY = "doktoraty"
HABILITACJE = "habilitacje"
AUTORZY = "autorzy"
JEDNOSTKI = "jednostki"
ZRODLA = "zrodla"
LATA = "lata"

#: (klucz, etykieta w adminie) — kolejność = kolejność na stronie.
LICZNIKI_CHOICES = [
    (REKORDY, "Rekordy w bazie (wszystkie typy)"),
    (ARTYKULY, "Artykuły (wydawnictwa ciągłe)"),
    (KSIAZKI, "Książki i rozdziały (wydawnictwa zwarte)"),
    (DOKTORATY, "Prace doktorskie"),
    (HABILITACJE, "Prace habilitacyjne"),
    (AUTORZY, "Autorzy z uczelni"),
    (JEDNOSTKI, "Jednostki (widoczne)"),
    (ZRODLA, "Źródła (czasopisma z pracami uczelni)"),
    (LATA, "Zakres lat (od–do)"),
]

#: klucz → (etykieta na stronie, ikona Foundation, nazwa URL-a lub None).
_WYGLAD = {
    REKORDY: ("Rekordy w bazie", "fi-database", None),
    ARTYKULY: ("Artykuły", "fi-page-multiple", None),
    KSIAZKI: ("Książki i rozdziały", "fi-book", None),
    DOKTORATY: ("Prace doktorskie", "fi-bookmark", None),
    HABILITACJE: ("Prace habilitacyjne", "fi-trophy", None),
    AUTORZY: ("Autorzy", "fi-torsos-all", "bpp:browse_autorzy"),
    JEDNOSTKI: ("Jednostki", "fi-home", "bpp:browse_jednostki"),
    ZRODLA: ("Źródła", "fi-book-bookmark", "bpp:browse_zrodla"),
    LATA: ("Lata", "fi-calendar", "bpp:browse_lata"),
}

_TYPY_REKORDOW = {
    ARTYKULY: "wydawnictwo_ciagle",
    KSIAZKI: "wydawnictwo_zwarte",
    DOKTORATY: "praca_doktorska",
    HABILITACJE: "praca_habilitacyjna",
}


def formatuj_liczbe(liczba):
    """12345 → „12 345” (twarda spacja jako separator tysięcy)."""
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


def policz_liczniki(uczelnia, widoczne_rekordy):
    """Lista liczników do szablonu: słowniki z ``etykieta``, ``wartosc``
    (już sformatowany tekst), ``ikona``, ``url`` (albo ``None``).

    ``widoczne_rekordy`` — queryset ``Rekord`` już zawężony do uczelni
    i bez ukrytych statusów (ten sam, z którego strona liczy
    ``total_rekord_count``).
    """
    klucze = wybrane_liczniki(uczelnia)
    if not klucze:
        return []

    wartosci = _agregaty_rekordow(widoczne_rekordy, klucze)
    if AUTORZY in klucze:
        wartosci[AUTORZY] = _liczba_autorow(uczelnia)
    if JEDNOSTKI in klucze:
        wartosci[JEDNOSTKI] = _liczba_jednostek(uczelnia)

    wynik = []
    for klucz in klucze:
        etykieta, ikona, nazwa_url = _WYGLAD[klucz]
        if klucz == LATA:
            od, do = wartosci.get("rok_od"), wartosci.get("rok_do")
            if od is None:
                continue  # brak rekordów — nie ma czego pokazać
            wartosc = str(od) if od == do else f"{od}–{do}"
        else:
            wartosc = formatuj_liczbe(wartosci[klucz])
        wynik.append(
            {
                "klucz": klucz,
                "etykieta": etykieta,
                "wartosc": wartosc,
                "ikona": ikona,
                "url": reverse(nazwa_url) if nazwa_url else None,
            }
        )
    return wynik
