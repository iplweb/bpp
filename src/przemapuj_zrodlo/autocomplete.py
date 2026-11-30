"""Wybór źródła docelowego przemapowania."""

from django.contrib.postgres.search import TrigramSimilarity
from django.db.models import Case, IntegerField, Value, When

from bpp.models import Zrodlo
from bpp.views.autocomplete import ZrodloAutocompleteNoCreate
from deduplikator_zrodel.utils import (
    ocen_podobienstwo,
    podobne_zrodla_q,
    zgodne_identyfikatory_q,
)

from .forms import PrzemapowaZrodloForm

MAKS_PODPOWIEDZI = 10
MAKS_OCENIANYCH = 30


class ZrodloDoceloweAutocomplete(ZrodloAutocompleteNoCreate):
    """Bez wpisanego tekstu: do 10 podpowiedzi (podobne źródła, na które
    wolno przemapować). Po wpisaniu: wszystkie pasujące. Nigdy samo źródło."""

    def _zrodlo_zrodlowe(self):
        pk = self.forwarded.get("zrodlo_zrodlowe")
        if not str(pk or "").isdecimal():
            return None
        return Zrodlo.objects.select_related("pbn_uid").filter(pk=pk).first()

    def get_queryset(self):
        zrodlo = self._zrodlo_zrodlowe()
        if self.q:
            return self._pasujace(zrodlo)
        if zrodlo is None:
            return Zrodlo.objects.none()
        return self._podpowiedzi(zrodlo)

    def _pasujace(self, zrodlo):
        qs = self._get_base_queryset()
        if zrodlo is not None:
            qs = qs.exclude(pk=zrodlo.pk)
        for token in self.q.split():
            qs = qs.filter(self._build_token_filter(token))
        # Najpierw źródła z MNiSW ID, potem z PBN, potem reszta — ale bez
        # ucinania listy: kolejne strony doczytuje Select2.
        return qs.annotate(
            kolejnosc=Case(
                When(pbn_uid__mniswId__isnull=False, then=Value(0)),
                When(pbn_uid__isnull=False, then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        ).order_by("kolejnosc", "nazwa", "pk")

    def _podpowiedzi(self, zrodlo):
        filtr = podobne_zrodla_q(zrodlo)
        if not filtr:
            return Zrodlo.objects.none()
        kandydaci = self._get_base_queryset().exclude(pk=zrodlo.pk).filter(filtr)
        mnisw = PrzemapowaZrodloForm._mnisw_id(zrodlo)
        if mnisw is not None:
            # Na inne MNiSW ID formularz i tak nie pozwoli.
            kandydaci = kandydaci.filter(pbn_uid__mniswId=mnisw).exclude(
                pbn_uid__status="DELETED"
            )
        # Ocena to kilka zapytań na kandydata — stąd limit przed sortowaniem.
        # Najpierw zgodne identyfikatory i najbardziej podobne nazwy, żeby
        # limit nie odciął najlepszego kandydata.
        kolejnosc = [TrigramSimilarity("nazwa", zrodlo.nazwa).desc(), "nazwa", "pk"]
        zgodne = zgodne_identyfikatory_q(zrodlo)
        if zgodne:
            kolejnosc.insert(
                0,
                Case(
                    When(zgodne, then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                ),
            )
        ocenione = sorted(
            kandydaci.order_by(*kolejnosc)[:MAKS_OCENIANYCH],
            key=lambda k: -ocen_podobienstwo(zrodlo, k),
        )[:MAKS_PODPOWIEDZI]
        if not ocenione:
            return Zrodlo.objects.none()
        return (
            self._get_base_queryset()
            .filter(pk__in=[k.pk for k in ocenione])
            .order_by(
                Case(
                    *[When(pk=k.pk, then=Value(i)) for i, k in enumerate(ocenione)],
                    output_field=IntegerField(),
                )
            )
        )
