"""Hooki biblioteki django-microsoft-auth.

``bezpieczny_next`` jest podpięty jako ``MICROSOFT_AUTH_CALLBACK_HOOK``: biblioteka
woła go w callbacku tuż przed przekierowaniem na ``context["next"]``. Podpis
``state`` dowodzi tylko, że wartość podpisało BPP, a nie że cel jest bezpieczny,
dlatego adres spoza tego hosta usuwamy i callback wraca na ``/``. Hook działa
w callbacku, więc obejmuje każdą drogę wejścia do logowania Microsoft.
"""

from bpp.views.microsoft_auth_redirect import _safe_next


def bezpieczny_next(request, context):
    next_url = context.get("next")
    if next_url and _safe_next(request, next_url) is None:
        context.pop("next")
    return context
