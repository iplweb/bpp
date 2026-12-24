"""Budowanie danych poszczególnych sekcji profilu autora.

Każdy builder dostaje (autor, limit, request) i zwraca słownik z danymi dla
szablonu albo ``None``, gdy sekcja jest pusta (wtedy zostaje automatycznie
ukryta, nawet jeśli włączona w konfiguracji). Modele importujemy leniwie, żeby
ten moduł dało się zaimportować wcześnie (np. w widoku).

Sekcje oparte na pracach autora liczymy w Pythonie z „indeksu prac”
(``_indeks_prac``): jednego wąskiego zapytania na żądanie, bez JOIN-a i bez
DISTINCT (``Rekord.objects.prace_autora`` filtruje ``pk__in=<podzapytanie>``,
więc każda praca występuje raz). Zbiór prac jednego autora jest ograniczony.
"""

from collections import Counter
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils.translation import gettext_lazy as _

from bpp import const
from bpp.profil_autora import (
    KLUCZ_DYSCYPLINY,
    KLUCZ_NAJLEPSZE_IF,
    KLUCZ_NAJLEPSZE_PK,
    KLUCZ_NAJNOWSZE_ARTYKULY,
    KLUCZ_NAJNOWSZE_ZWARTE,
    KLUCZ_OSIAGNIECIA_ARTYSTYCZNE,
    KLUCZ_OSTATNIO_EDYTOWANE,
    KLUCZ_PODSUMOWANIE,
    KLUCZ_PUNKTY_LATA,
    KLUCZ_STATYSTYKI_CHARAKTER,
    KLUCZ_WSPOLAUTORZY,
    KLUCZ_WYBRANE_PUBLIKACJE,
    KLUCZ_WYKRESY,
    KLUCZ_ZRODLA,
)

_SELECT_RELATED = ("charakter_formalny", "zrodlo", "wydawca")


#: Pola „indeksu prac" autora — wąskiego wiersza na pracę, z którego
#: liczymy wszystkie sekcje profilu (por. ``_indeks_prac``).
_POLA_INDEKSU = (
    "id",
    "rok",
    "punkty_kbn",
    "impact_factor",
    "ostatnio_zmieniony",
    "tytul_oryginalny_sort",
    "charakter_formalny__charakter_ogolny",
    "charakter_formalny__nazwa",
    "zrodlo_id",
    "zrodlo__nazwa",
)


class _Praca:
    """Wąski wiersz indeksu prac (atrybuty = ``_POLA_INDEKSU``, ``__`` → ``_``)."""

    __slots__ = tuple(pole.replace("__", "_") for pole in _POLA_INDEKSU)

    def __init__(self, wartosci):
        for nazwa, wartosc in zip(self.__slots__, wartosci, strict=True):
            setattr(self, nazwa, wartosc)


def _indeks_prac(autor, request=None):
    """Wszystkie prace autora jako wąskie wiersze — JEDNO zapytanie na żądanie.

    Sekcje profilu (podsumowanie, wykresy, statystyki, źródła, pięć list
    „najlepsze/najnowsze/…") liczymy w Pythonie z tego indeksu, a pełne
    rekordy pobieramy tylko dla prac, które trafią na listy. Wcześniej każda
    sekcja pytała bazę osobno; listy (``ORDER BY … LIMIT``) planista
    realizował, idąc indeksem po całej ``bpp_rekord_mat`` i sprawdzając
    autora wiersz po wierszu. Zmierzone na bazie UML (autor z 1447 pracami):
    same listy ~160 ms, indeks 13 ms. Zbiór prac jednego autora jest
    ograniczony (tysiące), więc trzymanie go w pamięci jest tanie.

    Memoizowany na ``request`` (sekcje wołają go wielokrotnie).
    """
    pamiec = None
    if request is not None:
        pamiec = request.__dict__.setdefault("_profil_indeks_prac", {})
        if autor.pk in pamiec:
            return pamiec[autor.pk]

    wynik = [
        _Praca(wiersz)
        for wiersz in _prace(autor, request).order_by().values_list(*_POLA_INDEKSU)
    ]
    if pamiec is not None:
        pamiec[autor.pk] = wynik
    return wynik


