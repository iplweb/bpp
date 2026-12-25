"""Typy publikacji i liczby prac do menu przycisku „Pokaż wszystkie prace”."""

from django.db.models import Count
from django.db.models.query_utils import Q
from django.utils.translation import gettext_lazy

from bpp.models import Rekord

PUBLIKACJE = "publikacje"
STRESZCZENIA = "streszczenia"
INNE = "inne"
TYPY = [PUBLIKACJE, STRESZCZENIA, INNE]
#: Etykiety typów w menu „Według typu” (wartość ``typ`` idzie do wyszukiwarki
#: po polsku, FD 669).
ETYKIETY_TYPOW = {
    PUBLIKACJE: gettext_lazy("publikacje"),
    STRESZCZENIA: gettext_lazy("streszczenia"),
    INNE: gettext_lazy("inne"),
}


#: Ile najliczniejszych charakterów formalnych pokazuje menu przycisku
#: „Pokaż wszystkie prace” na stronie autora.
LICZBA_CHARAKTEROW_W_MENU = 5


def _bez_ukrytych_w_wyszukiwarce(qs, uczelnia, redaktor):
    """``qs`` bez statusów ukrytych w multiwyszukiwarce — dla wszystkich poza
    redaktorami, jak w ``MyMultiseekResults.get_queryset``."""
    if redaktor or uczelnia is None:
        return qs
    # ``list()`` — stałe zamiast podzapytania: przy podzapytaniu planista
    # nie zna liczby wykluczanych statusów, zawyża szacunek wierszy i czyta
    # całą ``bpp_rekord_mat`` zamiast prac autora/jednostki. Zmierzone na
    # bazie UML (jednostka z 3,2 tys. prac): 117 → 25 ms.
    return qs.exclude(
        status_korekty_id__in=list(uczelnia.ukryte_statusy("multiwyszukiwarka"))
    )


def _liczby_prac(qs, uczelnia=None, redaktor=False):
    """Liczby prac ze zbioru ``qs`` (``Rekord`` bez duplikatów z joinów) do
    przycisku „Pokaż wszystkie prace (N)” i jego menu: zakresy lat, typy
    i najliczniejsze charaktery formalne.

    Ten sam zbiór co wyniki multiseek po kliknięciu — dla nie-redaktora bez
    statusów ukrytych w multiwyszukiwarce (por.
    ``MyMultiseekResults.get_queryset``).

    Zakresy lat (i ich kolejność) bierzemy z ``OkresEwaluacji`` — to TYLKO
    źródło zakresów: pozycje dostaje każdy zbiór z pracami w danych latach,
    bez żadnych warunków ewaluacyjnych (N, dyscypliny itp.), a UI nie używa
    słownictwa ewaluacyjnego. Zakresy — jedno małe zapytanie; liczby —
    JEDNO zapytanie agregujące (``COUNT … FILTER``); charaktery — jedno
    grupujące.
    Zwraca ``{"wszystkie": N, "okresy": [{"rok_od", "rok_do", "liczba"}],
    "typy": [{"nazwa", "liczba"}], "charaktery": [{"nazwa", "liczba"}],
    "ma_menu": bool}`` — tylko okresy i typy z co najmniej jedną pracą.
    ``uczelnia`` — już pobrana przez widok (bez dodatkowego zapytania);
    ``redaktor`` — jak w multiseeku, ukryte statusy odcinamy wszystkim poza
    redaktorami.
    """
    from ewaluacja_common.models import OkresEwaluacji

    okresy = list(OkresEwaluacji.objects.values_list("rok_od", "rok_do"))

    qs = _bez_ukrytych_w_wyszukiwarce(qs, uczelnia, redaktor)

    agregaty = {"wszystkie": Count("*")}
    for nr, (rok_od, rok_do) in enumerate(okresy):
        w_okresie = Q(rok__range=(rok_od, rok_do))
        agregaty[f"okres_{nr}"] = Count("rok", filter=w_okresie)
    # Typy jak w filtrze „Typ publikacji” (por. ``TypRekorduObject``).
    publikacja = Q(charakter_formalny__publikacja=True)
    streszczenie = Q(charakter_formalny__streszczenie=True)
    agregaty["typ_publikacje"] = Count("pk", filter=publikacja)
    agregaty["typ_streszczenia"] = Count("pk", filter=streszczenie)
    agregaty["typ_inne"] = Count(
        "pk",
        filter=Q(charakter_formalny__isnull=False) & ~publikacja & ~streszczenie,
    )
    liczby = qs.aggregate(**agregaty)

    # Najliczniejsze charaktery formalne — do menu „Według charakteru” przy
    # przycisku „Pokaż wszystkie prace” (jedno zapytanie grupujące).
    charaktery = list(
        qs.exclude(charakter_formalny=None)
        .values("charakter_formalny__nazwa")
        .annotate(liczba=Count("*"))
        .order_by("-liczba", "charakter_formalny__nazwa")[:LICZBA_CHARAKTEROW_W_MENU]
    )

    wynik = {
        "wszystkie": liczby["wszystkie"],
        "charaktery": [
            {"nazwa": c["charakter_formalny__nazwa"], "liczba": c["liczba"]}
            for c in charaktery
        ],
        "typy": [
            {"nazwa": typ, "liczba": liczby[f"typ_{typ}"]}
            for typ in TYPY
            if liczby[f"typ_{typ}"]
        ],
        "okresy": [
            {"rok_od": rok_od, "rok_do": rok_do, "liczba": liczby[f"okres_{nr}"]}
            for nr, (rok_od, rok_do) in enumerate(okresy)
            if liczby[f"okres_{nr}"]
        ],
    }
    wynik["ma_menu"] = bool(wynik["okresy"] or wynik["typy"] or wynik["charaktery"])
    return wynik


