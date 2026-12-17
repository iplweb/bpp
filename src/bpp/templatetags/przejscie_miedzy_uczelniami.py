"""Menu „przejdź na <uczelnia>” w belce zalogowanego użytkownika."""

from django import template

from bpp import przejscie_miedzy_uczelniami as przejscie

register = template.Library()


@register.simple_tag(takes_context=True)
def uczelnie_do_przejscia(context):
    """Inne uczelnie, na które zalogowane konto przejdzie bez logowania.

    Pusta lista przy jednej uczelni, dla zwykłych kont i w sesji „zaloguj
    jako” — wtedy szablon nic nie pokazuje.
    """
    request = context.get("request")
    if request is None or not hasattr(request, "user"):
        return []
    if przejscie.jest_sesja_loginas(request):
        return []
    return przejscie.uczelnie_do_przejscia(
        request.user, getattr(request, "_uczelnia", None)
    )