def _posortuj(prace, *klucze):
    """Posortuj jak ``ORDER BY`` w PostgreSQL. ``klucze`` — nazwy atrybutów,
    ``-`` na początku = malejąco. Jak w PostgreSQL: NULL na końcu przy
    rosnącym, na początku przy malejącym porządku. Remisy rozstrzyga
    ``tytul_oryginalny_sort``, potem klucz rekordu — bez tego o tym, które
    prace zmieszczą się w limicie listy, decydowałby przypadek."""
    wynik = list(prace)
    for klucz in reversed((*klucze, "tytul_oryginalny_sort", "id")):
        malejaco = klucz.startswith("-")
        nazwa = klucz.lstrip("-")
        wynik.sort(
            key=lambda p, n=nazwa: (getattr(p, n) is None, getattr(p, n)),
            reverse=malejaco,
        )
    return wynik


def _lista(autor, limit, request, warunek, *porzadek):
    """Sekcja-lista: ``limit`` prac spełniających ``warunek``, w porządku
    ``porzadek`` (por. ``_posortuj``). Pełne rekordy — jednym zapytaniem po
    kluczach wybranych prac."""
    from bpp.models import Rekord

    wybrane = _posortuj(filter(warunek, _indeks_prac(autor, request)), *porzadek)
    klucze = [praca.id for praca in wybrane[:limit]]
    if not klucze:
        return None
    rekordy = {
        tuple(rekord.pk): rekord
        for rekord in Rekord.objects.filter(pk__in=klucze).select_related(
            *_SELECT_RELATED
        )
    }
    prace = [rekordy[tuple(k)] for k in klucze if tuple(k) in rekordy]
    return {"prace": prace} if prace else None


def _uczelnia(request):
    from bpp.models import Uczelnia

    return Uczelnia.objects.get_for_request(request)


def ukryte_statusy_podgladu(request, uczelnia=None):
    """Statusy korekty ukryte na poziomie „podglad" dla oglądającego.

    Ten sam kanał i ta sama bramka (``moze_wprowadzac_dane``) co strona
    szczegółów rekordu (``PracaViewMixin``) i globalne wyszukiwanie: osoby
    z uprawnieniami redakcyjnymi widzą wszystko, pozostali (także
    ``request=None``) — bez prac o ukrytych statusach. Zwraca listę (nie lazy
    queryset), memoizowaną na ``request`` na czas żądania.
    """
    from bpp.permissions import moze_wprowadzac_dane

    if request is not None:
        zapamietane = getattr(request, "_profil_ukryte_podglad", None)
        if zapamietane is not None:
            return zapamietane

    user = getattr(request, "user", None)
    if user is not None and moze_wprowadzac_dane(user):
        wynik = []
    else:
        if uczelnia is None:
            uczelnia = _uczelnia(request)
        if uczelnia is None:
            # Nieustalona uczelnia (multi-hosted) — fail-closed.
            from bpp.util.ukryte_statusy import statusy_ukryte_w_dowolnej_uczelni

            wynik = statusy_ukryte_w_dowolnej_uczelni("podglad")
        else:
            wynik = list(uczelnia.ukryte_statusy("podglad"))

    if request is not None:
        request._profil_ukryte_podglad = wynik
    return wynik


def _prace(autor, request=None):
    """Prace autora do sekcji profilu — PEŁNY dorobek autora.

    Celowo BEZ ``scope_rekord_do_uczelni``: profil (i eksport BibTeX/RIS,
    który bierze ten sam zbiór) pokazuje cały dorobek osoby, także prace
    afiliowane wyłącznie w innej uczelni tej samej instalacji (multi-hosted).
    Decyzja: zgłoszenie #930, opis w docs/administrator/ogolna.md.
    """
    from bpp.models import Rekord

    qs = Rekord.objects.prace_autora(autor)
    ukryte = ukryte_statusy_podgladu(request)
    if ukryte:
        qs = qs.exclude(status_korekty_id__in=ukryte)
    return qs


