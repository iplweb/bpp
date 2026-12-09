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


def ma_uprawnienia_ewaluacji(user):
    """Sprawdza czy użytkownik ma uprawnienia do ewaluacji
    (pełne uprawnienia lub POTWIERDZONE powiązanie z autorem)."""
    if ma_pelne_uprawnienia_ewaluacji(user):
        return True
    return potwierdzony_autor_id(user) is not None


def moze_ogladac_metryki_autora(user, autor):
    """Czy ``user`` może oglądać metryki konkretnego ``autor``-a — ten sam
    warunek co w ``MetrykaDetailView``: pełne uprawnienia ewaluacji albo
    zalogowany autor (z potwierdzonym powiązaniem) oglądający własne
    metryki."""
    if not user.is_authenticated:
        return False
    if ma_pelne_uprawnienia_ewaluacji(user):
        return True
    autor_id = potwierdzony_autor_id(user)
    return autor_id is not None and autor_id == autor.pk


class EwaluacjaRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Mixin wymagający uprawnień do ewaluacji"""

    def test_func(self):
        user = self.request.user
        user.dopasuj_autora_przy_wejsciu()
        return ma_uprawnienia_ewaluacji(user)

    def handle_no_permission(self):
        user = self.request.user
        if user.is_authenticated and autor_czeka_na_potwierdzenie(user):
            messages.warning(self.request, KOMUNIKAT_AUTOR_NIEPOTWIERDZONY)
            return redirect("bpp:profil-uzytkownika")
        return super().handle_no_permission()
