"""Motyw 'miks' — wszystkie motywy fabularne naraz (największa różnorodność).

Pule imion, nazwisk, tytułów, czasopism, wydawców i jednostek to suma pul
wszystkich motywów fabularnych (bez powtórek, w kolejności motywów). Motyw
„realistyczny” celowo pominięty — prawdziwe nazwiska obok fikcyjnych
wyglądałyby dziwnie.
"""

from __future__ import annotations

from bpp.demo_data.themes.alicja import ALICJA
from bpp.demo_data.themes.andersen import ANDERSEN
from bpp.demo_data.themes.base import ZRODLO_PREFIKSY_MNOGIE, Theme
from bpp.demo_data.themes.dostojewski import DOSTOJEWSKI
from bpp.demo_data.themes.fredro import FREDRO
from bpp.demo_data.themes.guliwer import GULIWER
from bpp.demo_data.themes.lalka import LALKA
from bpp.demo_data.themes.legendy import LEGENDY
from bpp.demo_data.themes.mitologia import MITOLOGIA
from bpp.demo_data.themes.pan_tadeusz import PAN_TADEUSZ
from bpp.demo_data.themes.trylogia import TRYLOGIA
from bpp.demo_data.themes.verne import VERNE

SKLADNIKI: tuple[Theme, ...] = (
    MITOLOGIA,
    TRYLOGIA,
    LALKA,
    PAN_TADEUSZ,
    ANDERSEN,
    DOSTOJEWSKI,
    GULIWER,
    VERNE,
    FREDRO,
    LEGENDY,
    ALICJA,
)


def _suma(pole: str) -> tuple:
    """Pula ``pole`` ze wszystkich składników, bez powtórek, z zachowaniem
    kolejności."""
    return tuple(dict.fromkeys(x for t in SKLADNIKI for x in getattr(t, pole)))


MIKS = Theme(
    key="miks",
    label="Miks wszystkich motywów",
    uczelnia_nazwy=(
        "Uniwersytet Wszystkich Światów",
        "Międzyświatowa Akademia Nauk Stosowanych",
    ),
    uczelnia_skrot="UWŚ",
    wydzial_dziedziny=_suma("wydzial_dziedziny"),
    jednostka_dziedziny=_suma("jednostka_dziedziny"),
    autor_imiona=_suma("autor_imiona"),
    imiona_zenskie=_suma("imiona_zenskie"),
    # Bez rosyjskich „-in”/„-yn”: w miksie trafiłyby też na nazwiska innych
    # motywów („Oberstein”).
    koncowki_zenskie=tuple(
        k for k in _suma("koncowki_zenskie") if k[0] not in ("in", "yn")
    ),
    autor_nazwiska=_suma("autor_nazwiska"),
    zrodlo_prefiksy=ZRODLO_PREFIKSY_MNOGIE,
    zrodlo_human=_suma("zrodlo_human"),
    wydawcy=_suma("wydawcy"),
    tytul_topics=_suma("tytul_topics"),
    tytul_subjects=_suma("tytul_subjects"),
    tytul_contexts=_suma("tytul_contexts"),
    streszczenie_templates=_suma("streszczenie_templates"),
    autorzy_obowiazkowi=_suma("autorzy_obowiazkowi"),
)
