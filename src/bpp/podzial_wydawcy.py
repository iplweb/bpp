"""Strona wydawcy: podział prac na książki, rozdziały i resztę.

Kategoria to charakter ogólny charakteru formalnego (``charakter_ogolny``) —
to samo kryterium co pole multiseeka „Charakter formalny ogólny”
(``CharakterOgolnyQueryObject``), więc liczba na stronie zgadza się z liczbą
wyników po kliknięciu. Liczy JEDNO zapytanie agregujące (rok × kategoria).
"""

from django.db.models import Count, F
from django.utils.translation import get_language, ngettext
from django.utils.translation import gettext_lazy as _
from polish_inflection import (
    DOPEŁNIACZ,
    MIANOWNIK,
    MNOGA,
    POJEDYNCZA,
    odmiana_liczebnikowa,
    odmien_fraze,
)

from bpp import const
from bpp.profil_autora_dane import OKNO_LAT_WYKRESU, ukryte_statusy_podgladu

#: (kod charakteru ogólnego, wartość pola multiseeka, nazwa w mianowniku l.poj.
#: (odmienia ją polish_inflection), nazwa wykresu w latach albo None — bez
#: osobnego wykresu).
KATEGORIE = (
    (
        const.CHARAKTER_OGOLNY_KSIAZKA,
        "książka",
        "książka",
        _("Książki w latach"),
    ),
    (
        const.CHARAKTER_OGOLNY_ROZDZIAL,
        "rozdział",
        "rozdział",
        _("Rozdziały w latach"),
    ),
    (
        const.CHARAKTER_OGOLNY_ARTYKUL,
        "artykuł",
        "artykuł",
        None,
    ),
    (
        const.CHARAKTER_OGOLNY_INNE,
        "inne",
        "inna praca",
        None,
    ),
)

#: Charakter ogólny rekordu (przez charakter formalny).
_KOD = F("charakter_formalny__charakter_ogolny")


#: Wersja angielska opisów „1 książka” / „5 książek” (FD 669): po polsku
#: odmienia polish_inflection, po angielsku wystarczą dwie formy z gettext.
def _z_liczba_en(liczba, nazwa):
    formy = {
        "książka": ngettext("%(liczba)s książka", "%(liczba)s książki", liczba),
        "rozdział": ngettext("%(liczba)s rozdział", "%(liczba)s rozdziały", liczba),
        "artykuł": ngettext("%(liczba)s artykuł", "%(liczba)s artykuły", liczba),
        "inna praca": ngettext(
            "%(liczba)s inna praca", "%(liczba)s inne prace", liczba
        ),
    }
    return formy[nazwa] % {"liczba": liczba}


#: Etykieta wartości wykresu (dopełniacz l.mn.) — tłumaczona dla wersji EN.
_ETYKIETY_WYKRESU = {"książka": _("książek"), "rozdział": _("rozdziałów")}


def _z_liczba(liczba, nazwa, przypadek=MIANOWNIK):
    """„1 książka”, „5 książek”; w bierniku „1 książkę”, „1 inną pracę”."""
    if get_language() == "en":
        return _z_liczba_en(liczba, nazwa)
    rzeczownik = nazwa.split()[-1]
    forma = odmiana_liczebnikowa(rzeczownik, liczba, przypadek)
    if rzeczownik != nazwa:
        # odmiana_liczebnikowa zna pojedyncze wyrazy; przymiotnik dobieramy
        # do formy, którą liczebnik narzucił rzeczownikowi.
        frazy = (
            odmien_fraze(nazwa, przypadek, POJEDYNCZA),
            odmien_fraze(nazwa, przypadek, MNOGA),
            odmien_fraze(nazwa, DOPEŁNIACZ, MNOGA),
        )
        forma = next(f for f in frazy if f.split()[-1] == forma)
    return f"{liczba} {forma}"


def _wiersze(prace, request):
    from bpp.models import Rekord

    ukryte = ukryte_statusy_podgladu(request)
    if ukryte:
        prace = prace.exclude(status_korekty_id__in=ukryte)
    return list(
        Rekord.objects.filter(pk__in=prace.values("pk"))
        .values("rok", kod=_KOD)
        .annotate(liczba=Count("pk"))
        .order_by("rok")
    )


def podzial_wydawcy(prace, request=None):
    """Zwraca ``{"podzial": [...], "wykresy_kategorii": [...]}``.

    ``podzial`` — niepuste kategorie w stałej kolejności (książki, rozdziały,
    artykuły, inne): ``{"wartosc", "liczba", "opis"}``, gdzie ``wartosc`` idzie
    do BuildSearch jako ``charakter_ogolny``, a ``opis`` to np. „1 książka”.

    ``wykresy_kategorii`` — wykresy „Książki w latach” / „Rozdziały w latach”
    w kształcie ``wykresy.html``; ``pola`` dokłada do kliknięcia w rok filtr
    kategorii (klik daje książki z danego roku, nie wszystkie prace).
    """
    wiersze = _wiersze(prace, request)

    sumy = {}
    lata = {}
    for w in wiersze:
        sumy[w["kod"]] = sumy.get(w["kod"], 0) + w["liczba"]
        if w["rok"] is not None:
            lata.setdefault(w["kod"], []).append((w["rok"], w["liczba"]))

    podzial = []
    wykresy = []
    for kod, wartosc, nazwa, nazwa_wykresu in KATEGORIE:
        liczba = sumy.get(kod, 0)
        if not liczba:
            continue
        podzial.append(
            {
                "wartosc": wartosc,
                "liczba": liczba,
                "opis": _z_liczba(liczba, nazwa),
            }
        )
        dane = lata.get(kod, [])[-OKNO_LAT_WYKRESU:]
        if nazwa_wykresu and dane:
            wykresy.append(
                {
                    "nazwa": nazwa_wykresu,
                    "dane": {
                        "dane": dane,
                        "maks": max(wartosc_roku for _rok, wartosc_roku in dane),
                        "etykieta": str(
                            _ETYKIETY_WYKRESU.get(nazwa)
                            or odmien_fraze(nazwa, DOPEŁNIACZ, MNOGA)
                        ),
                        "miejsca": 0,
                    },
                    "raport": None,
                    "pola": [("charakter_ogolny", wartosc)],
                }
            )
    return {"podzial": podzial, "wykresy_kategorii": wykresy}
