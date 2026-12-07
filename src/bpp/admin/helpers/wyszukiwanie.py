"""Szybsze wyszukiwanie (``?q=``) w listach admina — te same wyniki."""

import re

from django.core.exceptions import FieldDoesNotExist
from django.db import models
from django.db.models.constants import LOOKUP_SEP
from django.utils.text import smart_split, unescape_string_literal

#: Tekst liczby całkowitej składa się tylko z cyfr i znaku minus.
_TYLKO_ZNAKI_LICZBY = re.compile(r"^[0-9-]+$")

#: Atrybut żądania z szukanym tekstem — ``get_search_fields`` nie dostaje
#: go w argumentach, a na ``self`` (ModelAdmin jest wspólny dla wątków)
#: trzymać go nie wolno.
_SZUKANY_TEKST = "_bpp_szukany_tekst"


def _pole_z_konca_sciezki(opts, sciezka):
    """Pole modelu na końcu ścieżki ``a__b__c`` albo ``None``."""
    pole = None
    for czesc in sciezka.split(LOOKUP_SEP):
        if czesc == "pk":
            czesc = opts.pk.name
        try:
            pole = opts.get_field(czesc)
        except FieldDoesNotExist:
            return None
        if hasattr(pole, "path_infos"):
            opts = pole.path_infos[-1].to_opts
    return pole


def _jest_polem_liczbowym(opts, pole_wyszukiwania):
    if pole_wyszukiwania[:1] in ("^", "=", "@"):
        return False
    pole = _pole_z_konca_sciezki(opts, pole_wyszukiwania)
    return isinstance(pole, models.IntegerField) and not pole.is_relation


def _slowa(szukany_tekst):
    """Słowa szukanego tekstu — tak samo jak dzieli je ``ModelAdmin``."""
    for slowo in smart_split(szukany_tekst):
        if slowo.startswith(('"', "'")) and slowo[0] == slowo[-1]:
            slowo = unescape_string_literal(slowo)
        yield slowo


class WyszukiwaniePomijaPolaLiczboweMixin:
    """Nie szuka w polach liczbowych tekstu, który liczbą być nie może.

    Admin szuka KAŻDEGO słowa we wszystkich ``search_fields`` przez
    ``UPPER(pole::text) LIKE '%słowo%'`` — także w polach liczbowych (ID,
    rok, PBN ID…). Gdy każde słowo zawiera znak inny niż cyfra lub minus
    (np. nazwisko), żadna liczba nie może go zawierać, więc te warunki tylko
    kosztują: liczone są dla każdego wiersza tabeli. Pomijamy je wtedy —
    wyniki są identyczne, a zapytania (lista i liczenie wyników) krótsze.
    """

    def get_search_results(self, request, queryset, search_term):
        setattr(request, _SZUKANY_TEKST, search_term)
        try:
            return super().get_search_results(request, queryset, search_term)
        finally:
            delattr(request, _SZUKANY_TEKST)

    def get_search_fields(self, request):
        pola = super().get_search_fields(request)
        szukany_tekst = getattr(request, _SZUKANY_TEKST, None)
        if not szukany_tekst:
            return pola
        slowa = list(_slowa(szukany_tekst))
        if not slowa or any(_TYLKO_ZNAKI_LICZBY.match(s) for s in slowa):
            return pola
        opts = self.model._meta
        return [p for p in pola if not _jest_polem_liczbowym(opts, str(p))]


class WyszukiwanieBezDistinctMixin:
    """Wyniki wyszukiwania bez duplikatów, ale bez ``SELECT DISTINCT``.

    Gdy ``search_fields`` sięga relacji wiele-do-wielu (np.
    ``slowa_kluczowe__name``), Django zgłasza, że wyniki mogą się powtarzać,
    i ``ChangeList`` dokłada ``.distinct()`` — po WSZYSTKICH kolumnach
    rekordu. Dla publikacji (kilkadziesiąt kolumn plus dołączone słowniki)
    samo planowanie takiego zapytania trwało w PostgreSQL ponad 100 ms,
    czyli dłużej niż jego wykonanie.

    Zamiast tego zawężamy listę warunkiem ``pk IN (wyniki wyszukiwania)``:
    ten sam zbiór rekordów, ta sama kolejność, bez duplikatów i bez
    ``DISTINCT``.

    Mixin musi stać w MRO PO ``BppDjangoQLSearchMixin`` — obejmuje zwykłe
    wyszukiwanie; ścieżka DjangoQL zostaje bez zmian.
    """

    def get_search_results(self, request, queryset, search_term):
        wyniki, moga_byc_duplikaty = super().get_search_results(
            request, queryset, search_term
        )
        if not moga_byc_duplikaty:
            return wyniki, False
        return queryset.filter(pk__in=wyniki.values("pk")), False
