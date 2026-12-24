"""Klikalne numery telefonów na publicznych stronach (``tel:``).

Na telefonie kliknięcie dzwoni, na komputerze system otwiera aplikację
do dzwonienia (np. Teams, Skype, FaceTime), o ile jakąś ma przypisaną.
"""

import re

from django import template
from django.utils.html import format_html

register = template.Library()

#: Numer wewnętrzny zapisany po numerze głównym: „wew. 123”, „w. 123”,
#: „ext. 123”, „x123”.
_WEWNETRZNY = re.compile(r"\s*(?:wew\.?|w\.|ext\.?|x)\s*(\d+)\s*$", re.IGNORECASE)


def adres_tel(numer):
    """Adres ``tel:`` (RFC 3966) z numeru wpisanego przez człowieka albo ""
    gdy w numerze nie ma cyfr. Zostawia cyfry i wiodący „+”; numer
    wewnętrzny dokleja jako ``;ext=``."""
    numer = (numer or "").strip()
    wewnetrzny = ""
    m = _WEWNETRZNY.search(numer)
    if m:
        wewnetrzny = m.group(1)
        numer = numer[: m.start()]
    cyfry = re.sub(r"\D", "", numer)
    if not cyfry:
        return ""
    if numer.startswith("+"):
        cyfry = "+" + cyfry
    elif numer.startswith("00"):
        cyfry = "+" + cyfry[2:]
    return f"tel:{cyfry};ext={wewnetrzny}" if wewnetrzny else f"tel:{cyfry}"


@register.filter(name="telefon_link")
def telefon_link(numer):
    """Numer telefonu jako link ``tel:``; bez cyfr — sam tekst."""
    adres = adres_tel(numer)
    if not adres:
        return numer
    return format_html('<a href="{}" class="telefon-link">{}</a>', adres, numer)
