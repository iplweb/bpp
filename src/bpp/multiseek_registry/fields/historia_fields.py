"""Pola „Utworzone przez” i „Ostatnio zmienione przez” — tylko dla redakcji."""

from multiseek.logic import (
    DIFFERENT_ALL,
    EQUALITY_OPS_NONE,
    AutocompleteQueryObject,
    UnknownOperation,
)

from bpp.kto_zmienil import OSTATNIO_ZMIENIL, UTWORZYL
from bpp.models import BppUser
from bpp.multiseek_registry.mixins import BppMultiseekVisibilityMixin
from bpp.permissions import moze_wprowadzac_dane


class _KtoQueryObject(BppMultiseekVisibilityMixin, AutocompleteQueryObject):
    slad = None
    ops = EQUALITY_OPS_NONE
    model = BppUser
    url = "bpp:redaktorzy-autocomplete"
    public = False

    def option_enabled(self, request=None):
        # Twardy warunek, ponad ustawieniami widoczności pól: ``enabled()``
        # decyduje też o usunięciu pola z cudzego lub podrobionego formularza
        # (``usun_niedostepne_pola``).
        return request is not None and moze_wprowadzac_dane(request.user)

    def real_query(self, value, operation):
        if operation not in [str(x) for x in self.ops]:
            raise UnknownOperation(operation)
        ret = self.slad.warunek(None if value is None else [value.pk])
        return ~ret if operation in [str(x) for x in DIFFERENT_ALL] else ret

    def to_djangoql(self, value, operation):
        op = "!=" if str(operation) in {str(o) for o in DIFFERENT_ALL} else "="
        osoba = self.value_from_web(value)
        if osoba is None:
            return f"{self.slad.klucz} {op} None"
        nazwa = str(osoba).replace("\\", "\\\\").replace('"', '\\"')
        return f'{self.slad.klucz} {op} "{nazwa} #{osoba.pk}"'


class UtworzonePrzezQueryObject(_KtoQueryObject):
    slad = UTWORZYL
    label = UTWORZYL.etykieta
    field_name = UTWORZYL.klucz


class OstatnioZmienionePrzezQueryObject(_KtoQueryObject):
    slad = OSTATNIO_ZMIENIL
    label = OSTATNIO_ZMIENIL.etykieta
    field_name = OSTATNIO_ZMIENIL.klucz
