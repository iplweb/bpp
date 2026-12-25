"""Tabele krzyżowe (pivot) — generyczny silnik + rejestry per model."""

from .core import (  # noqa: F401
    BRAK,
    DOZWOLONE_NA_STRONIE,
    PIVOT_MAX_CELLS,
    PIVOT_MAX_PAIRS,
    PivotDimension,
    PivotMetric,
    PivotResult,
    PivotTooLargeError,
    PivotWidok,
    parse_widok,
    zbuduj_pivot,
)


def wybierz_rejestr_pivota(model_key):
    """Rejestr pivota dla modelu przeszukiwanego na stronie zapytania.

    Oba rejestry (`bpp.pivot.rekord_redakcja`, `bpp.pivot.autor`) wystawiają ten sam
    interfejs: `DIMENSIONS`, `METRICS`, `parse_params(GET)`,
    `zbuduj(base_qs, row, col, metric)` — widok (`ZapytanieView._pivot_context`)
    i eksport (`ZapytanieExportView._eksport_pivota`) wołają ten helper
    zamiast trzymać dwie kopie tego samego `if`-a.
    """
    if model_key == "autor":
        from . import autor

        return autor
    from . import rekord_redakcja

    return rekord_redakcja


def rejestr_multiseeka(user):
    """Rejestr pivota w wyszukiwaniu precyzyjnym: podziały z nazwiskami
    pracowników widzi tylko redakcja."""
    from bpp.permissions import moze_wprowadzac_dane

    from . import rekord, rekord_redakcja

    return rekord_redakcja if moze_wprowadzac_dane(user) else rekord
