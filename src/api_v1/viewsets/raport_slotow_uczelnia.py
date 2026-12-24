import django_filters
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from api_v1.authentication import BasicAuthenticationBez2FA
from api_v1.permissions import IsGrupaRaportyWyswietlanie
from api_v1.serializers.raport_slotow_uczelnia import (
    RaportSlotowUczelniaSerializer,
    RaportSlotowUczelniaWierszSerializer,
)
from raport_slotow.models.uczelnia import (
    RaportSlotowUczelnia,
    RaportSlotowUczelniaWiersz,
)


class ParentChoiceFilter(django_filters.ModelChoiceFilter):
    def get_queryset(self, request):
        return RaportSlotowUczelnia.objects.filter(owner=request.user)


class RaportSlotowUczelniaWierszFilterSet(django_filters.rest_framework.FilterSet):
    parent = ParentChoiceFilter()

    class Meta:
        fields = ["parent"]
        model = RaportSlotowUczelniaWiersz


class RaportSlotowUczelniaWierszViewSet(viewsets.ReadOnlyModelViewSet):
    authentication_classes = [
        BasicAuthenticationBez2FA,
    ]
    permission_classes = [IsAuthenticated, IsGrupaRaportyWyswietlanie]

    filterset_class = RaportSlotowUczelniaWierszFilterSet

    def get_queryset(self):
        # read-side multi-uczelnia: per-user ownership (parent__owner=request.user)
        # already scopes this to the requesting user's own reports; cross-university
        # leakage is prevented transitively — no redundant uczelnia filter needed.
        return RaportSlotowUczelniaWiersz.objects.filter(
            parent__owner=self.request.user
        )

    serializer_class = RaportSlotowUczelniaWierszSerializer


class RaportSlotowUczelniaViewSet(viewsets.ModelViewSet):
    authentication_classes = [
        BasicAuthenticationBez2FA,
    ]
    permission_classes = [IsAuthenticated, IsGrupaRaportyWyswietlanie]

    def get_queryset(self):
        # read-side multi-uczelnia: per-user ownership (owner=request.user) already
        # scopes this to the requesting user's own reports; cross-university leakage
        # is prevented transitively — no redundant uczelnia filter needed.
        return RaportSlotowUczelnia.objects.filter(owner=self.request.user)

    serializer_class = RaportSlotowUczelniaSerializer