def _agreguj_po_latach(pary):
    """Zsumuj wartości w obrębie roku.

    ``pary`` — iterowalne ``(rok, wartosc)``. Pomija wiersze z ``None`` w roku
    lub wartości. Zwraca ``(dane, maks, suma)``, gdzie ``dane`` to posortowana
    rosnąco po roku lista ``(rok, suma_w_roku)``. Dla pustego wejścia zwraca
    ``([], 0, 0)``.
    """
    licznik = {}
    for rok, wartosc in pary:
        if rok is None or wartosc is None:
            continue
        licznik[rok] = licznik.get(rok, 0) + wartosc
    if not licznik:
        return [], 0, 0
    dane = sorted(licznik.items())
    wartosci = list(licznik.values())
    return dane, max(wartosci), sum(wartosci)


# Wykresy roczne domyślnie pokazują ostatnie N lat (węższy, czytelny wykres;
# pełna historia bywa zbyt szeroka). Por. spec §3.5 / kalibracja wizualna.
OKNO_LAT_WYKRESU = 10


def _ostatnie_lata(dane):
    """Ogranicz serię ``(rok, wartosc)`` (rosnąco po roku) do ostatnich
    ``OKNO_LAT_WYKRESU`` lat z danymi."""
    return dane[-OKNO_LAT_WYKRESU:]


# --- buildery sekcji -------------------------------------------------------


def _najlepsze_pk(autor, limit, request):
    return _lista(
        autor,
        limit,
        request,
        lambda p: p.punkty_kbn is not None and p.punkty_kbn > 0,
        "-punkty_kbn",
        "-rok",
    )


def _najlepsze_if(autor, limit, request):
    return _lista(
        autor,
        limit,
        request,
        lambda p: p.impact_factor is not None and p.impact_factor > 0,
        "-impact_factor",
        "-rok",
    )


def _najnowsze_artykuly(autor, limit, request):
    return _lista(
        autor,
        limit,
        request,
        lambda p: (
            p.charakter_formalny_charakter_ogolny == const.CHARAKTER_OGOLNY_ARTYKUL
        ),
        "-rok",
    )


_CHARAKTERY_ZWARTE = (const.CHARAKTER_OGOLNY_KSIAZKA, const.CHARAKTER_OGOLNY_ROZDZIAL)


def _najnowsze_zwarte(autor, limit, request):
    return _lista(
        autor,
        limit,
        request,
        lambda p: p.charakter_formalny_charakter_ogolny in _CHARAKTERY_ZWARTE,
        "-rok",
    )


def _ostatnio_edytowane(autor, limit, request):
    return _lista(autor, limit, request, lambda p: True, "-ostatnio_zmieniony")


def _wybrane_publikacje(autor, limit, request):
    wybrane = list(
        autor.wybrane_publikacje.select_related("content_type").order_by("kolejnosc")
    )
    ukryte = set(ukryte_statusy_podgladu(request))
    prace = [
        w.publikacja
        for w in wybrane
        if w.publikacja is not None
        and getattr(w.publikacja, "status_korekty_id", None) not in ukryte
        # GenericFK rozwiązuje się przez ``_base_manager`` (widzi kosz) —
        # wyróżniona praca z kosza znika z profilu (i wraca po restore).
        and getattr(w.publikacja, "deleted_at", None) is None
    ]
    return {"prace": prace} if prace else None


def _osiagniecia_artystyczne(autor, limit, request):
    from osiagniecia_artystyczne.widocznosc import osiagniecia_do_profilu

    wszystkie = osiagniecia_do_profilu(autor)
    osiagniecia = list(wszystkie[:limit])
    if not osiagniecia:
        return None
    return {"osiagniecia": osiagniecia, "wiecej": wszystkie.count() > limit}


