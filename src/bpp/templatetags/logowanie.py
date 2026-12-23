"""Znaczniki szablonów dla odnośników logowania."""

from django import template
from django.urls import NoReverseMatch, reverse
from django.utils.http import url_has_allowed_host_and_scheme

register = template.Library()

#: Nazwy adresów stron logowania. ``local_login_form`` istnieje tylko przy
#: włączonym logowaniu instytucjonalnym.
STRONY_LOGOWANIA = ("login_form", "local_login_form", "admin:login")


def _czy_strona_logowania(request):
    for nazwa in STRONY_LOGOWANIA:
        try:
            if request.path == reverse(nazwa):
                return True
        except NoReverseMatch:
            pass  # ten wariant logowania nie jest włączony w tej instalacji
    return False


@register.simple_tag
def adres_po_zalogowaniu(request):
    """Adres do parametru ``next`` odnośnika logowania (jeszcze niezakodowany).

    Zwykle to bieżąca strona. Na stronie logowania — jej własne ``next``, czyli
    miejsce, do którego użytkownik zmierzał: inaczej po zalogowaniu wróciłby na
    stronę logowania, a ``next`` w ``next`` blokuje
    ``MaliciousRequestBlockingMiddleware`` (puste HTTP 444).
    """
    cel = request.GET.get("next")
    if not cel or not _czy_strona_logowania(request):
        return request.get_full_path()
    if url_has_allowed_host_and_scheme(
        cel, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return cel
    return "/"
