"""Podpowiedzi (django-autocomplete-light) dla formularzy osiągnięć.

Rodzaj zawęża się do dyscypliny wybranej w formularzu, typ — do rodzaju.
Słowniki są publiczne (te same wartości są w POL-on), ale formularze
działają tylko dla zalogowanych, więc i podpowiedzi wymagają zalogowania.
"""

from dal import autocomplete
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q

from bpp.models import Dyscyplina_Naukowa

from .models import (
    Kraj,
    Rodzaj_Osiagniecia,
    Typ_Osiagniecia,
    kod_dyscypliny_polon,
)


def _int_lub_none(wartosc):
    try:
        return int(wartosc)
    except (TypeError, ValueError):
        return None


class RodzajAutocomplete(LoginRequiredMixin, autocomplete.Select2QuerySetView):
    def get_queryset(self):
        qs = Rodzaj_Osiagniecia.objects.aktualne()
        pk = _int_lub_none(self.forwarded.get("dyscyplina"))
        if pk is not None:
            dyscyplina = Dyscyplina_Naukowa.objects.filter(pk=pk).first()
            kod = kod_dyscypliny_polon(dyscyplina)
            qs = qs.filter(Q(kod_dyscypliny_polon="") | Q(kod_dyscypliny_polon=kod))
        if self.q:
            qs = qs.filter(nazwa__icontains=self.q)
        return qs.order_by("kod_dyscypliny_polon", "kod", "nazwa")


class TypAutocomplete(LoginRequiredMixin, autocomplete.Select2QuerySetView):
    def get_queryset(self):
        qs = Typ_Osiagniecia.objects.aktualne()
        pk = _int_lub_none(self.forwarded.get("rodzaj"))
        if pk is None:
            return qs.none()
        qs = qs.filter(rodzaj_id=pk)
        if self.q:
            qs = qs.filter(nazwa__icontains=self.q)
        return qs.order_by("kod", "nazwa")


class KrajAutocomplete(LoginRequiredMixin, autocomplete.Select2QuerySetView):
    def get_queryset(self):
        qs = Kraj.objects.aktualne()
        if self.q:
            qs = qs.filter(Q(nazwa__icontains=self.q) | Q(kod__iexact=self.q))
        return qs.order_by("nazwa")
