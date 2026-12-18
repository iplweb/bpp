"""Numeric and scoring query objects."""

from django.conf import settings
from django.utils.translation import gettext_lazy as _
from multiseek.logic import (
    EQUALITY_OPS_MALE,
    VALUE_LIST,
    QueryObject,
    RangeQueryObject,
)

from bpp.models import Jezyk, Uczelnia
from bpp.multiseek_registry.mixins import BppMultiseekVisibilityMixin

from .factories import (
    SafeDecimalQueryObject,
    create_decimal_query_object,
    create_integer_query_object,
    obiekt_slownika,
)


class ZakresLatQueryObject(BppMultiseekVisibilityMixin, RangeQueryObject):
    label = _("Zakres lat")
    field_name = "rok"
    bpp_multiseek_visibility_field_name = "zakres_lat"


class JezykQueryObject(BppMultiseekVisibilityMixin, QueryObject):
    label = _("Język")
    type = VALUE_LIST
    ops = EQUALITY_OPS_MALE
    values = Jezyk.objects.filter(widoczny=True)
    field_name = "jezyk"
    djangoql_value_field = "nazwa"

    def value_from_web(self, value):
        return obiekt_slownika(Jezyk.objects.all(), value)

    def value_to_web(self, value):
        obj = obiekt_slownika(Jezyk.objects.all(), value)
        return value if obj is None else str(obj)


# Simple integer/decimal query objects created with factory functions
RokQueryObject = create_integer_query_object(_("Rok"), "rok")
ImpactQueryObject = create_decimal_query_object(_("Impact factor"), "impact_factor")
LiczbaCytowanQueryObject = create_integer_query_object(
    _("Liczba cytowań"), "liczba_cytowan"
)
LiczbaAutorowQueryObject = create_integer_query_object(
    _("Liczba autorów"), "liczba_autorow"
)


class PunktacjaWewnetrznaEnabledMixin:
    def option_enabled(self, request):
        return settings.UZYWAJ_PUNKTACJI_WEWNETRZNEJ


class PunktacjaWewnetrznaQueryObject(
    BppMultiseekVisibilityMixin, PunktacjaWewnetrznaEnabledMixin, SafeDecimalQueryObject
):
    label = _("Punktacja wewnętrzna")
    field_name = "punktacja_wewnetrzna"


# More simple decimal query objects created with factory functions
PunktacjaSNIP = create_decimal_query_object(_("Punktacja SNIP"), "punktacja_snip")
PunktyKBNQueryObject = create_decimal_query_object(_("Punkty MNiSW"), "punkty_kbn")


class IndexCopernicusQueryObject(BppMultiseekVisibilityMixin, SafeDecimalQueryObject):
    label = _("Index Copernicus")
    field_name = "index_copernicus"

    def option_enabled(self, request=None):
        # Multi-hosted: odczyt ustawienia widoczności pola dla uczelni Z
        # REQUESTU (host). ``get_for_request`` sam degraduje przy braku
        # requestu/dopasowania domeny do JEDYNEJ w systemie (single → jej
        # ustawienie; 0/>1 → None → pole widoczne, default True). NIE ma
        # „uczelni domyślnej" i nie zgadujemy pierwszej-z-brzegu.
        uczelnia = Uczelnia.objects.get_for_request(request)
        if uczelnia is not None:
            return uczelnia.pokazuj_index_copernicus
        return True


LiczbaZnakowWydawniczychQueryObject = create_integer_query_object(
    _("Liczba znaków wydawniczych"), "liczba_znakow_wydawniczych"
)
