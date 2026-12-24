"""Nakładki okolicznościowe: którą pokazać danego dnia i komu.

O nakładce decyduje data w chwili żądania, nie zadanie w tle — nic nie musi
jej zdejmować. Dni liczymy w strefie serwisu (``TIME_ZONE``), pierwszy
i ostatni włącznie. Naraz widać jedną: żałoba, potem „Własna”, potem święta;
z dwóch tego samego stopnia ta, która zaczęła się później.
"""

import datetime
from dataclasses import dataclass, replace

from dateutil.easter import easter
from django.core.cache import cache
from django.db import transaction
from django.utils.timezone import localdate
from django.utils.translation import get_language

ZALOBA = "zaloba"
BOZE_NARODZENIE = "boze_narodzenie"
NOWY_ROK = "nowy_rok"
WIELKANOC = "wielkanoc"
WLASNA = "wlasna"

SWIETA = (BOZE_NARODZENIE, NOWY_ROK, WIELKANOC)

_WAZNOSC = {ZALOBA: 2, WLASNA: 1}

_TTL = 3600

STRONA_GLOWNA = "/"


def _klucz_cache(uczelnia_id):
    return f"bpp:okolicznosci:v1:{uczelnia_id}"


@dataclass(frozen=True)
class Okolicznosc:
    """Nakładka gotowa do pokazania w szablonie."""

    pk: int | None
    rodzaj: str
    komunikat: str = ""
    komunikat_en: str = ""
    grafika_url: str = ""
    poczatek: datetime.date | None = None
    koniec: datetime.date | None = None
    # Strona bez koloru. Obsługa (is_staff) widzi tak tylko stronę główną:
    # na pozostałych ma narzędzia, w których czerwony przycisk coś znaczy.
    szarosci: bool = False

    @property
    def ozdoba(self):
        """Plik wbudowanej ozdoby (static). „Własna” ma ``grafika_url``, a Boże
        Narodzenie i Nowy Rok (animowane) rysują szablony ``okolicznosc_*.html``."""
        if self.rodzaj in (WLASNA, BOZE_NARODZENIE, NOWY_ROK):
            return ""
        return f"bpp/images/okolicznosci/{self.rodzaj}.svg"

    @property
    def rok(self):
        """Rok, który się zaczyna — tylko dla Nowego Roku. Okres kończy się
        zawsze w styczniu; na podglądzie (bez dat) bierzemy najbliższy."""
        if self.rodzaj != NOWY_ROK:
            return None
        koniec = self.koniec or okres(NOWY_ROK, localdate())[1]
        # Tekst, żeby szablon nie dodał separatora tysięcy.
        return str(koniec.year)

    @property
    def tekst(self):
        if get_language() == "en" and self.komunikat_en:
            return self.komunikat_en
        return self.komunikat


def okres_swiat(rodzaj, rok):
    """Domyślne dni świąt. Dla Nowego Roku ``rok`` to ten, który się zaczyna."""
    if rodzaj == BOZE_NARODZENIE:
        return datetime.date(rok, 12, 20), datetime.date(rok, 12, 27)
    if rodzaj == NOWY_ROK:
        return datetime.date(rok - 1, 12, 31), datetime.date(rok, 1, 2)
    if rodzaj == WIELKANOC:
        niedziela = easter(rok)
        return (
            niedziela - datetime.timedelta(days=3),
            niedziela + datetime.timedelta(days=1),
        )
    raise ValueError(f"To nie są święta: {rodzaj}")


def okres(rodzaj, dzis, dni_wczesniej=0, dni_dluzej=0):
    """Trwający albo najbliższy okres świąt."""
    for rok in (dzis.year - 1, dzis.year, dzis.year + 1, dzis.year + 2):
        poczatek, koniec = okres_swiat(rodzaj, rok)
        poczatek -= datetime.timedelta(days=dni_wczesniej)
        koniec += datetime.timedelta(days=dni_dluzej)
        if koniec >= dzis:
            return poczatek, koniec
    raise AssertionError("Święta są co roku")


