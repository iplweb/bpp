"""``{% tlumaczenia_z_panelu_js %}`` — tłumaczenia z panelu dla skryptów (FD 669).

Katalog tekstów JS jest wbudowany w bundle (``jsi18n-en.js``), więc
tłumaczenia wpisane w panelu przekazujemy stronie osobno: jako dane JSON
(``<script type="application/json">`` — nie skrypt, CSP go nie blokuje)
i mały plik ``tlumaczenia-z-panelu.js``, który dopisuje je do
``django.catalog``. Tylko w wersji angielskiej i tylko teksty z katalogu JS.
"""

from django import template
from django.templatetags.static import static
from django.utils.html import format_html, json_script
from django.utils.translation import get_language

from bpp import tlumaczenia_z_bazy

register = template.Library()


def _dane_js():
    slownik = tlumaczenia_z_bazy._stan.slownik or {}
    if not slownik:
        return {}
    teksty_js = {
        w.tekst for w in tlumaczenia_z_bazy.wpisy_katalogu() if w.domena == "djangojs"
    }
    wynik = {}
    for tekst in teksty_js:
        jedna = slownik.get(tekst)
        if jedna is None:
            continue
        mnoga = slownik.get((tekst, 1))
        wynik[tekst] = [jedna, mnoga] if mnoga else jedna
    return wynik


@register.simple_tag
def tlumaczenia_z_panelu_js():
    if get_language() != tlumaczenia_z_bazy.JEZYK:
        return ""
    dane = _dane_js()
    if not dane:
        return ""
    return format_html(
        '{}<script src="{}"></script>',
        json_script(dane, "bpp-tlumaczenia-z-panelu"),
        static("bpp/js/tlumaczenia-z-panelu.js"),
    )