def _podsumowanie(autor, limit, request):
    # Liczba prac + łączny IF i punkty MNiSW, z indeksu prac (każda praca raz).
    liczba = 0
    impact_factor = punkty_kbn = Decimal(0)
    lata = []
    for praca in _indeks_prac(autor, request):
        liczba += 1
        impact_factor += praca.impact_factor or 0
        punkty_kbn += praca.punkty_kbn or 0
        if praca.rok is not None:
            lata.append(praca.rok)
    if not liczba:
        return None
    return {
        "liczba": liczba,
        "impact_factor": impact_factor,
        "punkty_kbn": punkty_kbn,
        "rok_od": min(lata, default=None),
        "rok_do": max(lata, default=None),
    }


def _statystyki_charakter(autor, limit, request):
    licznik = Counter(
        p.charakter_formalny_nazwa
        for p in _indeks_prac(autor, request)
        if p.charakter_formalny_nazwa
    )
    # Jeden charakter (albo żaden) — tabelka miałaby jeden wiersz, który
    # powtarza liczbę prac z podsumowania; sekcja nic nie wnosi, więc znika
    # (sąsiad w pasie rozciąga się jak przy każdej pustej sekcji).
    if len(licznik) <= 1:
        return None
    wiersze = sorted(licznik.items(), key=lambda x: (-x[1], x[0]))
    return {"wiersze": wiersze, "suma": sum(licznik.values())}


def _jeden_niezerowy_rok(dane):
    """Czy w serii ``(rok, wartosc)`` co najwyżej jeden rok ma wartość.

    Wykres „w latach” z jednym słupkiem (albo z samymi zerami i jednym
    słupkiem) nie pokazuje żadnego przebiegu — tę samą liczbę widać
    w kaflach podsumowania.
    """
    return sum(1 for _rok, wartosc in dane if wartosc) <= 1


def _wykres_lata(autor, limit, request):
    licznik = Counter(p.rok for p in _indeks_prac(autor, request) if p.rok is not None)
    if not licznik:
        return None
    dane = _ostatnie_lata(sorted(licznik.items()))
    if _jeden_niezerowy_rok(dane):
        return None
    maks = max(w for _rok, w in dane)
    return {"dane": dane, "maks": maks, "etykieta": _("prac"), "miejsca": 0}


def _wykres_sumy_lata(autor, pole, etykieta, request, miejsca=0):
    # Suma ``pole`` na rok, z indeksu prac (każda praca raz).
    dane, _maks, _suma = _agreguj_po_latach(
        (p.rok, getattr(p, pole)) for p in _indeks_prac(autor, request)
    )
    if not dane:
        return None
    dane = _ostatnie_lata(dane)
    # Auto-ukrycie liczone po OKNIE: same zera w ostatnich latach dają wykres
    # z płaskimi słupkami „0” — nie ma czego pokazywać (starsze wartości
    # i tak są poza wykresem). To samo, gdy niezerowy jest tylko jeden rok.
    if _jeden_niezerowy_rok(dane):
        return None
    maks = max(w for _rok, w in dane)
    # ``miejsca`` — miejsca po przecinku w etykietach (punkty całkowite, IF 2).
    return {"dane": dane, "maks": maks, "etykieta": etykieta, "miejsca": miejsca}


def _wykres_pk_lata(autor, limit, request):
    return _wykres_sumy_lata(autor, "punkty_kbn", _("pkt"), request)


def _wykres_if_lata(autor, limit, request):
    return _wykres_sumy_lata(autor, "impact_factor", "IF", request, miejsca=2)


#: Wykresy pasa „Wykresy w latach” — (nazwa, builder, typ raportu multiseeka
#: po kliknięciu roku), w kolejności na stronie. Wykresy punktowe otwierają
#: raport „tabela” (kolumny IF/PK); ``None`` — domyślny raport (lista).
_WYKRESY = (
    (_("Publikacje w latach"), _wykres_lata, None),
    (_("Punkty MNiSW w latach"), _wykres_pk_lata, "table"),
    (_("Impact Factor w latach"), _wykres_if_lata, "table"),
)


