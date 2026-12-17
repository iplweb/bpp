"""Menu „przejdź na <uczelnia>” w belce zalogowanego użytkownika."""

from types import SimpleNamespace

from django import template

from bpp import przejscie_miedzy_uczelniami as przejscie

register = template.Library()


@register.simple_tag(takes_context=True)
def uczelnie_do_przejscia(context):
    """Inne uczelnie, na które zalogowane konto przejdzie bez logowania.

    Każda pozycja ma ``uczelnia`` i ``url`` (start przejścia na domenie
    docelowej). Pusta lista przy jednej uczelni, dla zwykłych kont, w sesji
    „zaloguj jako” i gdy z domeny nie da się ustalić bieżącej uczelni (nie
    byłoby dokąd wrócić po token) — wtedy szablon nic nie pokazuje.
    """
    request = context.get("request")
    if request is None or not hasattr(request, "user"):
        return []
    biezaca = getattr(request, "_uczelnia", None)
    if biezaca is None or przejscie.jest_sesja_loginas(request):
        return []
    sciezka = request.get_full_path()
    return [
        SimpleNamespace(
            uczelnia=uczelnia,
            url=przejscie.adres_startu(request, uczelnia, biezaca, sciezka),
        )
        for uczelnia in przejscie.uczelnie_do_przejscia(request.user, biezaca)
    ]