def _wlaczone(uczelnia_id):
    """Włączone okoliczności uczelni jako zwykłe słowniki — z cache."""
    klucz = _klucz_cache(uczelnia_id)
    lista = cache.get(klucz)
    if lista is None:
        from bpp.models import OkolicznoscWygladu

        lista = [
            {
                "pk": o.pk,
                "rodzaj": o.rodzaj,
                "poczatek": o.poczatek,
                "koniec": o.koniec,
                "dni_wczesniej": o.dni_wczesniej,
                "dni_dluzej": o.dni_dluzej,
                "komunikat": o.komunikat,
                "komunikat_en": o.komunikat_en,
                "grafika_url": o.grafika.url if o.grafika else "",
            }
            for o in OkolicznoscWygladu.objects.filter(
                uczelnia_id=uczelnia_id, wlaczona=True
            )
        ]
        cache.set(klucz, lista, _TTL)
    return lista


def uniewaznij(uczelnia_id):
    """Od razu i po zatwierdzeniu transakcji: równoległe żądanie mogłoby
    w międzyczasie zapamiętać stan sprzed zapisu."""
    klucz = _klucz_cache(uczelnia_id)
    cache.delete(klucz)
    transaction.on_commit(lambda: cache.delete(klucz))


def aktywna(uczelnia, dzis=None):
    """Nakładka, którą uczelnia pokazuje danego dnia, albo ``None``."""
    if uczelnia is None:
        return None
    dzis = dzis or localdate()
    kandydaci = []
    for o in _wlaczone(uczelnia.pk):
        if o["rodzaj"] in SWIETA:
            poczatek, koniec = okres(
                o["rodzaj"], dzis, o["dni_wczesniej"], o["dni_dluzej"]
            )
        else:
            poczatek, koniec = o["poczatek"], o["koniec"]
        if poczatek <= dzis <= koniec:
            waznosc = _WAZNOSC.get(o["rodzaj"], 0)
            kandydaci.append(((waznosc, poczatek, o["pk"]), poczatek, koniec, o))
    if not kandydaci:
        return None
    _, poczatek, koniec, o = max(kandydaci, key=lambda k: k[0])
    return Okolicznosc(
        pk=o["pk"],
        rodzaj=o["rodzaj"],
        komunikat=o["komunikat"],
        komunikat_en=o["komunikat_en"],
        grafika_url=o["grafika_url"],
        poczatek=poczatek,
        koniec=koniec,
        szarosci=o["rodzaj"] == ZALOBA,
    )


def _z_podgladu(uczelnia, wartosc):
    """Nakładka z ``?podglad_okolicznosci=``: rodzaj albo ``wlasna-<id>`` —
    niezależnie od dat i od tego, czy jest włączona."""
    from bpp.models import OkolicznoscWygladu

    rodzaj, _, pk = wartosc.partition("-")
    if rodzaj not in OkolicznoscWygladu.Rodzaj.values:
        return None
    zapisane = OkolicznoscWygladu.objects.filter(uczelnia=uczelnia, rodzaj=rodzaj)
    if rodzaj == WLASNA:
        if not pk.isdecimal():
            return None
        zapisane = zapisane.filter(pk=int(pk))
    o = zapisane.first()
    if o is None:
        if rodzaj == WLASNA:
            return None
        return Okolicznosc(pk=None, rodzaj=rodzaj, szarosci=rodzaj == ZALOBA)
    return Okolicznosc(
        pk=o.pk,
        rodzaj=rodzaj,
        komunikat=o.komunikat,
        komunikat_en=o.komunikat_en,
        grafika_url=o.grafika.url if o.grafika else "",
        szarosci=rodzaj == ZALOBA,
    )


def dla_zadania(request, uczelnia, podglad_motywu=False):
    """Nakładka dla tego żądania. ``podglad_motywu`` — ustalone już przez
    procesor kontekstu, że to podgląd konfiguratora i osoba ma do niego
    prawo; tylko wtedy działa ``?podglad_okolicznosci=``."""
    if request is None or uczelnia is None:
        return None
    if podglad_motywu and request.GET.get("podglad_okolicznosci"):
        okolicznosc = _z_podgladu(uczelnia, request.GET["podglad_okolicznosci"])
    else:
        okolicznosc = aktywna(uczelnia)
    if okolicznosc is None:
        return None
    obsluga = getattr(getattr(request, "user", None), "is_staff", False)
    if okolicznosc.szarosci and obsluga and request.path != STRONA_GLOWNA:
        okolicznosc = replace(okolicznosc, szarosci=False)
    return okolicznosc


def do_klucza_cache(request):
    """Składnik klucza cache'a stron publicznych: strona z nakładką i bez niej
    to dwie różne strony, a zmiana następuje o północy, bez żadnego zapisu."""
    okolicznosc = aktywna(getattr(request, "_uczelnia", None))
    return str(okolicznosc.pk) if okolicznosc else ""
