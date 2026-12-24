"""Szybsze wyszukiwanie (``?q=``) w listach admina — te same wyniki."""

import re

from django.core.exceptions import FieldDoesNotExist
from django.db import connections, models
from django.db.models.constants import LOOKUP_SEP
from django.db.models.expressions import RawSQL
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


#: Kolumny objęte indeksem trygramowym wyszukiwania w adminie: tabela →
#: kolumny w kolejności z wyrażenia indeksu. Indeksy zakłada migracja
#: ``bpp/0555_admin_wyszukiwanie_trygramy`` — zmiana tej listy wymaga nowej
#: migracji z nowym wyrażeniem (inaczej PostgreSQL przestanie używać indeksu;
#: wyniki zostaną poprawne, tylko wolne — pilnują tego testy).
KOLUMNY_INDEKSU_TRYGRAMOWEGO = {
    "bpp_wydawnictwo_ciagle": (
        "tytul",
        "tytul_oryginalny",
        "szczegoly",
        "uwagi",
        "informacje",
        "issn",
        "e_issn",
        "adnotacje",
        "doi",
        "pbn_uid_id",
        "id",
        "rok",
        "liczba_znakow_wydawniczych",
    ),
    "bpp_wydawnictwo_zwarte": (
        "tytul",
        "tytul_oryginalny",
        "szczegoly",
        "uwagi",
        "informacje",
        "isbn",
        "wydawca_opis",
        "redakcja",
        "adnotacje",
        "doi",
        "pbn_uid_id",
        "id",
        "rok",
        "liczba_znakow_wydawniczych",
    ),
    "bpp_zrodlo": ("nazwa", "skrot"),
    "bpp_autor": (
        "imiona",
        "nazwisko",
        "pseudonim",
        "poprzednie_nazwiska",
        "email",
        "www",
        "telefon",
        "orcid",
        "id",
        "pbn_id",
        "system_kadrowy_id",
    ),
}

#: Trygramy powstają z ciągów co najmniej trzech liter/cyfr. Krótszego słowa
#: indeks nie zawęzi (przeglądałby się cały), więc wtedy go nie używamy.
_SLOWO_DLA_TRYGRAMOW = re.compile(r"\w{3,}")


def wyrazenie_trygramowe(kolumny):
    """Wyrażenie SQL indeksu: sklejone kolumny, wielkimi literami.

    Musi być IDENTYCZNE z wyrażeniem w migracji, inaczej PostgreSQL nie
    dopasuje indeksu. Rzutowanie na ``text`` jest jawne, bo ``liczba ||
    tekst`` jest w PostgreSQL ``STABLE`` i nie nadaje się do indeksu.
    """
    return (
        "UPPER("
        + " || '|' || ".join(f"COALESCE(\"{k}\"::text, '')" for k in kolumny)
        + ")"
    )


def _kolumna_lokalna(opts, sciezka):
    """Kolumna tabeli modelu, w której szuka ścieżka — albo ``None``.

    ``tytul`` → ``tytul``; ``pbn_uid__pk`` → ``pbn_uid_id`` (klucz obcy
    porównywany bez złączenia). Ścieżki wymagające złączenia → ``None``.
    """
    czesci = sciezka.split(LOOKUP_SEP)
    try:
        pole = opts.get_field(opts.pk.name if czesci[0] == "pk" else czesci[0])
    except FieldDoesNotExist:
        return None
    if not pole.concrete or pole.many_to_many or pole.one_to_many:
        return None
    if len(czesci) == 1:
        return pole.column
    if (
        len(czesci) == 2
        and pole.is_relation
        and czesci[1] in ("pk", pole.target_field.name)
    ):
        return pole.column
    return None


def _galaz_lokalna(model, lookupy_i_kolumny, slowo, pole_wyniku="pk"):
    """``SELECT pole_wyniku FROM tabela WHERE (lookupy OR …)``.

    Gdy wszystkie kolumny są w indeksie trygramowym tabeli, dokłada warunek
    na wyrażeniu indeksu: zbiór wyników jest ten sam (słowo w którejś
    kolumnie ⇒ słowo w sklejeniu kolumn), ale PostgreSQL czyta tylko
    wiersze wskazane przez indeks, a dokładne warunki sprawdza na nich.
    """
    warunek = models.Q.create(
        [(lookup, slowo) for lookup, _ in lookupy_i_kolumny],
        connector=models.Q.OR,
    )
    wynik = model._base_manager.filter(warunek)
    kolumny = KOLUMNY_INDEKSU_TRYGRAMOWEGO.get(model._meta.db_table)
    if (
        kolumny
        and all(k in kolumny for _, k in lookupy_i_kolumny)
        and _SLOWO_DLA_TRYGRAMOW.search(slowo)
    ):
        ops = connections[wynik.db].ops
        wzorzec = "%" + ops.prep_for_like_query(slowo) + "%"
        wynik = wynik.filter(
            RawSQL(
                f"{wyrazenie_trygramowe(kolumny)} LIKE UPPER(%s)",
                (wzorzec,),
                output_field=models.BooleanField(),
            )
        )
    return wynik.order_by().values(pole_wyniku)


