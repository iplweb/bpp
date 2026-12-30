"""Ocena odpowiedzi czatu i zgłoszenie problemu do pomocy BPP."""

import logging
from smtplib import SMTPException

from django.db import transaction
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views import View

from ai_search import czat, ustawienia, zglaszanie
from ai_search.models import AISearchQuery, Rozmowa
from ai_search.postep import Postep
from bpp.models import Uczelnia
from bpp.views.zapytanie import WprowadzanieDanychOrSuperuserMixin

logger = logging.getLogger(__name__)

MAKS_ZGLOSZENIE = 5000


class OcenaView(WprowadzanieDanychOrSuperuserMixin, View):
    """POST: ``nr`` tury oraz ``ocena`` (1 = zła odpowiedź, 0 = cofnij) albo
    ``zgloszenie`` (treść wysyłana mailem)."""

    raise_exception = False
    http_method_names = ["post"]

    def post(self, request, pk):
        uczelnia = Uczelnia.objects.get_for_request(request)
        if not ustawienia.oblicz(uczelnia).czat:
            raise Http404("Uczelnia wyłączyła czat.")
        with transaction.atomic():
            # Blokada: podwójne kliknięcie nie wyśle dwóch zgłoszeń.
            rozmowa = get_object_or_404(
                Rozmowa.objects.select_for_update(of=("self",)),
                pk=pk,
                user=request.user,
                uczelnia=uczelnia,
            )
            nr = self._numer(rozmowa)
            tura = rozmowa.tury[nr]
            blad = ""
            if "zgloszenie" in request.POST:
                blad = self._zglos(rozmowa, tura)
            elif not tura.get("zgloszono"):
                self._ocen(tura)
            rozmowa.save(update_fields=["tury", "zgloszona"])

        if not Postep.z_zadania(request).ze_skryptu:
            return HttpResponseRedirect(
                reverse("ai_search:czat", args=[rozmowa.pk]) + "#koniec"
            )
        if blad:
            return JsonResponse({"blad": blad}, status=400)
        html = render_to_string(
            "ai_search/_tura.html",
            {
                "tura": czat.do_pokazania(tura, uczelnia, nr, request),
                "adres": reverse("ai_search:czat", args=[rozmowa.pk]),
                "adres_oceny": request.path,
                "ostatnia": nr == len(rozmowa.tury) - 1,
            },
            request=request,
        )
        return JsonResponse({"html": html})

    def _numer(self, rozmowa) -> int:
        nr = self.request.POST.get("nr", "")
        if not (nr.isdecimal() and int(nr) < len(rozmowa.tury)):
            raise Http404
        return int(nr)

    def _ocen(self, tura):
        tura["zla"] = self.request.POST.get("ocena") == "1"
        if wpis := tura.get("wpis"):
            AISearchQuery.objects.filter(pk=wpis).update(zla_ocena=tura["zla"])

    def _zglos(self, rozmowa, tura) -> str:
        """Zwraca komunikat o błędzie albo pusty tekst."""
        tresc = self.request.POST["zgloszenie"].strip()[:MAKS_ZGLOSZENIE]
        if tura.get("zgloszono"):
            return ""
        if not tresc:
            return _("Napisz, co było nie tak.")
        try:
            zglaszanie.wyslij_do_pomocy(self.request, rozmowa, tura, tresc)
        except (SMTPException, OSError):
            logger.exception("Nie wysłano zgłoszenia z czatu AI")
            return _("Nie udało się wysłać zgłoszenia. Spróbuj jeszcze raz później.")
        tura["zgloszono"] = True
        tura["tresc_zgloszenia"] = tresc
        rozmowa.zgloszona = True
        return ""