#: Próg pokazania pasa wykresów: co najmniej tyle prac w ogóle i tyle
#: RÓŻNYCH lat z pracami. Poniżej wykres „w latach” nie mówi nic, czego nie
#: mówią kafle podsumowania (liczba prac, IF, punkty) — dwa–trzy słupki po
#: 1–2 prace wyglądają za to jak pusta, niedokończona karta. Trzy lata to
#: minimum, przy którym widać jakikolwiek przebieg w czasie; dziesięć prac
#: to mniej więcej tyle, ile mieści się w samych listach prac na profilu.
MIN_PRAC_WYKRESOW = 10
MIN_LAT_WYKRESOW = 3


def _dosc_danych_na_wykresy(autor, request):
    """Czy autor ma dość prac (i lat z pracami), żeby pokazać wykresy."""
    lata = Counter(p.rok for p in _indeks_prac(autor, request))
    liczba_prac = sum(lata.values())
    lata.pop(None, None)
    return liczba_prac >= MIN_PRAC_WYKRESOW and len(lata) >= MIN_LAT_WYKRESOW


def _wykresy(autor, limit, request):
    # Wykresy stoją obok siebie w jednym pasie (równe wysokości z natury);
    # pusty wykres (np. autor bez IF) odpada, a pozostałe dzielą szerokość.
    # Autor z bardzo małym dorobkiem nie dostaje wykresów wcale — sekcja
    # znika, a sąsiednia połówka dobiera sobie inną parę (``zloz_pasy``).
    if not _dosc_danych_na_wykresy(autor, request):
        return None
    wykresy = []
    for nazwa, builder, raport in _WYKRESY:
        dane = builder(autor, limit, request)
        if dane is not None:
            wykresy.append({"nazwa": nazwa, "dane": dane, "raport": raport})
    return {"wykresy": wykresy} if wykresy else None


def _mozna_pokazac_sloty(request):
    """Ta sama bramka co raport slotów autora (``pokazuj_raport_slotow_autor``
    + grupa „raporty — wyświetlanie” dla opcji „zalogowanym”). Bez uczelni —
    jak ``UczelniaSettingRequiredMixin`` — pokazujemy; bez requestu nie da się
    ocenić uprawnień, więc (poza „pokazuj zawsze”) ukrywamy."""
    from bpp.models import OpcjaWyswietlaniaField

    uczelnia = _uczelnia(request)
    if uczelnia is None:
        return True
    if request is None:
        return (
            uczelnia.pokazuj_raport_slotow_autor
            == OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE
        )
    return uczelnia.sprawdz_uprawnienie("raport_slotow_autor", request)


def _punkty_lata(autor, limit, request):
    from bpp.models.cache.punktacja import Cache_Punktacja_Autora_Query

    if not _mozna_pokazac_sloty(request):
        return None

    qs = Cache_Punktacja_Autora_Query.objects.filter(autor=autor)
    uczelnia = _uczelnia(request)
    ukryte = set(ukryte_statusy_podgladu(request))
    if uczelnia is not None:
        ukryte |= set(uczelnia.ukryte_statusy("sloty"))
    if ukryte:
        qs = qs.exclude(rekord__status_korekty_id__in=ukryte)

    wiersze = list(
        qs.values("rekord__rok")
        .annotate(pkd=Sum("pkdaut"), sloty=Sum("slot"))
        .order_by("rekord__rok")
    )
    return {"wiersze": wiersze} if wiersze else None


def _dyscypliny(autor, limit, request):
    from bpp.models import Autorzy

    pary = (
        Autorzy.objects.filter(autor=autor)
        .exclude(dyscyplina_naukowa=None)
        .exclude(rekord__status_korekty_id__in=ukryte_statusy_podgladu(request))
        .values_list("rekord_id", "dyscyplina_naukowa__nazwa")
        .distinct()
    )
    licznik = Counter(nazwa for _r, nazwa in pary if nazwa)
    if not licznik:
        return None
    wiersze = sorted(licznik.items(), key=lambda x: (-x[1], x[0]))
    return {"wiersze": wiersze, "suma": sum(licznik.values())}


