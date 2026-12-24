"""Pomocnicze funkcje wspólne dla widoków kilku kroków kreatora."""

from django.http import HttpResponse, HttpResponseRedirect
from django.urls import reverse

from ...models import ImportSession


def _hx_or_redirect(request, url):
    """Zwróć ``HX-Redirect`` dla żądań HTMX, w przeciwnym razie zwykły 302."""
    if request.headers.get("HX-Request"):
        response = HttpResponse(status=200)
        response["HX-Redirect"] = url
        return response
    return HttpResponseRedirect(url)


def _patent_guard(request, session):
    """Guard kroków Source/PBN: patenty je pomijają.

    Gdy sesja jest patentem, zwróć przekierowanie na właściwy krok
    (``get_continue_url`` po gałęzi patentowej → Authors/Review) zamiast
    pozwolić widokowi Source/PBN przetworzyć request (co skorumpowałoby sesję
    patentową — zapis ``zrodlo``/``pbn_mongo_id``). Zwraca ``None`` dla
    nie-patentów (widok działa normalnie).
    """
    if session.rodzaj_rekordu == ImportSession.RodzajRekordu.PATENT:
        # get_continue_url zwraca None dla statusów spoza mapy (np. CANCELLED)
        # — nie przekierowuj wtedy na literalne "None", tylko na listę sesji.
        url = session.get_continue_url() or reverse("importer_publikacji:index")
        return _hx_or_redirect(request, url)
    return None