class WyszukiwanieTrygramoweMixin:
    """Wyszukiwanie ``?q=`` przez indeks trygramowy — te same wyniki.

    Django szuka każdego słowa warunkiem ``UPPER(pole::text) LIKE '%słowo%'``
    połączonym ``OR`` po wszystkich ``search_fields``, także z tabel
    dołączonych ``LEFT JOIN``. Takiego warunku żaden indeks nie obsłuży, więc
    każde wyszukiwanie czytało całą tabelę — dwa razy (lista i licznik).

    Tu każde słowo zamieniamy na ``pk IN (… UNION …)``, gdzie każda gałąź
    czyta jedną tabelę:

    * pola tej tabeli — przez indeks trygramowy na sklejeniu kolumn
      (:data:`KOLUMNY_INDEKSU_TRYGRAMOWEGO`), z dokładnymi warunkami Django
      sprawdzanymi na znalezionych wierszach;
    * pola przez klucz obcy (``zrodlo__nazwa``) —
      ``zrodlo_id IN (SELECT id FROM bpp_zrodlo WHERE …)``;
    * pola przez relacje wiele-do-wielu (``slowa_kluczowe__name``) —
      osobne złączenie w podzapytaniu.

    Zbiór rekordów jest identyczny jak w Django (słowa łączone ``AND``,
    pola ``OR``), kolejność wyznacza dalej lista admina, duplikatów nie ma.
    Pola z prefiksem (``^``, ``=``, ``@``) albo jawnym lookupem obsługuje
    zwykła ścieżka Django.

    Mixin stoi w MRO PO ``WyszukiwaniePomijaPolaLiczboweMixin`` — korzysta
    z ``get_search_fields`` po odrzuceniu pól liczbowych.
    """

    def get_search_results(self, request, queryset, search_term):
        slowa = list(_slowa(search_term)) if search_term else []
        plan = _PlanWyszukiwania.utworz(
            queryset.model, [str(p) for p in self.get_search_fields(request)]
        )
        if not slowa or plan is None or not plan.obsluguje(slowa):
            return super().get_search_results(request, queryset, search_term)
        return plan.filtruj(queryset, slowa), False


