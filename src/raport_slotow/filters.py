import django_filters
from django.forms import NumberInput, TextInput
from django.utils.translation import gettext_lazy as _

from bpp.models import Autorzy, Cache_Punktacja_Autora_Sum_Group, Dyscyplina_Naukowa


class RaportSlotowUczelniaBezJednostekIWydzialowFilter(django_filters.FilterSet):
    autor__nazwisko = django_filters.CharFilter(
        lookup_expr="icontains",
        widget=TextInput(attrs={"placeholder": _("Podaj nazwisko")}),
    )

    dyscyplina = django_filters.ModelChoiceFilter(
        queryset=Dyscyplina_Naukowa.objects.filter(
            pk__in=Autorzy.objects.values("dyscyplina_naukowa_id").distinct()
        )
    )

    slot__min = django_filters.NumberFilter(
        "slot",
        lookup_expr="gte",
        widget=NumberInput(attrs={"placeholder": _("min")}),
    )

    slot__max = django_filters.NumberFilter(
        "slot",
        lookup_expr="lte",
        widget=NumberInput(attrs={"placeholder": _("max")}),
    )

    avg__min = django_filters.NumberFilter(
        "avg", lookup_expr="gte", widget=NumberInput(attrs={"placeholder": _("min")})
    )

    avg__max = django_filters.NumberFilter(
        "avg", lookup_expr="lte", widget=NumberInput(attrs={"placeholder": _("max")})
    )

    class Meta:
        model = Cache_Punktacja_Autora_Sum_Group
        fields = ["autor__nazwisko", "dyscyplina__nazwa"]


class RaportSlotowUczelniaFilter(RaportSlotowUczelniaBezJednostekIWydzialowFilter):
    suma__min = django_filters.NumberFilter(
        "pkd_aut_sum",
        lookup_expr="gte",
        widget=NumberInput(attrs={"placeholder": _("min")}),
    )

    suma__max = django_filters.NumberFilter(
        "pkd_aut_sum",
        lookup_expr="lte",
        widget=NumberInput(attrs={"placeholder": _("max")}),
    )

    class Meta:
        model = Cache_Punktacja_Autora_Sum_Group
        fields = ["autor__nazwisko", "suma__min", "suma__max"]


class RaportZerowyFilter(django_filters.FilterSet):
    autor__nazwisko = django_filters.CharFilter(
        lookup_expr="icontains",
        widget=TextInput(attrs={"placeholder": _("Podaj nazwisko")}),
    )
    rok__min = django_filters.NumberFilter(
        "rok",
        lookup_expr="gte",
        widget=NumberInput(attrs={"placeholder": _("min")}),
    )

    rok__max = django_filters.NumberFilter(
        "rok",
        lookup_expr="lte",
        widget=NumberInput(attrs={"placeholder": _("max")}),
    )
    dyscyplina_naukowa = django_filters.ModelChoiceFilter(
        queryset=Dyscyplina_Naukowa.objects.filter(
            pk__in=Autorzy.objects.values("dyscyplina_naukowa_id").distinct()
        )
    )


class RaportSlotowUczelniaEwaluacjaFilter(django_filters.FilterSet):
    autorzy__autor__nazwisko = django_filters.CharFilter(
        lookup_expr="icontains",
        widget=TextInput(attrs={"placeholder": _("Podaj nazwisko")}),
    )

    autorzy__dyscyplina_naukowa = django_filters.ModelChoiceFilter(
        queryset=Dyscyplina_Naukowa.objects.filter(widoczna=True)
    )
