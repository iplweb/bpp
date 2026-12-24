"""Abstrakcyjne części modelu ``Uczelnia`` (``bpp/models/uczelnia.py``).

KOLEJNOŚĆ IMPORTÓW MA ZNACZENIE. Django układa pola modelu wg kolejności ich
utworzenia (``creation_counter``), czyli tu: wg kolejności wczytania modułów.
Dlatego każdy moduł zawiera ciągły fragment dawnej listy pól, a importy nie są
alfabetyczne. Pilnuje tego ``test_uczelnia_kolejnosc_pol.py``.

Nie importuj stąd ``Uczelnia`` ani modeli od niej zależnych na poziomie modułu
— ten pakiet wczytuje się przed nimi.
"""

# isort: off
from .domena import UczelniaDomenaMixin
from .wyglad import KSZTALTY_LOGO, UczelniaWygladMixin
from .struktura import UczelniaStrukturaMixin
from .prezentacja import (
    TypZnaczkaAltmetric,
    UczelniaPrezentacjaMixin,
    WygladPlumX,
)
from .integracje import GrupaApiV1, UczelniaIntegracjeMixin
# isort: on

__all__ = [
    "KSZTALTY_LOGO",
    "GrupaApiV1",
    "TypZnaczkaAltmetric",
    "UczelniaDomenaMixin",
    "UczelniaIntegracjeMixin",
    "UczelniaPrezentacjaMixin",
    "UczelniaStrukturaMixin",
    "UczelniaWygladMixin",
    "WygladPlumX",
]
