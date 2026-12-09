"""Komunikaty (django.contrib.messages) jako dane JSON dla komunikaty.js.

Zastępuje pętlę ``channelsBroadcast.addMessage({...})`` w skrypcie inline
base.html — dane trafiają na stronę przez ``json_script``, więc nie
potrzebujemy ``'unsafe-inline'`` w polityce CSP.
"""

import json

from django import template
from django.contrib.messages import constants
from django.urls import reverse
from django.utils.html import conditional_escape, format_html
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter
def komunikaty_do_json(messages):
    """Lista słowników w formacie ``channelsBroadcast.addMessage``.

    ``text`` — treść jako tekst (szablon Mustache ją escapuje), ``html`` —
    treść już bezpieczna jako HTML: escapowana, chyba że komunikat jest
    ``SafeString`` (jak dawniej ``{{ message.message }}`` w szablonie).
    Iterowanie po ``messages`` oznacza je jako odczytane — tak samo jak
    pętla ``{% for %}`` w szablonie.
    """
    if not messages:
        return []
    wynik = []
    for message in messages:
        pk = getattr(message, "pk", None)
        komunikat = {
            "cssClass": constants.DEFAULT_TAGS.get(int(message.level)),
            "clickURL": str(getattr(message, "url", "") or ""),
            "pk": "" if pk is None else str(pk),
            "text": str(message.message),
            "html": str(conditional_escape(message.message)),
            "sound": False,
        }
        if pk:
            komunikat["closeURL"] = reverse(
                "messages_extends:message_mark_read", args=(pk,)
            )
        wynik.append(komunikat)
    return wynik


# Jak ``django.utils.html._json_script_escapes``: tekst nie zamknie bloku
# <script> ani nie otworzy komentarza HTML.
_ESCAPE_W_SKRYPCIE = {ord(">"): "\\u003E", ord("<"): "\\u003C", ord("&"): "\\u0026"}


@register.filter
def komunikaty_json_script(messages, element_id):
    """``<script type="application/json">`` z komunikatami.

    Jak ``json_script``, ale z ``ensure_ascii=False`` — polskie litery
    zostają czytelne w źródle strony (testy szukają w HTML-u treści
    komunikatu, tak jak dawniej w skrypcie inline).
    """
    dane = json.dumps(komunikaty_do_json(messages), ensure_ascii=False)
    return format_html(
        '<script id="{}" type="application/json">{}</script>',
        element_id,
        mark_safe(dane.translate(_ESCAPE_W_SKRYPCIE)),  # xss-ok: JSON z escapowanym <>&
    )
