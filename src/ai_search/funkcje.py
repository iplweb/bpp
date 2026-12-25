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

from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from pydantic import BaseModel, ConfigDict

from bpp.models import Jednostka, Rekord, Uczelnia
from bpp.models.uczelnia import do_roku_default
from bpp.util.uczelnia_scope import scope_jednostki_do_uczelni
from ranking_autorow.views import RankingAutorow

PIERWSZY_ROK = 1900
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


class ParametryRankinguAutorow(Parametry):
    nazwa: Literal["ranking_autorow"]
    od_roku: int | None = None
    do_roku: int | None = None
    jednostka: str | None = None
    wedlug: Literal["punkty", "impact_factor", "cytowania"] | None = None


@dataclass
class Cel:
    """Dokąd odesłać użytkownika: adres, wybór kilku adresów albo błąd."""

    #: Co otwieramy i z jakimi parametrami — całe zdanie dla użytkownika.
    opis: str = ""
    adres: str = ""
    #: Pary (nazwa, adres), gdy pytanie pasuje do kilku jednostek.
    wybor: list = field(default_factory=list)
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
    ]
}


def otworz(request, parametry: Parametry) -> Cel:
    """Sprawdza dostęp i zamienia wybór modelu na adres strony BPP."""
    funkcja = FUNKCJE[parametry.nazwa]
    uczelnia = Uczelnia.objects.get_for_request(request)
    if uczelnia is not None and not uczelnia.sprawdz_uprawnienie(
        funkcja.uprawnienie, request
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
        "wątpliwości wybierz zapytanie. Gdy pytanie ma warunek, na który funkcja",
        "nie ma parametru, nie pomijaj go: zwróć funkcja=null i wyjaśnij w error.",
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
