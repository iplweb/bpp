"""Kolejność pól ``Uczelnia`` zależy od kolejności importu mixinów."""

from bpp.models import Uczelnia
from bpp.models.uczelnia_mixins import (
    UczelniaDomenaMixin,
    UczelniaIntegracjeMixin,
    UczelniaPrezentacjaMixin,
    UczelniaStrukturaMixin,
    UczelniaWygladMixin,
)

MIXINY = [
    UczelniaDomenaMixin,
    UczelniaWygladMixin,
    UczelniaStrukturaMixin,
    UczelniaPrezentacjaMixin,
    UczelniaIntegracjeMixin,
]


def test_pola_mixinow_uczelni_ida_po_sobie():
    """Przestawienie importów w ``uczelnia_mixins/__init__.py`` (np. przez
    sortowanie alfabetyczne) zmieniłoby po cichu ``Uczelnia._meta.fields``."""
    oczekiwane = [f.name for mixin in MIXINY for f in mixin._meta.local_fields]
    nazwy = [f.name for f in Uczelnia._meta.local_fields]
    poczatek = nazwy.index(oczekiwane[0])

    assert nazwy[poczatek : poczatek + len(oczekiwane)] == oczekiwane
    # Pierwsze pole zdefiniowane wprost w klasie ``Uczelnia``.
    assert nazwy[poczatek + len(oczekiwane)] == "przydzielaj_1_slot_gdy_udzial_mniejszy"


def test_mixiny_uczelni_nie_maja_wspolnych_atrybutow():
    """Ta sama nazwa w dwóch mixinach oznaczałaby, że o zachowaniu decyduje
    kolejność klas bazowych."""
    widziane = {}
    for mixin in MIXINY:
        for nazwa in vars(mixin):
            if nazwa.startswith("__") or nazwa in ("Meta", "_meta"):
                continue
            assert nazwa not in widziane, (nazwa, mixin, widziane[nazwa])
            widziane[nazwa] = mixin


def test_slug_uczelni_szuka_zajetych_slugow_w_modelu_uczelnia():
    """Pole przyszło z klasy abstrakcyjnej, a jego menedżer musi wskazywać
    model docelowy — inaczej nie da się zapisać nowej uczelni."""
    pole = Uczelnia._meta.get_field("slug")

    assert pole.manager.pole is pole
    assert pole.manager.pole.model is Uczelnia
