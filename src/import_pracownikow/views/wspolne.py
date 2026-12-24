"""Stałe i mixiny wspólne dla widoków importu pracowników."""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect
from django.utils.functional import cached_property

from bpp.models import Uczelnia

GROUP_REQUIRED = "wprowadzanie danych"


class WymagajUczelniZRequestuMixin:
    """Bramka multi-hosted: import działa TYLKO w zakresie uczelni z requestu.

    ``dispatch``: brak uczelni z requestu (``get_for_request`` → None: domena
    bez mapowania Site→Uczelnia albo 0 uczelni) → redirect na home + komunikat.
    Dla WSZYSTKICH (też superusera) — kolejność MRO: ``GroupRequiredMixin`` →
    ten mixin → widok, więc auth/grupa lecą pierwsze, a bramka uczelni obowiązuje
    także superusera (który jest zwolniony z grupy, ale NIE z uczelni).

    ``sprawdz_uczelnie(obj)``: obiekt spoza bieżącej uczelni → ``Http404``
    (semantyka jak ``uczelnia_do_integracji`` — single-tenant łapie legacy NULL
    przez fallback do jedynej uczelni)."""

    @cached_property
    def uczelnia_biezaca(self):
        return Uczelnia.objects.get_for_request(self.request)

    def dispatch(self, request, *args, **kwargs):
        if self.uczelnia_biezaca is None:
            messages.error(
                request,
                "Nie ustalono uczelni dla tej domeny — import pracowników i "
                "jednostek jest niedostępny.",
            )
            return redirect("root")
        return super().dispatch(request, *args, **kwargs)

    def sprawdz_uczelnie(self, obj):
        # 404 tylko dla importu należącego do INNEJ, JEDNOZNACZNEJ uczelni.
        # Import o nieokreślonej uczelni (``uczelnia_do_integracji`` → None: brak
        # ``uczelnia`` i brak jedynej uczelni) przepuszczamy — w produkcji każdy
        # import ma uczelnię (łapaną z requestu przy tworzeniu), więc dotyczy to
        # tylko rekordów legacy/NULL, których i tak nie ma na multi-hosted.
        u = obj.uczelnia_do_integracji()
        if u is not None and u != self.uczelnia_biezaca:
            raise Http404
