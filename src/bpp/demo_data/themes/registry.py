"""Rejestr motywów: klucz CLI → Theme.

BPP jest produktem komercyjnym, więc motywy fabularne powstają wyłącznie
z treści należących do domeny publicznej (test: ``test_tylko_domena_publiczna``).
"""

from __future__ import annotations

from bpp.demo_data.themes.alicja import ALICJA
from bpp.demo_data.themes.andersen import ANDERSEN
from bpp.demo_data.themes.base import Theme
from bpp.demo_data.themes.dostojewski import DOSTOJEWSKI
from bpp.demo_data.themes.fredro import FREDRO
from bpp.demo_data.themes.guliwer import GULIWER
from bpp.demo_data.themes.lalka import LALKA
from bpp.demo_data.themes.legendy import LEGENDY
from bpp.demo_data.themes.miks import MIKS
from bpp.demo_data.themes.mitologia import MITOLOGIA
from bpp.demo_data.themes.pan_tadeusz import PAN_TADEUSZ
from bpp.demo_data.themes.realistyczny import REALISTYCZNY
from bpp.demo_data.themes.trylogia import TRYLOGIA
from bpp.demo_data.themes.verne import VERNE

THEMES: dict[str, Theme] = {
    t.key: t
    for t in (
        REALISTYCZNY,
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
        MIKS,
    )
}


def get_theme(key: str) -> Theme:
    try:
        return THEMES[key]
    except KeyError:
        raise ValueError(
            f"Nieznany motyw '{key}'. Dostępne: {sorted(THEMES)}"
        ) from None


def nazwa_motywu(key: str) -> str:
    """Nazwa motywu do pokazania („Pan Tadeusz” zamiast „pan-tadeusz”).

    Motyw spoza rejestru (usunięty, zapisany w dawnym rekordzie) → sam klucz."""
    motyw = THEMES.get(key)
    return motyw.label if motyw else key
