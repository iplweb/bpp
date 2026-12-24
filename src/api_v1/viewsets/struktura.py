from rest_framework import viewsets

from api_v1.serializers.struktura import (
    JednostkaSerializer,
    UczelniaSerializer,
)
from bpp.models import Jednostka, Uczelnia
from bpp.util.uczelnia_scope import scope_jednostki_do_uczelni


class JednostkaViewSet(viewsets.ReadOnlyModelViewSet):
    # Widoczność (``widoczna``) NIE bramkuje już API — jednostki obce mają
    # ``widoczna=False``, ale autorzy obcy afiliują się do nich, więc
    # serializery emitują do nich hiperłącza i detail MUSI się rozwiązać
    # (inaczej harvester dostaje 404 i eksport pada). Jedynym wyznacznikiem
    # jest jawny opt-out ``nie_eksportuj_przez_api`` (domyślnie False =
    # wszystkie jednostki lecą przez API).
    queryset = Jednostka.objects.exclude(nie_eksportuj_przez_api=True)
    serializer_class = JednostkaSerializer

    def get_queryset(self):
        # Multi-hosted: tylko jednostki uczelni z domeny. Hiperłącze
        # z publikacji do jednostki innej uczelni daje 404 — świadomie.
        return scope_jednostki_do_uczelni(
            super().get_queryset(), Uczelnia.objects.get_for_request(self.request)
        )


class UczelniaViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Uczelnia.objects.all()
    serializer_class = UczelniaSerializer

    def get_queryset(self):
        # Multi-hosted: tylko uczelnia z domeny. Gdy domeny nie da się
        # przypisać do uczelni — jak dotąd, wszystkie.
        qs = super().get_queryset()
        uczelnia = Uczelnia.objects.get_for_request(self.request)
        if uczelnia is None:
            return qs
        return qs.filter(pk=uczelnia.pk)