def _zrodla(autor, limit, request):
    licznik = Counter(
        p.zrodlo_nazwa
        for p in _indeks_prac(autor, request)
        if p.zrodlo_id is not None and p.zrodlo_nazwa
    )
    if not licznik:
        return None
    wiersze = sorted(licznik.items(), key=lambda x: (-x[1], x[0]))[:limit]
    return {"wiersze": wiersze}


def _wspolautorzy(autor, limit, request):
    from powiazania_autorow.models import AuthorConnection

    # Przy jednej pracy lista współautorów to po prostu jej lista autorów.
    if len(_indeks_prac(autor, request)) <= 1:
        return None

    # Współautor zostaje na liście niezależnie od flag ``pokazuj_*``
    # (to fakt bibliograficzny); szablon linkuje go tylko, gdy ma
    # publiczną stronę (``pokazuj_strone_autora``).
    ukryte = ukryte_statusy_podgladu(request)
    if ukryte:
        # ``AuthorConnection`` liczy współautorstwa globalnie, także z prac
        # o statusach ukrytych przed oglądającym — ranking zdradzałby wspólne
        # prace, których profil nie pokazuje. Liczymy więc na żywo z prac
        # widocznych dla oglądającego.
        wspolautorzy = _wspolautorzy_z_widocznych_prac(autor, limit, ukryte)
    else:
        polaczenia = (
            AuthorConnection.objects.filter(
                Q(primary_author=autor) | Q(secondary_author=autor)
            )
            .select_related("primary_author", "secondary_author")
            .order_by("-shared_publications_count")[:limit]
        )
        wspolautorzy = []
        for p in polaczenia:
            inny = (
                p.secondary_author
                if p.primary_author_id == autor.pk
                else p.primary_author
            )
            wspolautorzy.append({"autor": inny, "liczba": p.shared_publications_count})
    # Lista posortowana malejąco: gdy pierwszy ma jedną wspólną pracę, wszyscy
    # mają „(1)” — ranking „najczęstszych” niczego nie wyróżnia.
    if not wspolautorzy or wspolautorzy[0]["liczba"] <= 1:
        return None
    return {"wspolautorzy": wspolautorzy}


def _wspolautorzy_z_widocznych_prac(autor, limit, ukryte):
    """Najczęstsi współautorzy policzeni tylko z prac autora o statusach
    spoza ``ukryte`` — ta sama semantyka co ``AuthorConnection``
    (liczba WSPÓLNYCH prac). Dwa zapytania: ranking i autorzy."""
    from bpp.models import Autor, Autorzy

    widoczne_prace = (
        Autorzy.objects.filter(autor=autor)
        .exclude(rekord__status_korekty_id__in=list(ukryte))
        .values("rekord_id")
    )
    ranking = list(
        Autorzy.objects.filter(rekord_id__in=widoczne_prace)
        .exclude(autor_id=autor.pk)
        .values("autor_id")
        .annotate(liczba=Count("rekord_id", distinct=True))
        .order_by("-liczba", "autor_id")[:limit]
    )
    if not ranking:
        return []
    autorzy = Autor.objects.in_bulk([w["autor_id"] for w in ranking])
    return [
        {"autor": autorzy[w["autor_id"]], "liczba": w["liczba"]}
        for w in ranking
        if w["autor_id"] in autorzy
    ]


def lata_prac(autor, request):
    """Lata prac autora widocznych dla oglądającego — filtr „Lata”
    w wyszukiwarce na profilu (bez lat występujących tylko w pracach
    o ukrytych statusach)."""
    return autor.prace_w_latach(bez_statusow=ukryte_statusy_podgladu(request))


def jednostki_z_pracami(autor, request):
    """Jednostki z afiliacji w pracach autora widocznych dla oglądającego —
    filtr „Jednostki” w wyszukiwarce na profilu."""
    return autor.jednostki_gdzie_ma_publikacje(
        bez_statusow=ukryte_statusy_podgladu(request)
    )


