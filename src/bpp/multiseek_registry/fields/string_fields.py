"""String-based query objects for text searching."""

from django.contrib.postgres.search import SearchQuery
from django.db.models import Q
from django.db.models.expressions import F
from django.utils.translation import gettext_lazy as _
from multiseek import logic
from multiseek.logic import (
    DIFFERENT_ALL,
    DIFFERENT_NONE,
    EQUAL_NONE,
    EQUALITY_OPS_MALE,
    EQUALITY_OPS_NONE,
    AutocompleteQueryObject,
    StringQueryObject,
    UnknownOperation,
)

from bpp.models import Wydawca, Zrodlo
from bpp.multiseek_registry.mixins import BppMultiseekVisibilityMixin

from .factories import create_string_query_object


class TytulPracyQueryObject(BppMultiseekVisibilityMixin, StringQueryObject):
    label = _("Tytuł pracy")
    field_name = "tytul_oryginalny"

    def real_query(self, value, operation):
        ret = super(StringQueryObject, self).real_query(
            value, operation, validate_operation=False
        )

        if ret is not None:
            return ret

        elif operation in [logic.CONTAINS, logic.NOT_CONTAINS]:
            if not value:
                return Q(pk=F("pk"))

            query = None

            if operation == logic.CONTAINS:
                value = [x.strip() for x in value.split(" ") if x.strip()]
                for elem in value:
                    elem = SearchQuery(elem, config="bpp_nazwy_wlasne")
                    if query is None:
                        query = elem
                        continue
                    query &= elem

            else:
                # Jeżeli "nie zawiera", to nie tokenizuj spacjami
                query = ~SearchQuery(value, config="bpp_nazwy_wlasne")

            ret = Q(search_index=query)

        elif operation in [logic.STARTS_WITH, logic.NOT_STARTS_WITH]:
            ret = Q(**{self.field_name + "__istartswith": value})

            if operation in [logic.NOT_STARTS_WITH]:
                ret = ~ret
        else:
            raise UnknownOperation(operation)

        return ret


# Simple string query objects created with factory function
AdnotacjeQueryObject = create_string_query_object(
    _("Adnotacje"), "adnotacje", public=False
)
DOIQueryObject = create_string_query_object(_("DOI"), "doi", public=False)
InformacjeQueryObject = create_string_query_object(_("Informacje"), "informacje")
SzczegolyQueryObject = create_string_query_object(_("Szczegóły"), "szczegoly")
UwagiQueryObject = create_string_query_object(_("Uwagi"), "uwagi")


class ORCIDQueryObject(BppMultiseekVisibilityMixin, StringQueryObject):
    label = _("ORCID")
    ops = [EQUAL_NONE, DIFFERENT_NONE]
    field_name = "autorzy__autor__orcid"


class ZrodloQueryObject(BppMultiseekVisibilityMixin, AutocompleteQueryObject):
    label = _("Źródło")
    ops = EQUALITY_OPS_NONE
    model = Zrodlo
    field_name = "zrodlo"
    url = "bpp:zrodlo-autocomplete"


class WydawcaQueryObject(BppMultiseekVisibilityMixin, AutocompleteQueryObject):
    """Wydawca — razem z aliasami (prace zapisane pod aliasem też pasują)."""

    label = _("Wydawca")
    ops = EQUALITY_OPS_MALE
    model = Wydawca
    field_name = "wydawca"
    url = "bpp:public-wydawca-autocomplete"

    def real_query(self, value, operation):
        if operation not in [str(x) for x in EQUALITY_OPS_MALE]:
            raise UnknownOperation(operation)
        ret = Q(wydawca_id__in=value.get_toplevel().wszystkie_pk())
        if operation in [str(x) for x in DIFFERENT_ALL]:
            return ~ret
        return ret
