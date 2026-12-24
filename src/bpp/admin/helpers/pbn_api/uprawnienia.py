"""Akcje admina wysyłające do PBN — tylko dla grupy „wprowadzanie danych”
i superużytkownika (:func:`bpp.permissions.moze_wprowadzac_dane`).

Akcja bez ``allowed_permissions`` jest w Django dostępna dla każdego, kto
widzi listę rekordów (wystarczy prawo podglądu). Wysyłka do PBN działa na
tokenie zalogowanego użytkownika i zmienia dane w PBN, więc wymaga
uprawnień redaktorskich — dwie warstwy:

- :class:`WysylkaDoPBNAdminMixin` + ``allowed_permissions`` ustawiane przez
  dekorator: akcja znika z listy akcji (Django nie wykona też akcji spoza
  ``get_actions``),
- sprawdzenie wewnątrz akcji (dekorator): na wypadek wywołania akcji
  z pominięciem ``get_actions``.
"""

from functools import wraps

from django.contrib import messages

from bpp.permissions import moze_wprowadzac_dane

UPRAWNIENIE_WYSYLKI_DO_PBN = "wysylka_do_pbn"

KOMUNIKAT_BRAK_UPRAWNIEN = (
    "Wysyłać do PBN mogą tylko osoby z grupy „wprowadzanie danych” "
    "i superużytkownicy. Niczego nie wysłano."
)


class WysylkaDoPBNAdminMixin:
    """Dla ``ModelAdmin`` z akcjami oznaczonymi
    :func:`akcja_wysylajaca_do_pbn` — Django pyta o
    ``has_<uprawnienie>_permission`` przy filtrowaniu akcji."""

    def has_wysylka_do_pbn_permission(self, request):
        return moze_wprowadzac_dane(request.user)


def akcja_wysylajaca_do_pbn(akcja):
    """Dekorator akcji admina (funkcji albo metody ``ModelAdmin``), która
    wysyła do PBN. ``ModelAdmin`` musi dziedziczyć po
    :class:`WysylkaDoPBNAdminMixin`."""

    @wraps(akcja)
    def opakowana(modeladmin, request, queryset):
        if not moze_wprowadzac_dane(request.user):
            modeladmin.message_user(request, KOMUNIKAT_BRAK_UPRAWNIEN, messages.ERROR)
            return None
        return akcja(modeladmin, request, queryset)

    opakowana.allowed_permissions = (
        *getattr(akcja, "allowed_permissions", ()),
        UPRAWNIENIE_WYSYLKI_DO_PBN,
    )
    return opakowana
