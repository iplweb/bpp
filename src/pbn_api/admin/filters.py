from django.contrib.admin import SimpleListFilter

from bpp.admin.filters import BiezacaUczelniaFilter, SimpleNotNullFilter
from bpp.models import Autor, Wydawca, Zrodlo
from bpp.models.cache import Rekord
from bpp.models.jednostka import Jednostka
from pbn_api.uczelnia_scope import q_naukowcy_pbn_uczelni, q_publikacje_pbn_uczelni


class OdpowiednikWBPPFilter(SimpleListFilter):
    db_field_name = None
    klass = Rekord
    fld = "pbn_uid_id"
    title = "Odpowiednik w BPP"
    db_field_name = "pk"
    parameter_name = "odpowiednik"

    def lookups(self, request, model_admin):
        return [("brak", "brak odpowiednika"), ("jest", "ma odpowiednik")]

    def queryset(self, request, queryset):
        v = self.value()

        field = self.db_field_name
        if field is None:
            field = self.parameter_name

        query = {
            field + "__in": self.klass.objects.exclude(**{self.fld: None})
            .exclude(**{self.fld: ""})
            .values_list(self.fld, flat=True)
            .distinct()
        }

        if v == "brak":
            return queryset.exclude(**query)
        elif v == "jest":
            return queryset.filter(**query)

        return queryset


class OdpowiednikPublikacjiInstytucjiPublikacjaWBPPFilter(OdpowiednikWBPPFilter):
    db_field_name = "publicationId_id"
    title = "Odpowiednik publikacji w BPP"


OdpowiednikOswiadczeniaInstytucjiPublikacjaWBPPFilter = (
    OdpowiednikPublikacjiInstytucjiPublikacjaWBPPFilter
)


class OdpowiednikPublikacjiInstytucjiAutorWBPPFilter(OdpowiednikWBPPFilter):
    db_field_name = "insPersonId_id"
    title = "Odpowiednik autora w BPP"
    parameter_name = "odpowiednik_autora"
    klass = Autor


class OdpowiednikOswiadczeniaInstytucjiAutorWBPPFilter(
    OdpowiednikPublikacjiInstytucjiAutorWBPPFilter
):
    db_field_name = "personId_id"
    klass = Autor


class OdpowiednikJednostkiWBPPFilter(OdpowiednikWBPPFilter):
    klass = Jednostka


class OdpowiednikWydawcyWBPPFilter(OdpowiednikWBPPFilter):
    klass = Wydawca


class OdpowiednikAutoraWBPPFilter(OdpowiednikWBPPFilter):
    klass = Autor


class OdpowiednikZrodlaWBPPFilter(OdpowiednikWBPPFilter):
    klass = Zrodlo


class InstytucjaPBNFilter(SimpleListFilter):
    """Filtr po instytucji PBN — dla luster niosących ``institutionId``.

    Wybór wypełniamy uczelniami (nazwa czytelna dla człowieka), a wartością
    filtra jest ``pbn_uid_id`` — surowy UID instytucji PBN, tożsamy z
    ``institutionId``. Na instalacji z ≤1 uczelnią ``lookups`` zwraca ``[]``,
    więc Django w ogóle nie renderuje filtra (``has_output``). To bramka
    „tylko gdy >1 uczelnia".
    """

    title = "Instytucja PBN"
    parameter_name = "instytucja_pbn"
    # Pole, po którym zawężamy queryset. Podklasy (np. V2) mogą je nadpisać.
    field_name = "institutionId_id"

    def lookups(self, request, model_admin):
        from bpp.models import Uczelnia

        choices = list(
            Uczelnia.objects.exclude(pbn_uid_id=None)
            .values_list("pbn_uid_id", "nazwa")
            .order_by("nazwa")
        )
        if len(choices) <= 1:
            return []
        return choices

    def queryset(self, request, queryset):
        v = self.value()
        if v:
            return queryset.filter(**{self.field_name: v})
        return queryset


class InstytucjaPBNFilterV2(InstytucjaPBNFilter):
    """Wariant dla ``PublikacjaInstytucji_V2`` — nie ma ``institutionId``,
    więc mapujemy przez otagowaną ``uczelnia`` (``uczelnia.pbn_uid_id``)."""

    field_name = "uczelnia__pbn_uid_id"


class MaMNISWIDFilter(SimpleNotNullFilter):
    title = "Rekord ma MNISW ID"
    parameter_name = "mniswId"


class PolonUidObecnyFilter(SimpleNotNullFilter):
    title = "Rekord ma POLON UID"
    parameter_name = "polonUid"


class PbnIdObecnyFilter(SimpleNotNullFilter):
    title = "Rekord ma PBN ID"
    parameter_name = "pbnId"


class MaISSNFilter(SimpleNotNullFilter):
    title = "Rekord ma ISSN"
    parameter_name = "issn"


class MaEISSNFilter(SimpleNotNullFilter):
    title = "Rekord ma e-ISSN"
    parameter_name = "eissn"


class MaDOIFilter(SimpleNotNullFilter):
    title = "Rekord ma DOI"
    parameter_name = "doi"


class PublikacjaPBNBiezacejUczelniFilter(BiezacaUczelniaFilter):
    """Publikacje PBN bieżącej uczelni (reguła: ``q_publikacje_pbn_uczelni``)."""

    def zawez(self, queryset, uczelnia):
        return queryset.filter(q_publikacje_pbn_uczelni(uczelnia))


class NaukowiecPBNBiezacejUczelniFilter(BiezacaUczelniaFilter):
    """Naukowcy PBN bieżącej uczelni (reguła: ``q_naukowcy_pbn_uczelni``)."""

    def zawez(self, queryset, uczelnia):
        return queryset.filter(q_naukowcy_pbn_uczelni(uczelnia))
