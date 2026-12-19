"""Boolean feature query objects."""

from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from multiseek.logic import (
    AUTOCOMPLETE,
    DIFFERENT,
    DIFFERENT_ALL,
    EQUAL,
    EQUAL_FEMALE,
    EQUALITY_OPS_ALL,
    EQUALITY_OPS_FEMALE,
    AutocompleteQueryObject,
    BooleanQueryObject,
    UnknownOperation,
)

from bpp.models import Autorzy, Kierunek_Studiow
from bpp.multiseek_registry.mixins import BppMultiseekVisibilityMixin

from .author_fields import ForeignKeyDescribeMixin
from .constants import UNION, UNION_OPS_ALL
from .factories import create_boolean_query_object

# Simple boolean query objects created with factory functions
RecenzowanaQueryObject = create_boolean_query_object(
    _("Praca recenzowana"), "recenzowana"
)
BazaWOS = create_boolean_query_object(
    _("Konferencja w bazie Web of Science"), "konferencja__baza_wos"
)
BazaSCOPUS = create_boolean_query_object(
    _("Konferencja w bazie Scopus"), "konferencja__baza_scopus"
)


class ObcaJednostkaQueryObject(BppMultiseekVisibilityMixin, BooleanQueryObject):
    label = _("Obca jednostka")
    field_name = "obca_jednostka"
    ops = EQUALITY_OPS_FEMALE
    public = False

    def real_query(self, value, operation):
        value = not value

        if operation in EQUALITY_OPS_ALL:
            ret = Q(autorzy__jednostka__skupia_pracownikow=value)
        else:
            raise UnknownOperation(operation)

        if operation in DIFFERENT_ALL:
            return ~ret

        return ret

    def to_djangoql(self, value, operation):
        skupia = not bool(value)  # real_query robi value = not value
        return f"autorzy.jednostka.skupia_pracownikow = {skupia}"


class AfiliujeQueryObject(BppMultiseekVisibilityMixin, BooleanQueryObject):
    label = _("Afiliuje")
    field_name = "afiliuje"
    djangoql_field_name = "autorzy__afiliuje"
    ops = [
        EQUAL,
    ]
    public = False

    def real_query(self, value, operation):
        if operation in EQUALITY_OPS_ALL:
            ret = Q(autorzy__afiliuje=value)
        else:
            raise UnknownOperation(operation)

        if operation in DIFFERENT_ALL:
            return ~ret

        return ret


class DyscyplinaUstawionaQueryObject(BppMultiseekVisibilityMixin, BooleanQueryObject):
    label = _("Dyscyplina ustawiona")
    field_name = "dyscyplina_ustawiona"
    ops = EQUALITY_OPS_FEMALE
    public = False

    def real_query(self, value, operation):
        if operation in EQUALITY_OPS_ALL:
            if value:
                ret = ~Q(autorzy__dyscyplina_naukowa=None)
            else:
                ret = Q(autorzy__dyscyplina_naukowa=None)
        else:
            raise UnknownOperation(operation)

        if operation in DIFFERENT_ALL:
            return ~ret

        return ret

    def to_djangoql(self, value, operation):
        return (
            "autorzy.dyscyplina_naukowa != None"
            if value
            else "autorzy.dyscyplina_naukowa = None"
        )


class StronaWWWUstawionaQueryObject(BppMultiseekVisibilityMixin, BooleanQueryObject):
    label = _("Strona WWW ustawiona")
    field_name = "www_ustawiona"
    ops = [
        EQUAL_FEMALE,
    ]
    public = False

    def real_query(self, value, operation):
        if value:
            ret = Q(
                Q(~Q(public_www="") & Q(public_www__isnull=False))
                | Q(~Q(www="") & Q(www__isnull=False))
            )
        else:
            ret = Q(
                Q(Q(public_www="") | Q(public_www__isnull=True))
                & Q(Q(www="") | Q(www__isnull=True))
            )

        return ret

    def to_djangoql(self, value, operation):
        if value:
            return '(www != "" or public_www != "")'
        return '(www = "" and public_www = "")'


class LicencjaOpenAccessUstawionaQueryObject(
    BppMultiseekVisibilityMixin, BooleanQueryObject
):
    label = _("OpenAccess: licencja ustawiona")
    field_name = "lo_ustawiona"
    ops = EQUALITY_OPS_FEMALE
    public = False

    def real_query(self, value, operation):
        if operation in EQUALITY_OPS_ALL:
            if value:
                ret = Q(openaccess_licencja__isnull=False)
            else:
                ret = Q(openaccess_licencja__isnull=True)
        else:
            raise UnknownOperation(operation)

        if operation in DIFFERENT_ALL:
            return ~ret

        return ret

    def to_djangoql(self, value, operation):
        return "openaccess_licencja != None" if value else "openaccess_licencja = None"


class PublicDostepDniaQueryObject(BppMultiseekVisibilityMixin, BooleanQueryObject):
    label = _("Dostęp dnia ustawiony")
    field_name = "public_dostep_dnia"
    public = False

    def real_query(self, value, operation):
        if operation in EQUALITY_OPS_ALL:
            if value:
                ret = ~Q(public_dostep_dnia=None)
            else:
                ret = Q(public_dostep_dnia=None)
        else:
            raise UnknownOperation(operation)

        if operation in DIFFERENT_ALL:
            return ~ret

        return ret

    def to_djangoql(self, value, operation):
        return "public_dostep_dnia != None" if value else "public_dostep_dnia = None"


class KierunekStudiowQueryObject(
    BppMultiseekVisibilityMixin, ForeignKeyDescribeMixin, AutocompleteQueryObject
):
    label = _("Kierunek studiów")
    type = AUTOCOMPLETE
    ops = [
        EQUAL,
        DIFFERENT,
        UNION,
    ]
    model = Kierunek_Studiow
    search_fields = ["nazwa"]
    field_name = "kierunek_studiow"
    djangoql_field_name = "autorzy__kierunek_studiow"
    url = "bpp:kierunek-studiow-autocomplete"

    def real_query(self, value, operation):
        if value is None:
            # Nierozwiązywalny pk kierunku (value_from_web → None) → pusto.
            # BEZ tego Q(autorzy__kierunek_studiow=None) daje szeroki match
            # (kolumna NULL dla większości), a DIFFERENT odwraca w "wszystko".
            return Q(pk__in=[])
        if operation in EQUALITY_OPS_ALL:
            ret = Q(autorzy__kierunek_studiow=value)

        elif operation in UNION_OPS_ALL:
            q = Autorzy.objects.filter(kierunek_studiow=value).values("rekord_id")
            ret = Q(pk__in=q)

        else:
            raise UnknownOperation(operation)

        if operation in DIFFERENT_ALL:
            return ~ret
        return ret
