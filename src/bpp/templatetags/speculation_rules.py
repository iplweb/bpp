"""Tag ``{% speculation_rules %}`` — blok Speculation Rules API.

Reguły i uzasadnienie wykluczeń: :mod:`bpp.speculation_rules`.
"""

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from bpp.speculation_rules import reguly_json

register = template.Library()


@register.simple_tag(takes_context=True)
def speculation_rules(context):
    """``<script type="speculationrules">`` albo pusty napis.

    Pusty, gdy uczelnia wyłączyła ``przyspieszaj_nawigacje`` (albo nie ma
    uczelni) oraz w podglądzie konfiguratora wyglądu — tam strony siedzą
    w wielu ramkach naraz i pobieranie z wyprzedzeniem tylko by obciążało
    serwer.
    """
    uczelnia = context.get("uczelnia")
    if not getattr(uczelnia, "przyspieszaj_nawigacje", False):
        return ""
    if context.get("PODGLAD_MOTYWU"):
        return ""
    # xss-ok: reguly_json() zamienia <, >, & na \uXXXX
    reguly = mark_safe(reguly_json())
    return format_html('<script type="speculationrules">{}</script>', reguly)
