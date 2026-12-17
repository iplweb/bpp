"""Menu „przejdź na <uczelnia>” w belce zalogowanego użytkownika."""

from types import SimpleNamespace

from django import template

from bpp import przejscie_miedzy_uczelniami as przejscie

register = template.Library()


@register.simple_tag(takes_context=True)
def uczelnie_do_przejscia(context):
    """Inne uczelnie, na które zalogowane konto przejdzie bez logowania.

    Każda pozycja ma ``uczelnia`` i ``powrot`` (ścieżka bieżącej strony).
    Pusta lista przy jednej uczelni, dla zwykłych kont, w sesji „zaloguj
    jako” i gdy z domeny nie da się ustalić bieżącej uczelni (nie byłoby
    dokąd wrócić po token) — wtedy szablon nic nie pokazuje.
    """
    request = context.get("request")
    if request is None or not hasattr(request, "user"):
        return []
    biezaca = getattr(request, "_uczelnia", None)
    if biezaca is None or przejscie.jest_sesja_loginas(request):
        return []
    if not przejscie.jest_na_domenie_uczelni(request, biezaca):
        return []
    powrot = przejscie.sciezka_powrotu(request)
    return [
        SimpleNamespace(uczelnia=uczelnia, powrot=powrot)
        for uczelnia in przejscie.uczelnie_do_przejscia(request.user, biezaca)
    ]
