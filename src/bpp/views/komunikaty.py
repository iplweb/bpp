"""Oznaczanie powiadomień (django-messages-extends) jako przeczytanych.

Zamiast widoków z pakietu ``messages_extends`` (te przyjmują każdą metodę,
także GET/HEAD bez tokenu CSRF, i przekierowują na dowolny ``Referer``):
zmiana stanu wyłącznie POST-em (CSRF pilnuje middleware), powrót tylko na
adres z własnego hosta. Nazwy adresów bez zmian (przestrzeń
``messages_extends``), więc ``{% url %}`` w szablonach działa jak dotąd.
"""

from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from messages_extends.models import Message


def _odpowiedz(request):
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return HttpResponse("")
    powrot = request.META.get("HTTP_REFERER", "")
    if url_has_allowed_host_and_scheme(
        powrot,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return HttpResponseRedirect(powrot)
    return HttpResponseRedirect("/")


@require_POST
def message_mark_read(request, message_id):
    if not request.user.is_authenticated:
        raise PermissionDenied
    message = get_object_or_404(Message, user=request.user, pk=message_id)
    message.read = True
    message.save()
    return _odpowiedz(request)


@require_POST
def message_mark_all_read(request):
    if not request.user.is_authenticated:
        raise PermissionDenied
    Message.objects.filter(user=request.user).update(read=True)
    return _odpowiedz(request)