def liczba_cytowan(autor, request, afiliowane=False):
    """Suma cytowań prac autora widocznych dla oglądającego (sekcja
    „Cytowania”)."""
    ukryte = ukryte_statusy_podgladu(request)
    if afiliowane:
        return autor.liczba_cytowan_afiliowane(bez_statusow=ukryte)
    return autor.liczba_cytowan(bez_statusow=ukryte)


def prace_stopni(autor, request):
    """Prace doktorskie i habilitacyjne autora widoczne dla oglądającego
    (sekcja „Stopnie naukowe”) — bez prac o ukrytych statusach. Dwa
    zapytania; manager relacji odwrotnej filtruje kosz."""
    ukryte = list(ukryte_statusy_podgladu(request))
    return {
        "doktorskie": list(
            autor.praca_doktorska_set.exclude(status_korekty_id__in=ukryte)
        ),
        "habilitacyjne": list(
            autor.praca_habilitacyjna_set.exclude(status_korekty_id__in=ukryte)
        ),
    }


_BUILDERY = {
    KLUCZ_PODSUMOWANIE: _podsumowanie,
    KLUCZ_NAJLEPSZE_PK: _najlepsze_pk,
    KLUCZ_NAJLEPSZE_IF: _najlepsze_if,
    KLUCZ_NAJNOWSZE_ARTYKULY: _najnowsze_artykuly,
    KLUCZ_NAJNOWSZE_ZWARTE: _najnowsze_zwarte,
    KLUCZ_OSTATNIO_EDYTOWANE: _ostatnio_edytowane,
    KLUCZ_WYBRANE_PUBLIKACJE: _wybrane_publikacje,
    KLUCZ_OSIAGNIECIA_ARTYSTYCZNE: _osiagniecia_artystyczne,
    KLUCZ_STATYSTYKI_CHARAKTER: _statystyki_charakter,
    KLUCZ_WYKRESY: _wykresy,
    KLUCZ_PUNKTY_LATA: _punkty_lata,
    KLUCZ_DYSCYPLINY: _dyscypliny,
    KLUCZ_ZRODLA: _zrodla,
    KLUCZ_WSPOLAUTORZY: _wspolautorzy,
}


def przygotuj_sekcje(autor, uczelnia=None, request=None):
    """Zwróć widoczne sekcje w kolejności renderowania, z danymi.

    Układ pobierany jest z ``uczelnia`` (``rozwiaz_uklad``), dane — z
    ``autor``. Każdy element to ``{"klucz", "nazwa", "template", "dane",
    "szerokosc", "karta"}`` (``dane`` jest ``None`` dla sekcji
    tylko-szablonowych — partial czyta wtedy ``autor`` itd. z kontekstu).

    Reguły pomijania:
    - sekcja TYLKO-SZABLONOWA (``template_only``) jest ZAWSZE dołączana —
      partial sam się bramkuje (``{% if %}``), a pusty wynik odrzuca dopiero
      tag ``pasy_profilu`` (przed parowaniem w pasy);
    - sekcja DATA-DRIVEN jest pomijana, gdy jej builder zwrócił ``None`` (pusta)
      lub gdy buildera (jeszcze) nie ma;
    - każda sekcja z progiem ``min_prac`` jest pomijana, gdy autor ma mniej
      prac (widocznych dla oglądającego — ta sama bramka statusów co listy).
    """
    from bpp.profil_autora import rozwiaz_uklad

    wynik = []
    for s in rozwiaz_uklad(uczelnia):
        if s["min_prac"] and len(_indeks_prac(autor, request)) < s["min_prac"]:
            continue
        if s["template_only"]:
            dane = None
        else:
            builder = _BUILDERY.get(s["klucz"])
            if builder is None:
                continue
            dane = builder(autor, s["limit"], request)
            if dane is None:
                continue
        wynik.append(
            {
                "klucz": s["klucz"],
                "nazwa": s["nazwa"],
                "template": s["template"],
                "dane": dane,
                "szerokosc": s["szerokosc"],
                "karta": s["karta"],
                "elastyczna": s["elastyczna"],
            }
        )
    return wynik
