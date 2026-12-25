"""Plik weryfikacyjny Google Search Console: ``/google<kod>.html``.

Kod podaje się w ustawieniach uczelni (``Uczelnia.google_verification_code``)
albo dla całego serwera (``DJANGO_BPP_GOOGLE_VERIFICATION_CODE``). Działają oba
naraz: kod uczelni pod jej domeną, kod serwera pod każdą.
"""

import re

from django.conf import settings
from django.http import Http404, HttpResponse

from bpp.models import Uczelnia

#: Wpis w polu: sam kod albo nazwa pliku od Google.
WPIS = re.compile(r"(?:google)?([0-9a-f]{16})(?:\.html)?")


def _kody(request):
    kody = {settings.WEBMASTER_VERIFICATION.get("google", "")}
    uczelnia = Uczelnia.objects.get_for_request(request)
    if uczelnia is not None:
        wpis = WPIS.fullmatch(uczelnia.google_verification_code.strip())
        if wpis:
            kody.add(wpis[1])
    return kody


def weryfikacja_google(request, code):
    if code not in _kody(request):
        raise Http404("Nieznany kod weryfikacyjny Google.")
    return HttpResponse(f"google-site-verification: google{code}.html\n")
