"""Wspólna klasa indeksów A–Z (``Browser``) i zliczenia z cache'a."""

import hashlib

from django.contrib import messages
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models.functions import Substr
from django.db.models.query_utils import Q
from django.http import Http404
from django.shortcuts import redirect
from django.utils.functional import cached_property
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic import ListView

from bpp.views.cache_publiczny import DOMYSLNY_TTL, _generacja

LITERKI = "ABCDEFGHIJKLMNOPQRSTUVWYXZ"

PODWOJNE = {
    "A": ["A", "Ą", "ą"],
    "C": ["C", "Ć", "ć"],
    "E": ["E", "Ę", "ę"],
    "L": ["L", "Ł", "ł"],
    "N": ["N", "Ń", "ń"],
    "O": ["O", "Ó", "ó"],
    "Z": ["Z", "Ź", "Ż", "ź", "ż"],
}


def _build_char_to_literka():
    """Map any first-char (incl. polish diacritics, both cases) to canonical
    letter from LITERKI. Built once at import time."""
    mapping = {}
    for literka in LITERKI:
        mapping[literka] = literka
        mapping[literka.lower()] = literka
    for literka, variants in PODWOJNE.items():
        for v in variants:
            mapping[v] = literka
            mapping[v.lower()] = literka
    return mapping


_CHAR_TO_LITERKA = _build_char_to_literka()


def get_available_letters(queryset, field_name):
    """Return the set of LITERKI for which queryset has at least one row.

    One DB query (DISTINCT first char) instead of 26+ .exists() probes.

    ``.order_by()`` jest tu OBOWIĄZKOWE, nie kosmetyczne. Modele mają
    domyślne ``Meta.ordering`` (``Autor`` — ``["sort"]``, ``Zrodlo``
    i ``Jednostka`` — ``["nazwa"]``), a Django dokłada kolumny sortujące
    do ``SELECT DISTINCT``. Bez wyczyszczenia sortowania baza deduplikuje
    po parze ``(sort, literka)`` zamiast po samej literce i zwraca tyle
    wierszy, ile pasujących obiektów — deduplikację robi dopiero ``set()``
    niżej, po przesłaniu wszystkiego do Pythona. Pilnuje tego
    ``test_distinct_literek_nie_wciaga_kolumny_sortujacej``.
    """
    first_chars = (
        queryset.annotate(_first_char=Substr(field_name, 1, 1))
        .exclude(_first_char="")
        .order_by()
        .values_list("_first_char", flat=True)
        .distinct()
    )
    return {_CHAR_TO_LITERKA[ch] for ch in first_chars if ch and ch in _CHAR_TO_LITERKA}


#: Prefiks kluczy zliczeń — celowo inny niż ``cache_publiczny.PREFIKS``,
#: żeby dało się je rozróżnić w Redisie, ale generacja jest ta SAMA.
PREFIKS_ZLICZEN = "bpp-zliczenia:v1"


def _klucz_zliczenia(request, etykieta):
    """Klucz cache'a dla zliczenia strony przeglądania.

    ``request.get_host()`` jest składnikiem KRYTYCZNYM — to on izoluje
    uczelnie od siebie w multi-host (dokładnie jak w
    ``cache_publiczny._klucz``). Bez niego licznik autorów jednej uczelni
    pokazałby się na stronie drugiej.

    Znacznik generacji sprawia, że zapis ``Autor``/``Jednostka``/``Zrodlo``
    unieważnia zliczenia NATYCHMIAST — te modele są w
    ``BppConfig.MODELE_INWALIDUJACE_CACHE_PUBLICZNY``, więc bumpują tę samą
    generację, której używa cache całych stron.
    """
    surowy = "|".join([str(_generacja()), request.get_host().lower(), etykieta])
    return f"{PREFIKS_ZLICZEN}:{hashlib.sha256(surowy.encode('utf-8')).hexdigest()}"


def zliczenie_z_cache(request, etykieta, oblicz):
    """Policz raz i zapamiętaj — dla zliczeń niebędących treścią strony.

    Dotyczy ``paginator.count`` i rządka literek: obie wartości są
    identyczne dla każdego odwiedzającego, kosztują skan całej tabeli i
    zmieniają się wyłącznie przy edycji danych.

    Zmierzone na bazie UML (68 tys. autorów): wejście na ``/bpp/autorzy/``
    to 409 ms, z czego COUNT 163 ms + literki 174 ms, a właściwa strona
    50 autorów — 35 ms. Po wpięciu tego cache'a: 57 ms (7,2×).

    ``is None`` zamiast testu prawdziwości jest tu istotne: licznik ``0``
    i pusty zbiór liter są POPRAWNYMI zapamiętanymi wartościami.

    Gdy hosta nie da się ustalić (obiekt request niebędący
    ``HttpRequest`` — tak wołają widoki niektóre testy i narzędzia),
    liczymy świeżo i NIE zapamiętujemy. Podstawienie stałej w miejsce
    hosta zlałoby wszystkie uczelnie do jednego wpisu.
    """
    if not hasattr(request, "get_host"):
        return oblicz()

    klucz = _klucz_zliczenia(request, etykieta)
    wartosc = cache.get(klucz)
    if wartosc is None:
        wartosc = oblicz()
        cache.set(klucz, wartosc, DOMYSLNY_TTL)
    return wartosc