class _PlanWyszukiwania:
    """Pola wyszukiwania podzielone według tego, jak je przeszukać."""

    def __init__(self, model):
        self.model = model
        #: ``[(lookup, kolumna)]`` — pola tabeli modelu.
        self.lokalne = []
        #: ``{relacja: [reszta ścieżki]}`` — przez klucz obcy.
        self.jednowartosciowe = {}
        #: ``{relacja: [reszta ścieżki]}`` — wiele-do-wielu, odwrotne.
        self.wielowartosciowe = {}

    @classmethod
    def utworz(cls, model, pola):
        """Plan dla ``search_fields`` albo ``None``, gdy ich nie obsługujemy."""
        opts = model._meta
        if not pola or opts.db_table not in KOLUMNY_INDEKSU_TRYGRAMOWEGO:
            return None
        plan = cls(model)
        for pole in pola:
            if pole[:1] in ("^", "=", "@") or _pole_z_konca_sciezki(opts, pole) is None:
                return None
            kolumna = _kolumna_lokalna(opts, pole)
            if kolumna is not None:
                plan.lokalne.append((f"{pole}__icontains", kolumna))
                continue
            relacja, reszta = pole.split(LOOKUP_SEP, 1)
            pole_relacji = opts.get_field(relacja)
            if pole_relacji.many_to_one or (
                pole_relacji.one_to_one and pole_relacji.concrete
            ):
                plan.jednowartosciowe.setdefault(relacja, []).append(reszta)
            else:
                plan.wielowartosciowe.setdefault(relacja, []).append(reszta)
        return plan

    def obsluguje(self, slowa):
        if not any(_SLOWO_DLA_TRYGRAMOW.search(s) for s in slowa):
            # Żadne słowo nie zawęzi indeksu (np. „a”, „19”, „%”): i tak
            # trzeba przeczytać całą tabelę — zwykła ścieżka robi to raz.
            return False
        # Django szuka wszystkich słów w JEDNYM ``filter()``, więc słowa
        # trafiające w dwie relacje wiele-do-wielu muszą pasować do tego
        # samego wiersza iloczynu złączeń. Tego nie odtwarzamy.
        return len(slowa) == 1 or len(self.wielowartosciowe) <= 1

    def galezie_bez_wielowartosciowych(self, slowo):
        galezie = []
        if self.lokalne:
            galezie.append(_galaz_lokalna(self.model, self.lokalne, slowo))
        for relacja, reszty in self.jednowartosciowe.items():
            galezie.append(_galaz_klucza_obcego(self.model, relacja, reszty, slowo))
        return galezie

    def warunek_bez_wielowartosciowych(self, slowo):
        """Słowo w polach rekordu lub przez klucze obce — albo ``None``.

        Słowo, z którego powstają trygramy: ``pk IN (gałąź UNION gałąź…)``.
        Krótsze (np. „19” w „covid 19”): zwykłe warunki Django w miejscu —
        PostgreSQL sprawdzi je tylko na wierszach wskazanych przez pozostałe
        słowa, zamiast budować zbiór pasujących z całej tabeli.
        """
        if not self.lokalne and not self.jednowartosciowe:
            return None
        if _SLOWO_DLA_TRYGRAMOW.search(slowo):
            return models.Q(pk__in=_unia(self.galezie_bez_wielowartosciowych(slowo)))
        lookupy = [lookup for lookup, _ in self.lokalne] + [
            f"{relacja}__{r}__icontains"
            for relacja, reszty in self.jednowartosciowe.items()
            for r in reszty
        ]
        return models.Q.create(
            [(lookup, slowo) for lookup in lookupy], connector=models.Q.OR
        )

    def filtruj(self, queryset, slowa):
        if len(slowa) > 1 and self.wielowartosciowe:
            return self._filtruj_kilka_slow_z_relacja(queryset, slowa)
        # Jedno słowo albo brak relacji wiele-do-wielu.
        for slowo in slowa:
            if not self.wielowartosciowe:
                queryset = queryset.filter(self.warunek_bez_wielowartosciowych(slowo))
                continue
            # Jedno słowo (z trygramami — patrz ``obsluguje``): dokładamy
            # gałąź relacji do unii.
            galezie = self.galezie_bez_wielowartosciowych(slowo) + [
                self.model._base_manager.filter(_lub(relacja, reszty, slowo))
                .order_by()
                .values("pk")
                for relacja, reszty in self.wielowartosciowe.items()
            ]
            queryset = queryset.filter(pk__in=_unia(galezie))
        return queryset

    def _filtruj_kilka_slow_z_relacja(self, queryset, slowa):
        """Kilka słów i jedna relacja wiele-do-wielu (np. słowa kluczowe).

        Django: rekord pasuje, gdy istnieje wiersz złączenia (słowo kluczowe
        albo brak), dla którego KAŻDE słowo pasuje do pól rekordu albo do
        tego wiersza. To samo zapisujemy jako sumę dwóch zbiorów:

        * rekordy, w których każde słowo pasuje bez relacji (indeksy);
        * rekordy z co najmniej jednym wierszem relacji, sprawdzane po
          wierszach relacji jak w Django — złączenie wewnętrzne, więc
          PostgreSQL zaczyna od (małej) tabeli relacji.
        """
        ((relacja, reszty),) = self.wielowartosciowe.items()
        bez_relacji = {s: self.warunek_bez_wielowartosciowych(s) for s in slowa}
        warunki = []
        for slowo in slowa:
            warunek = _lub(relacja, reszty, slowo)
            if bez_relacji[slowo] is not None:
                warunek |= bez_relacji[slowo]
            warunki.append(warunek)
        z_wierszem_relacji = (
            self.model._base_manager.filter(
                models.Q(**{f"{relacja}__isnull": False}), *warunki
            )
            .order_by()
            .values("pk")
        )
        if any(w is None for w in bez_relacji.values()):
            return queryset.filter(pk__in=z_wierszem_relacji)
        # Jedno ``pk IN (… UNION …)`` zamiast ``OR`` dwóch ``IN`` — przy
        # ``OR`` PostgreSQL czytał całą tabelę.
        wszystkie_bez_relacji = (
            self.model._base_manager.filter(*bez_relacji.values())
            .order_by()
            .values("pk")
        )
        return queryset.filter(pk__in=wszystkie_bez_relacji.union(z_wierszem_relacji))


def _lub(relacja, reszty, slowo):
    return models.Q.create(
        [(f"{relacja}__{r}__icontains", slowo) for r in reszty],
        connector=models.Q.OR,
    )


def _unia(galezie):
    return galezie[0].union(*galezie[1:]) if len(galezie) > 1 else galezie[0]


def _galaz_klucza_obcego(model, relacja, reszty, slowo):
    """``fk_id IN (SELECT id FROM tabela_docelowa WHERE …)``."""
    pole = model._meta.get_field(relacja)
    docelowy = pole.related_model
    lokalne = [(f"{r}__icontains", _kolumna_lokalna(docelowy._meta, r)) for r in reszty]
    if all(k is not None for _, k in lokalne):
        pasujace = _galaz_lokalna(docelowy, lokalne, slowo, pole.target_field.name)
    else:
        pasujace = (
            docelowy._base_manager.filter(
                models.Q.create(
                    [(f"{r}__icontains", slowo) for r in reszty],
                    connector=models.Q.OR,
                )
            )
            .order_by()
            .values(pole.target_field.name)
        )
    return (
        model._base_manager.filter(**{f"{relacja}__in": pasujace})
        .order_by()
        .values("pk")
    )
