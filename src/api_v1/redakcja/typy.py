"""Modele, które da się redagować przez API, i ich nazwy w adresach."""

from rest_framework.exceptions import NotFound

from bpp.models import Wydawnictwo_Ciagle, Wydawnictwo_Zwarte

#: nazwa w adresie → model. Nazwy jak prefiksy viewsetów do odczytu.
TYPY = {
    "wydawnictwo_ciagle": Wydawnictwo_Ciagle,
    "wydawnictwo_zwarte": Wydawnictwo_Zwarte,
}

#: Wyrażenie dla ``url_path`` akcji DRF — tylko znane typy.
WZORZEC_TYPU = "|".join(TYPY)


def model_typu(typ):
    try:
        return TYPY[typ]
    except KeyError as e:
        raise NotFound(
            f"Nieznany typ rekordu {typ!r}. Dozwolone: {', '.join(TYPY)}."
        ) from e


def typ_modelu(model):
    for typ, m in TYPY.items():
        if m is model:
            return typ
    raise KeyError(model)