class PaginatorZeZliczeniemZCache(Paginator):
    """``Paginator``, którego ``count`` bierze się z ``zliczenie_z_cache``.

    Django woła ``paginator.count`` przy każdym renderze (numery stron,
    napis „N autorów"). Bez tego liczyłby ``COUNT(*)`` po całej tabeli z
    kompletem filtrów uczelni na każde żądanie.
    """

    def __init__(self, *args, licz_count=None, **kwargs):
        self._licz_count = licz_count
        super().__init__(*args, **kwargs)

    @cached_property
    def count(self):
        if self._licz_count is None:
            return super().count
        return self._licz_count()


class Browser(ListView):
    model = None
    param = None
    literka_field = None
    paginate_by = 40

    def setup(self, request, *args, **kwargs):
        """Zapamiętaj wybraną literkę ZANIM ktokolwiek ruszy ``self.kwargs``.

        ``get_context_data`` niżej robi ``self.kwargs.pop("literka")``, a
        pagination w ``MultipleObjectMixin.get_context_data`` biegnie
        DOPIERO po wyliczeniu argumentów tego wywołania — czyli paginator
        widziałby już ``kwargs`` bez literki. Dopóki literka służyła tylko
        do zbudowania querysetu (``get_queryset`` leci przed ``pop``), nie
        bolało; od kiedy wchodzi do klucza cache'a licznika, ``pop``
        sprawiłby, że WSZYSTKIE litery dzielą wpis policzony dla „wszyscy".
        Pilnuje tego ``test_zapamietane_zliczenia_nie_wyciekaja_miedzy_literami``.
        """
        super().setup(request, *args, **kwargs)
        self.literka = kwargs.get("literka")

    def get_search_string(self):
        return self.request.GET.get(self.param, "")

    def get_literka(self):
        # Fallback na ``self.kwargs`` jest konieczny, bo widoki bywają
        # instancjonowane ręcznie, z pominięciem ``setup()``:
        # ``v = AutorzyView(); v.request = ...; v.kwargs = {...}``. Taki
        # widok nigdy nie dojdzie do ``pop`` w ``get_context_data``, więc
        # odczyt wprost z ``kwargs`` jest tam poprawny.
        if not hasattr(self, "literka"):
            return self.kwargs.get("literka")
        return self.literka

    def get_queryset(self):
        literka = self.get_literka()
        sstr = self.get_search_string()

        if sstr:
            qry = self.model.objects.fulltext_filter(self.get_search_string())
        else:
            qry = self.model.objects.all()

        if literka:
            args = [literka]
            if literka in PODWOJNE:
                args = PODWOJNE[literka]

            qobj = Q(**{self.literka_field + "__istartswith": literka})
            for x in args[1:]:
                qobj |= Q(**{self.literka_field + "__istartswith": x})
            qry = qry.filter(qobj)  # **{self.param + "__istartswith": literka})

        # BEZ ``.distinct()``: żadna ścieżka filtrowania nie zwraca tu
        # zdublowanych wierszy, a Paginator wołał ``COUNT(DISTINCT …)`` po
        # wszystkich kolumnach modelu (29 dla Autora) przy każdym wejściu i
        # każdej kolejnej stronie. Ścieżka po ścieżce:
        #
        # * filtr „literki" — ``istartswith`` na własnej kolumnie modelu,
        # * ``fulltext_filter`` dla ``Zrodlo`` i ``Jednostka`` — predykat na
        #   jednokolumnowym tsvectorze, bez JOIN-a,
        # * ``fulltext_filter`` dla ``Autor`` — UWAGA, tu JOIN JEST:
        #   ``AutorManager.fulltext_annotate`` (``bpp/models/autor.py``)
        #   nadpisuje wersję z ``FulltextSearchMixin`` i zwraca
        #   ``Count("wydawnictwo_ciagle_autor", filter=Q(…deleted_at
        #   __isnull=True))``, co dokłada ``LEFT OUTER JOIN
        #   bpp_wydawnictwo_ciagle_autor``. Wierszy nie mnoży wyłącznie
        #   dlatego, że agregat wymusza ``GROUP BY`` po pk — deduplikacja
        #   pochodzi stamtąd, nie z braku złączenia. Zmiana tej adnotacji na
        #   NIEagregującą zostawi JOIN bez ``GROUP BY`` i wymaga własnej
        #   deduplikacji (pilnuje tego
        #   ``test_autorzy_view_fulltext_nie_mnozy_mimo_joinu_po_publikacjach``),
        # * ``AutorzyView`` — ``pk__in=<podzapytanie z GROUP BY>`` (``IN``,
        #   nie JOIN), ``Exists()``/``OuterRef`` plus ``select_related`` po FK,
        # * ``ZrodlaView`` — ``Exists()``/``OuterRef`` (nie JOIN),
        # * ``JednostkiView`` — ``scope_jednostki_do_uczelni`` (równość po
        #   skalarnym FK ``uczelnia``), ``widoczna``, ``parent=None``.
        #
        # Reguła na przyszłość: nowy filtr po relacji odwrotnej lub M2M ma
        # przynieść własną deduplikację RAZEM z sobą (jak robi to
        # ``scope_rekord_do_uczelni``), a nie przywracać bezwarunkowe
        # ``.distinct()`` w klasie bazowej.
        return qry

    def get_paginator(self, queryset, per_page, *args, **kwargs):
        """Paginator liczący ``count`` przez cache — chyba że trwa szukanie.

        Fraza szukana NIE trafia do klucza i przy szukaniu w ogóle nie
        cache'ujemy: przestrzeń fraz jest nieograniczona, więc robot
        przemielający ``?search=<cokolwiek>`` zaśmieciłby Redisa wpisami
        użytecznymi dokładnie raz. Strony bez frazy to najwyżej „wszyscy"
        + 26 liter na host — tyle wpisów jest tanie i trafiane stale.
        """
        if self.get_search_string():
            return super().get_paginator(queryset, per_page, *args, **kwargs)

        etykieta = f"{type(self).__name__}:count:{self.get_literka() or ''}"
        return PaginatorZeZliczeniemZCache(
            queryset,
            per_page,
            *args,
            licz_count=lambda: zliczenie_z_cache(
                self.request, etykieta, lambda: queryset.count()
            ),
            **kwargs,
        )

    def zapamietane_literki(self, base_qry):
        """Rządek dostępnych literek — jeden skan tabeli na generację.

        ``base_qry`` celowo NIE zależy od wybranej litery ani od frazy:
        rządek pokazuje ten sam zestaw na każdej podstronie, więc jeden
        wpis na host obsługuje je wszystkie.
        """
        return zliczenie_z_cache(
            self.request,
            f"{type(self).__name__}:literki",
            lambda: get_available_letters(base_qry, self.literka_field),
        )

    def get_context_data(self, **kw):
        return super().get_context_data(
            flt=self.request.GET.get(self.param),
            literki=LITERKI,
            wybrana=self.kwargs.pop("literka", None),
            **kw,
        )

    def get(self, request, *args, **kwargs):
        """Handle GET request with graceful pagination error handling."""
        try:
            return super().get(request, *args, **kwargs)
        except Http404 as e:
            # Check if this is a pagination error
            # Django converts EmptyPage/PageNotAnInteger to Http404 in paginate_queryset()
            error_msg = str(e)
            # Check for pagination errors in both Polish and English
            pagination_error_markers = [
                "Invalid page",  # English
                "Page is not",  # English
                "Nieprawidłowy numer strony",  # Polish - EmptyPage
                "Ta strona nie zawiera",  # Polish - EmptyPage
                "nie można przekształcić na liczbę",  # Polish - PageNotAnInteger
            ]
            is_pagination_error = any(
                marker in error_msg for marker in pagination_error_markers
            )

            if is_pagination_error:
                # Build redirect URL preserving all query parameters except 'page'
                params = request.GET.copy()
                params.pop("page", None)
                params["page"] = "1"

                redirect_url = request.path
                if params:
                    redirect_url += "?" + params.urlencode()

                # Guard against open redirects: only ever redirect within this
                # host. The constructed URL is always same-origin (request.path
                # + urlencoded params), so this guard passes in practice; the
                # fallback is a constant (not request-derived) so the redirect
                # sink only ever sees validated-or-literal data.
                if not url_has_allowed_host_and_scheme(
                    redirect_url, allowed_hosts={request.get_host()}
                ):
                    redirect_url = "/"

                # Add warning message
                messages.warning(
                    request,
                    "Podana strona nie istnieje. Przekierowano na pierwszą stronę.",
                )

                return redirect(redirect_url)
            else:
                # Not a pagination error, re-raise
                raise