def liczby_prac_autora(autor, uczelnia=None, redaktor=False):
    """Liczby prac autora („autor = X”; podzapytanie po ``Autorzy`` — bez
    duplikatów z joinu). Opis wyniku: ``_liczby_prac``."""
    from bpp.models.cache import Autorzy

    qs = Rekord.objects.filter(
        pk__in=Autorzy.objects.filter(autor=autor).values("rekord_id")
    )
    return _liczby_prac(qs, uczelnia, redaktor)


def liczby_prac_zrodla(zrodlo, uczelnia=None, redaktor=False):
    """Liczby prac źródła — ten sam zbiór, co przycisk „Pokaż wszystkie
    publikacje” na jego stronie. Opis wyniku: ``_liczby_prac``."""
    return _liczby_prac(Rekord.objects.filter(zrodlo=zrodlo), uczelnia, redaktor)


#: Pozycje „Książki” / „Rozdziały” w menu przycisku prac na stronie wydawcy
#: (``wartosc`` z ``podzial_wydawcy`` → nazwa w menu).
RODZAJE_W_MENU_WYDAWCY = {
    "książka": gettext_lazy("Książki"),
    "rozdział": gettext_lazy("Rozdziały"),
}


def liczby_prac_wydawcy(wydawca, uczelnia=None, redaktor=False):
    """Liczby prac wydawcy (razem z aliasami) do przycisku „Pokaż wszystkie
    publikacje” i jego menu. Opis wyniku: ``_liczby_prac`` plus ``rodzaje``
    (``[{"nazwa", "wartosc", "liczba"}]``) — książki i rozdziały, gdy wydawca
    ma więcej niż jeden rodzaj prac.

    Liczby rodzajów liczymy tak jak resztę menu — na zbiorze multiwyszukiwarki
    (``_bez_ukrytych_w_wyszukiwarce``), nie z ``podzial_wydawcy`` (kanał
    podglądu): inaczej „Książki (1)” mogłyby po kliknięciu dać zero wyników.
    """
    from bpp.podzial_wydawcy import KATEGORIE

    prace = wydawca.prace()
    wynik = _liczby_prac(prace, uczelnia, redaktor)
    sumy = dict(
        _bez_ukrytych_w_wyszukiwarce(prace, uczelnia, redaktor)
        .values_list("charakter_formalny__charakter_ogolny")
        .annotate(liczba=Count("pk"))
        .order_by()
    )
    wynik["rodzaje"] = []
    if sum(1 for kod, *_ in KATEGORIE if sumy.get(kod)) > 1:
        wynik["rodzaje"] = [
            {
                "nazwa": RODZAJE_W_MENU_WYDAWCY[wartosc],
                "wartosc": wartosc,
                "liczba": sumy[kod],
            }
            for kod, wartosc, *_ in KATEGORIE
            if wartosc in RODZAJE_W_MENU_WYDAWCY and sumy.get(kod)
        ]
    wynik["ma_menu"] = wynik["ma_menu"] or bool(wynik["rodzaje"])
    return wynik


def liczby_prac_jednostki(pks, uczelnia=None, redaktor=False):
    """Liczby prac jednostki razem z jednostkami podrzędnymi — ten sam zbiór,
    co przycisk „Pokaż wszystkie publikacje” na jej stronie (także w stylu
    wydziału: całe poddrzewo). ``pks`` — klucze jednostki i jej potomków.
    Opis wyniku: ``_liczby_prac``."""
    from bpp.models.cache import Autorzy

    qs = Rekord.objects.filter(
        pk__in=Autorzy.objects.filter(jednostka__in=pks).values("rekord_id")
    )
    return _liczby_prac(qs, uczelnia, redaktor)
