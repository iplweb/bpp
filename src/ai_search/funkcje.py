"""Gotowe strony BPP, które wyszukiwanie „własnymi słowami” umie otworzyć.

Model wybiera funkcję z zamkniętej listy (``FUNKCJE``) i podaje parametry.
Nie podaje adresów ani kluczy z bazy i niczego nie liczy: parametry sprawdza
i zamienia na adres BPP. Nieznana funkcja albo parametr nie przechodzi
walidacji pydantic (``extra="forbid"``).

Nowa funkcja = klasa parametrów, funkcja budująca adres i wpis w ``FUNKCJE``;
prompt, format odpowiedzi modelu, widok i dziennik biorą resztę z rejestru.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, get_args
from urllib.parse import urlencode

from django.db import OperationalError
from django.db.models import Count, Q, Sum
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import number_format
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from pydantic import BaseModel, ConfigDict

from bpp import const
from bpp.models import Jednostka, Rekord, Uczelnia
from bpp.models.uczelnia import do_roku_default
from bpp.pivot import core as pivot_core
from bpp.pivot import rekord_redakcja as pivot
from bpp.util.statement_timeout import statement_timeout
from bpp.util.uczelnia_scope import scope_jednostki_do_uczelni
from bpp.views.zapytanie import MODEL_REKORD, wykonaj_zapytanie
from ranking_autorow.views import RankingAutorow

PIERWSZY_ROK = 1900
#: Tyle wartości punktów naraz liczy podsumowanie („za 100, 140 i 200”).
MAKS_PROGOW = 8
#: Limit czasu podsumowania: jedno zapytanie do bazy.
LIMIT_PODSUMOWANIA_MS = 8000
#: Dłuższej listy jednostek nie da się sensownie przejrzeć.
MAKS_WYBOR = 20


def wszystkie_pola_wymagane(schemat: dict) -> None:
    """Ścisły JSON schema (``strict``) wymaga wszystkich pól w ``required``
    i nie zna ``default``. W Pythonie pola zostają opcjonalne."""
    for pole in schemat["properties"].values():
        pole.pop("default", None)
    schemat["required"] = list(schemat["properties"])


class Parametry(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra=wszystkie_pola_wymagane)
    nazwa: str

    def zapytanie(self) -> tuple[str, str] | None:
        """(model danych, zapytanie DjangoQL) napisane przez model językowy.
        Tłumacz sprawdza je tak samo jak zwykłe zapytanie, z poprawkami."""
        return None


class ParametryRankinguAutorow(Parametry):
    nazwa: Literal["ranking_autorow"]
    od_roku: int | None = None
    do_roku: int | None = None
    jednostka: str | None = None
    wedlug: Literal["punkty", "impact_factor", "cytowania"] | None = None


#: Punktacji wewnętrznej uczelnie nie używają, a modele myliły ją z punktami.
METRYKI = [m for m in pivot.METRICS if m != "punktacja_wewnetrzna"]
KOLUMNY = [k for k, wymiar in pivot.DIMENSIONS.items() if wymiar.allow_column]


class ParametryZestawienia(Parametry):
    nazwa: Literal["zestawienie"]
    wiersze: Literal[tuple(pivot.DIMENSIONS)]
    kolumny: Literal[tuple(KOLUMNY)] | None = None
    licz: Literal[tuple(METRYKI)] = "liczba"
    warunek: str | None = None

    def zapytanie(self):
        # Strona wyników wymaga niepustego zapytania; to znaczy „wszystko”.
        return "rekord", (self.warunek or "").strip() or "rok > 0"


class ParametryPodsumowania(Parametry):
    nazwa: Literal["podsumowanie"]
    warunek: str | None = None
    #: Wartości punktów, dla których policzyć prace osobno.
    punkty: list[int] | None = None

    def zapytanie(self):
        return MODEL_REKORD, (self.warunek or "").strip() or "rok > 0"


@dataclass
class Cel:
    """Dokąd odesłać użytkownika: adres, wybór kilku adresów, gotowe liczby
    albo błąd."""

    #: Co otwieramy i z jakimi parametrami — całe zdanie dla użytkownika.
    opis: str = ""
    adres: str = ""
    #: Pary (nazwa, adres), gdy pytanie pasuje do kilku jednostek.
    wybor: list = field(default_factory=list)
    #: Pary (nazwa, wartość) policzone przez BPP: odpowiedź bez otwierania strony.
    liczby: list = field(default_factory=list)
    #: Pary (nazwa, adres) stron, na których widać prace stojące za liczbami.
    linki: list = field(default_factory=list)
    #: Zapytanie, którym wybrano prace do ``liczby``.
    warunek: str = ""
    blad: str = ""


@dataclass(frozen=True)
class Funkcja:
    parametry: type[Parametry]
    tytul: str
    #: Jedno–dwa zdania dla modelu.
    opis: str
    #: Pary (pytanie, parametry) do promptu.
    przyklady: tuple
    #: ``Uczelnia.pokazuj_<atrybut>`` — to samo ustawienie, co na stronie.
    #: Puste: stronę widzi każdy, kto może pytać AI.
    uprawnienie: str
    otworz: Callable

    @property
    def nazwa(self) -> str:
        return get_args(self.parametry.model_fields["nazwa"].annotation)[0]


def _lata(parametry, request) -> tuple[int, int]:
    """Bez lat: domyślne z formularza. „Od X” sięga do dziś, „do X” zaczyna
    się od najstarszej pracy w bazie."""
    od, do = parametry.od_roku, parametry.do_roku
    if od is None and do is None:
        od = do = do_roku_default(request=request)
    elif do is None:
        do = max(od, timezone.localdate().year)
    elif od is None:
        od = Rekord.objects.order_by("rok").values_list("rok", flat=True).first()
        od = min(od or do, do)
    return od, do


def _pasujace(jednostki, nazwa: str) -> list:
    """Jednostki o podanej nazwie: dokładnie taka, potem zawierająca ją,
    a na końcu zawierająca rdzenie wszystkich słów (inny przypadek)."""
    rdzenie = jednostki
    for slowo in nazwa.split():
        rdzenie = rdzenie.filter(nazwa__icontains=slowo[: max(4, len(slowo) - 2)])
    for proba in (
        jednostki.filter(nazwa__iexact=nazwa),
        jednostki.filter(skrot__iexact=nazwa),
        jednostki.filter(nazwa__icontains=nazwa),
        rdzenie,
    ):
        if znalezione := list(proba.order_by("nazwa")[: MAKS_WYBOR + 1]):
            return znalezione
    return []


def _jednostki_rankingu(uczelnia) -> list[tuple]:
    """Pary (parametr adresu, jednostki do wyboru) — jak w formularzu rankingu:
    gdy uczelnia używa wydziałów, korzenie drzewa to wydziały."""
    widok = RankingAutorow()
    zwykle = widok.get_dostepne_jednostki().filter(aktualna=True)
    zestawy = [("jednostka", zwykle)]
    if uczelnia is not None and uczelnia.uzywaj_wydzialow:
        zestawy = [
            ("wydzial", widok.get_dostepne_wydzialy()),
            ("jednostka", zwykle.filter(parent__isnull=False)),
        ]
    return [(p, scope_jednostki_do_uczelni(qs, uczelnia)) for p, qs in zestawy]


KOLUMNY_RANKINGU = {
    "punkty": ("punkty_kbn_sum", gettext_lazy("suma punktów MNiSW")),
    "impact_factor": ("impact_factor_sum", gettext_lazy("suma Impact Factor")),
    "cytowania": ("liczba_cytowan_sum", gettext_lazy("liczba cytowań")),
}


def otworz_ranking_autorow(request, parametry: ParametryRankinguAutorow) -> Cel:
    od, do = _lata(parametry, request)
    ostatni = timezone.localdate().year + 1
    if not PIERWSZY_ROK <= od <= do <= ostatni:
        return Cel(
            blad=_(
                "Nie mogę otworzyć rankingu autorów za lata %(od)s–%(do)s. Podaj "
                "lata od %(pierwszy)s do %(ostatni)s, wcześniejszy rok jako pierwszy."
            )
            % {"od": od, "do": do, "pierwszy": PIERWSZY_ROK, "ostatni": ostatni}
        )

    uczelnia = Uczelnia.objects.get_for_request(request)
    kolumna, wedlug = KOLUMNY_RANKINGU[parametry.wedlug or "punkty"]
    stale = {
        "sort": f"-{kolumna}",
        "rozbij_na_jednostki": bool(
            uczelnia is not None and uczelnia.ranking_autorow_rozbij_domyslnie
        ),
        "tylko_afiliowane": False,
        "bez_nieaktualnych": True,
    }

    def adres(**filtr):
        sciezka = reverse("bpp:ranking-autorow", args=(od, do))
        return f"{sciezka}?{urlencode({**filtr, **stale})}"

    opis = _("Ranking autorów. Kolejność: %(wedlug)s. Lata: %(lata)s.") % {
        "wedlug": wedlug,
        "lata": od if od == do else f"{od}–{do}",
    }
    nazwa = " ".join((parametry.jednostka or "").split())
    if not nazwa:
        return Cel(opis=opis, adres=adres())

    # Wszystkie zestawy razem, żeby dokładna nazwa jednostki wygrała
    # z wydziałem, który tylko ją zawiera.
    zestawy = _jednostki_rankingu(uczelnia)
    parametr_dla = {
        pk: p for p, qs in zestawy for pk in qs.values_list("pk", flat=True)
    }
    znalezione = _pasujace(Jednostka.objects.filter(pk__in=parametr_dla), nazwa)
    if not znalezione:
        return Cel(
            blad=_(
                "W rankingu autorów nie ma jednostki pasującej do „%(nazwa)s”. "
                "Sprawdź nazwę i zapytaj jeszcze raz."
            )
            % {"nazwa": nazwa}
        )
    if len(znalezione) > MAKS_WYBOR:
        return Cel(
            blad=_(
                "Do nazwy „%(nazwa)s” pasuje zbyt wiele jednostek. "
                "Podaj dokładniejszą nazwę."
            )
            % {"nazwa": nazwa}
        )
    wybor = [
        (str(j.nazwa_wyswietlana), adres(**{parametr_dla[j.pk]: j.pk}))
        for j in znalezione
    ]
    if len(wybor) > 1:
        return Cel(opis=opis, wybor=wybor)
    [(jednostka, url)] = wybor
    opis += " " + _("Jednostka: %(nazwa)s.") % {"nazwa": jednostka}
    return Cel(opis=opis, adres=url)


def otworz_zestawienie(request, parametry: ParametryZestawienia) -> Cel:
    model_danych, zapytanie = parametry.zapytanie()
    wiersze = pivot.DIMENSIONS[parametry.wiersze]
    kolumny = pivot.DIMENSIONS.get(parametry.kolumny)
    if kolumny is wiersze:
        kolumny = None
    adres = {
        "model": model_danych,
        "query": zapytanie,
        "postac": "pivot",
        "pivot_row": wiersze.key,
        "pivot_col": kolumny.key if kolumny else "",
        "pivot_val": parametry.licz,
    }
    if wiersze.key not in pivot_core.WYMIARY_MALEJACE:
        # „Który wydział ma najwięcej”: największe liczby na górze.
        adres["pivot_sort"] = pivot_core.SORT_SUMA
    opis = _("Tabela krzyżowa. W wierszach: %(wiersze)s.") % {"wiersze": wiersze.label}
    if kolumny:
        opis += " " + _("W kolumnach: %(kolumny)s.") % {"kolumny": kolumny.label}
    opis += " " + _("W komórkach: %(licz)s.") % {
        "licz": pivot.METRICS[parametry.licz].label
    }
    return Cel(opis=opis, adres=f"{reverse('bpp:zapytanie')}?{urlencode(adres)}")


def _liczba(wartosc, miejsca=0) -> str:
    return number_format(
        wartosc or 0, decimal_pos=miejsca, use_l10n=True, force_grouping=True
    )


def otworz_podsumowanie(request, parametry: ParametryPodsumowania) -> Cel:
    """Liczy wszystko jednym zapytaniem do bazy, na unikalnych pracach."""
    __, warunek = parametry.zapytanie()
    uczelnia = Uczelnia.objects.get_for_request(request)
    wynik = wykonaj_zapytanie(MODEL_REKORD, warunek, uczelnia)
    if wynik.queryset is None:
        # Sprawdzone chwilę wcześniej przez translator.
        return Cel(blad=_("Nie udało się wykonać zapytania: %s") % wynik.error)
    progi = list(dict.fromkeys(p for p in parametry.punkty or [] if p > 0))
    progi = sorted(progi)[:MAKS_PROGOW]
    ogolny = "charakter_formalny__charakter_ogolny"
    miary = {
        "prace": Count("id"),
        "z_if": Count("id", filter=Q(impact_factor__gt=0)),
        "suma_if": Sum("impact_factor"),
        "suma_punktow": Sum("punkty_kbn"),
        "cytowania": Sum("liczba_cytowan"),
        "artykuly": Count("id", filter=Q(**{ogolny: const.CHARAKTER_OGOLNY_ARTYKUL})),
        "ksiazki": Count("id", filter=Q(**{ogolny: const.CHARAKTER_OGOLNY_KSIAZKA})),
        "rozdzialy": Count("id", filter=Q(**{ogolny: const.CHARAKTER_OGOLNY_ROZDZIAL})),
    } | {f"pkt_{p}": Count("id", filter=Q(punkty_kbn=p)) for p in progi}
    # Filtr po autorach powtarza pracę raz na autora; liczymy po numerach prac.
    prace = Rekord.objects.filter(pk__in=wynik.queryset.order_by().values("pk"))
    try:
        with statement_timeout(LIMIT_PODSUMOWANIA_MS):
            w = prace.aggregate(**miary)
    except OperationalError:
        return Cel(
            blad=_(
                "Policzenie podsumowania trwa zbyt długo. Zawęź pytanie, "
                "np. do krótszego zakresu lat."
            )
        )
    liczby = [
        (_("Liczba prac"), _liczba(w["prace"])),
        (_("Suma punktów MNiSW"), _liczba(w["suma_punktow"], 2)),
        (_("Prace z Impact Factor"), _liczba(w["z_if"])),
        (_("Suma Impact Factor"), _liczba(w["suma_if"], 3)),
        (_("Suma cytowań"), _liczba(w["cytowania"])),
        (_("Artykuły"), _liczba(w["artykuly"])),
        (_("Książki i monografie"), _liczba(w["ksiazki"])),
        (_("Rozdziały"), _liczba(w["rozdzialy"])),
    ] + [
        (_("Prace za %(punkty)s pkt") % {"punkty": p}, _liczba(w[f"pkt_{p}"]))
        for p in progi
    ]

    def adres(**dodatki):
        dane = {"model": MODEL_REKORD, "query": warunek, **dodatki}
        return f"{reverse('bpp:zapytanie')}?{urlencode(dane)}"

    return Cel(
        opis=_(
            "Podsumowanie prac spełniających warunek. Każda praca jest liczona "
            "raz, także gdy ma kilku autorów z tej samej jednostki."
        ),
        liczby=liczby,
        linki=[
            (_("Pokaż te prace"), adres(postac="list")),
            (
                _("Rodzaje prac i punkty w tabeli krzyżowej"),
                adres(
                    postac="pivot",
                    pivot_row="charakter_formalny",
                    pivot_col="koszyk_pk",
                    pivot_val="liczba",
                ),
            ),
        ],
        warunek=warunek,
    )


FUNKCJE = {
    f.nazwa: f
    for f in [
        Funkcja(
            parametry=ParametryRankinguAutorow,
            tytul=gettext_lazy("Ranking autorów"),
            opis=(
                "autorzy ułożeni według sumy z ich prac: `wedlug` = punkty "
                "(domyślnie, także dla „najlepsi autorzy”), impact_factor albo "
                "cytowania. `jednostka` = nazwa w mianowniku, bez literówek. "
                "To nie jest lista prac: „najlepsze prace” obsłuż jak dotąd."
            ),
            przyklady=(
                ("kto z naszych naukowców jest najlepszy", {}),
                (
                    "kto z zakladu biochemi ma najwiecej cytowan od 2021 do 2023",
                    {
                        "od_roku": 2021,
                        "do_roku": 2023,
                        "jednostka": "Zakład Biochemii",
                        "wedlug": "cytowania",
                    },
                ),
            ),
            uprawnienie="ranking_autorow",
            otworz=otworz_ranking_autorow,
        ),
        Funkcja(
            parametry=ParametryZestawienia,
            tytul=gettext_lazy("Tabela krzyżowa"),
            opis=(
                "tabela „ile” (prac, punktów, cytowań) w podziale na grupy: "
                f"`wiersze` ({', '.join(pivot.DIMENSIONS)}) i ewentualnie "
                f"`kolumny` ({', '.join(KOLUMNY)}). zrodlo to "
                "czasopismo, a utworzyl i ostatnio_zmienil: osoba, która dodała rekord do "
                "bazy lub ostatnio go zmieniła, czyli nie autor pracy. `licz` = liczba (prac), "
                "punkty_kbn, impact_factor, liczba_cytowan. `warunek` = zapytanie "
                "DSL zawsze o model rekord (null = wszystkie prace); tu wpisz lata "
                "i każdy inny warunek. Suma punktów, IF lub cytowań bez podziału: "
                "wiersze=rok. Samo „ile prac” bez podziału to zwykłe zapytanie. "
                "Najlepsi autorzy z warunkiem, którego nie zna ranking_autorow: "
                "wiersze=autor."
            ),
            przyklady=(
                (
                    "ile artykulow po angielsku mial kazdy wydzial od 2021 rok po roku",
                    {
                        "wiersze": "wydzial",
                        "kolumny": "rok",
                        "licz": "liczba",
                        "warunek": 'charakter_formalny.charakter_ogolny = "Artykuł" '
                        'and jezyk.nazwa = "angielski" and rok >= 2021',
                    },
                ),
                (
                    "najlepsi autorzy prac po niemiecku",
                    {
                        "wiersze": "autor",
                        "licz": "punkty_kbn",
                        "warunek": 'jezyk.nazwa = "niemiecki"',
                    },
                ),
            ),
            uprawnienie="",
            otworz=otworz_zestawienie,
        ),
        Funkcja(
            parametry=ParametryPodsumowania,
            tytul=gettext_lazy("Podsumowanie"),
            opis=(
                "kilka liczb naraz o jednym zbiorze prac, np. do sprawozdania "
                "jednostki. BPP samo policzy: liczbę prac, sumę punktów, liczbę "
                "prac z IF, sumę IF, sumę cytowań, liczbę artykułów, monografii "
                "i rozdziałów. `warunek` jak w zestawieniu (jednostka, lata; "
                "nazwę jednostki najpierw sprawdź w słowniku). `punkty` = "
                "wartości punktów, dla których policzyć prace osobno, inaczej "
                "null. Jedna liczba (samo „ile prac”) to zwykłe zapytanie, "
                "a podział na grupy to zestawienie."
            ),
            przyklady=(
                (
                    "do sprawozdania: prace z lat 2021-2026, ile z IF, suma IF, "
                    "suma punktów, ile za 100, 140 i 200 pkt, monografie",
                    {
                        "warunek": "rok >= 2021 and rok <= 2026",
                        "punkty": [100, 140, 200],
                    },
                ),
            ),
            uprawnienie="",
            otworz=otworz_podsumowanie,
        ),
    ]
}


def otworz(request, parametry: Parametry) -> Cel:
    """Sprawdza dostęp i zamienia wybór modelu na adres strony BPP."""
    funkcja = FUNKCJE[parametry.nazwa]
    uczelnia = Uczelnia.objects.get_for_request(request)
    if (
        funkcja.uprawnienie
        and uczelnia is not None
        and not uczelnia.sprawdz_uprawnienie(funkcja.uprawnienie, request)
    ):
        return Cel(
            blad=_(
                "Na to pytanie odpowiada strona „%(strona)s”, ale nie masz do niej "
                "dostępu. O dostęp poproś administratora BPP."
            )
            % {"strona": funkcja.tytul}
        )
    return funkcja.otworz(request, parametry)


def opis_dla_modelu() -> str:
    """Sekcja promptu; zmienia się raz na dobę, więc nie psuje cache dostawcy."""
    linie = [
        "FUNKCJE:",
        "Oprócz zapytań możesz otworzyć gotową stronę BPP. Wtedy query=null,",
        "error=null, a `funkcja` to obiekt jak w przykładach; czego nie ma",
        "w pytaniu, to null. W każdym innym przypadku funkcja=null. W razie",
        "wątpliwości wybierz zapytanie. Gdy pytanie ma warunek, na który żadna",
        "funkcja nie ma parametru, nie pomijaj go: funkcja=null i wyjaśnij w error.",
        f"Dzisiaj jest {timezone.localdate()}.",
    ]
    for funkcja in FUNKCJE.values():
        linie.append(f"- {funkcja.nazwa}: {funkcja.opis}")
        for pytanie, wartosci in funkcja.przyklady:
            obiekt = funkcja.parametry(nazwa=funkcja.nazwa, **wartosci).model_dump()
            linie.append(
                f'"{pytanie}" -> funkcja = {json.dumps(obiekt, ensure_ascii=False)}'
            )
    return "\n".join(linie)
