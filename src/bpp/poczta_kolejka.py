"""Backend poczty wkładający maile do kolejki Celery (produkcja).

``djcelery_email`` 3.0.0 (ostatnia wersja) czyta przy tym atrybut
``mixed_subtype``, który Django 6.1 usunęło, więc każda wysyłka kończyła się
``AttributeError``. Wiadomość zamieniamy na słownik sami; bibliotece zostaje
zadanie Celery, które słowniki przyjmuje wprost i wysyła.

Osobny moduł, bo import ``djcelery_email`` dopisuje ustawienia
``CELERY_EMAIL_*``, a jest używany tylko z włączoną kolejką.
"""

import base64

from django.core.mail import EmailMessage
from djcelery_email.backends import CeleryEmailBackend


def _zalacznik(zalacznik):
    # Tylko krotki (nazwa, treść, typ); gotowego obiektu MIME kolejka nie
    # przeniesie — wtedy głośny TypeError zamiast maila bez załącznika.
    nazwa, tresc, typ = zalacznik
    if isinstance(tresc, str):
        tresc = tresc.encode()
    return nazwa, base64.b64encode(tresc).decode("ascii"), typ


def wiadomosc_na_slownik(wiadomosc):
    """Odwrotność ``djcelery_email.utils.dict_to_email``."""
    slownik = {
        "subject": str(wiadomosc.subject),
        "body": str(wiadomosc.body),
        "from_email": wiadomosc.from_email,
        "to": wiadomosc.to,
        "bcc": wiadomosc.bcc,
        "cc": wiadomosc.cc,
        "reply_to": wiadomosc.reply_to,
        "headers": wiadomosc.extra_headers,
        "attachments": [_zalacznik(z) for z in wiadomosc.attachments],
    }
    if hasattr(wiadomosc, "alternatives"):
        slownik["alternatives"] = [
            (alternatywa.content, alternatywa.mimetype)
            for alternatywa in wiadomosc.alternatives
        ]
    if wiadomosc.content_subtype != EmailMessage.content_subtype:
        slownik["content_subtype"] = wiadomosc.content_subtype
    return slownik


class KolejkaPocztyBackend(CeleryEmailBackend):
    def send_messages(self, email_messages):
        return super().send_messages(
            [wiadomosc_na_slownik(wiadomosc) for wiadomosc in email_messages]
        )
