"""Mixin classes for PBN export queue views."""

from django.contrib.auth.mixins import UserPassesTestMixin

from bpp.permissions import ma_dostep_do_uczelni, moze_wprowadzac_dane


def kolejka_dla_requestu(request):
    """Kolejka PBN zawężona do uczelni z domeny requestu (multi-hosted).

    Obowiązuje także superusera: na domenie uczelni X jest zalogowany do PBN
    na profil X, więc wpisy innych uczelni nie mają tu sensu. Pełny wgląd
    w kolejkę wszystkich uczelni daje admin Django.

    Przy więcej niż jednej uczelni użytkownik bez dostępu do uczelni z domeny
    (``accessible_uczelnie``; puste = wszystkie) dostaje pustą kolejkę —
    ścieżka ``/pbn_export_queue/`` nie leży pod ``/admin/``, więc nie chroni
    jej ``SiteResolutionMiddleware``. Instalacji z jedną uczelnią to nie
    dotyczy.
    """
    from bpp.models import Uczelnia
    from pbn_export_queue.models import PBN_Export_Queue

    uczelnia = Uczelnia.objects.get_for_request(request)
    kolejka = PBN_Export_Queue.objects.dla_uczelni(uczelnia)
    wiele_uczelni = Uczelnia.objects.count() > 1
    if wiele_uczelni and not ma_dostep_do_uczelni(request.user, uczelnia):
        return kolejka.none()
    return kolejka


class PBNExportQueuePermissionMixin(UserPassesTestMixin):
    """Dostęp do kolejki: superużytkownik albo grupa „wprowadzanie danych”
    (samo ``is_staff`` nie wystarcza).

    Zawęża też ``get_queryset`` do kolejki uczelni z domeny requestu."""

    def test_func(self):
        return moze_wprowadzac_dane(self.request.user)

    def get_queryset(self):
        return kolejka_dla_requestu(self.request)
