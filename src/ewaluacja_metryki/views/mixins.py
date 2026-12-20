from django.contrib import messages
from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    UserPassesTestMixin,
)
from django.shortcuts import redirect

from bpp.permissions import (
    KOMUNIKAT_AUTOR_NIEPOTWIERDZONY,
    autor_czeka_na_potwierdzenie,
    moze_wprowadzac_dane,
    potwierdzony_autor_id,
)


def ma_pelne_uprawnienia_ewaluacji(user):
    """Sprawdza czy użytkownik ma pełne uprawnienia do ewaluacji
    (superuser lub grupa wprowadzania danych).

    Deleguje do centralnej bramki ``bpp.permissions.moze_wprowadzac_dane``
    — jedno źródło prawdy dla „pełnych uprawnień redaktorskich"."""
    return moze_wprowadzac_dane(user)


def ma_uprawnienia_ewaluacji(user, request=None):
    """Sprawdza czy użytkownik ma uprawnienia do ewaluacji
    (pełne uprawnienia lub powiązanie z autorem dające prawa autora —
    potwierdzone, gdy uczelnia tego wymaga)."""
    if ma_pelne_uprawnienia_ewaluacji(user):
        return True
    return potwierdzony_autor_id(user, request) is not None


def moze_ogladac_metryki_autora(user, autor, request=None):
    """Czy ``user`` może oglądać metryki konkretnego ``autor``-a — ten sam
    warunek co w ``MetrykaDetailView``: pełne uprawnienia ewaluacji albo
    zalogowany autor (z potwierdzonym powiązaniem, gdy uczelnia tego
    wymaga) oglądający własne metryki."""
    if not user.is_authenticated:
        return False
    if ma_pelne_uprawnienia_ewaluacji(user):
        return True
    autor_id = potwierdzony_autor_id(user, request)
    return autor_id is not None and autor_id == autor.pk


class EwaluacjaRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Mixin wymagający uprawnień do ewaluacji"""

    def test_func(self):
        user = self.request.user
        user.dopasuj_autora_przy_wejsciu()
        return ma_uprawnienia_ewaluacji(user, self.request)

    def handle_no_permission(self):
        user = self.request.user
        if user.is_authenticated and autor_czeka_na_potwierdzenie(user, self.request):
            messages.warning(self.request, KOMUNIKAT_AUTOR_NIEPOTWIERDZONY)
            return redirect("bpp:profil-uzytkownika")
        return super().handle_no_permission()


class EwaluacjaStatusRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Uprawnienia do ewaluacji dla endpointów odpytywanych z listy metryk
    (status generowania: JSON i HTMX).

    Ten sam warunek co ``EwaluacjaRequiredMixin``, liczony dla uczelni
    z żądania (``user_passes_test`` podawał ``request=None``, więc na
    instalacji wielouczelnianej wymóg potwierdzenia powiązania z autorem
    rozstrzygał się globalnie). Bez dopasowania autora i bez komunikatu —
    żądanie powtarza się co kilka sekund; brak uprawnień to 403."""

    def test_func(self):
        return ma_uprawnienia_ewaluacji(self.request.user, self.request)
