from rest_framework.exceptions import NotAuthenticated
from rest_framework.permissions import BasePermission

from bpp.permissions import moze_wprowadzac_dane

KOMUNIKAT = (
    "Redagowanie rekordów wymaga konta w grupie „wprowadzanie danych” "
    "(albo konta superużytkownika)."
)


class MozeRedagowac(BasePermission):
    """Zalogowany redaktor: superużytkownik albo grupa „wprowadzanie danych”.

    Zakres ``write`` tokenu OAuth sprawdzają wcześniej
    ``StrictOAuth2Authentication`` i ``ApiReadOnlyForBearerMiddleware``;
    przełącznik uczelni — bramka ``/api/v1/`` (``GrupaApiV1.REDAKCJA``).
    Uprawnienia modelowe (``add_*``/``change_*``) sprawdza widok, bo zależą
    od operacji i typu rekordu."""

    message = KOMUNIKAT

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            raise NotAuthenticated("Redagowanie rekordów wymaga zalogowania.")
        return moze_wprowadzac_dane(request.user)


def ma_uprawnienie_modelu(user, model, akcja):
    opts = model._meta
    return user.has_perm(f"{opts.app_label}.{akcja}_{opts.model_name}")
