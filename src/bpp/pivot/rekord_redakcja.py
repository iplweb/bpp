"""Rejestr pivota rekordów dla redakcji: strona „szukaj zapytaniem”, jej
eksport, wyszukiwanie AI i wyszukiwanie precyzyjne zalogowanego redaktora.

To `bpp.pivot.rekord` plus podziały z nazwiskami pracowników redakcji.
Osobny moduł, bo tamten rejestr widać bez logowania.
"""

from bpp.kto_zmienil import SLADY
from bpp.pivot import rekord
from bpp.pivot.core import PivotDimension
from bpp.pivot.rekord import METRICS, zbuduj  # noqa: F401

DIMENSIONS: dict[str, PivotDimension] = {
    **rekord.DIMENSIONS,
    **{
        slad.klucz: PivotDimension(
            slad.klucz,
            slad.etykieta,
            slad.klucz,
            allow_column=False,
            label_kind="fk",
            fk_model="bpp.BppUser",
            annotation=slad.uzytkownik(),
        )
        for slad in SLADY
    },
}


def parse_params(GET):
    return rekord.parse_pivot_params(GET, DIMENSIONS)
