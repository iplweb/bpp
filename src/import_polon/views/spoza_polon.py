"""Działania dla osób z dyscypliną w BPP, których nie ma w POL-on."""

from datetime import date

from django.contrib import messages
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.views.generic import View

from import_polon.models import DecyzjaSpozaPolon, ImportPlikuPolon
from import_polon.spoza_polon import (
    blad_daty,
    trwajace_zatrudnienia,
    zakoncz_zatrudnienia,
    zostaw_bez_zmian,
)

from .plik_polon import BaseImportPlikuPolonMixin, _url_wynikow

__all__ = ["OsobySpozaPolonView"]


def _data(tekst):
    try:
        return date.fromisoformat(tekst.strip())
    except ValueError:
        return None


class OsobySpozaPolonView(BaseImportPlikuPolonMixin, View):
    """POST z listy: ``akcja`` = ``zostaw`` (od razu), ``zakoncz`` (ekran z datami,
    potem ``potwierdzam``) albo ``przywroc`` (z powrotem na listę)."""

    def _importu(self):
        return get_object_or_404(
            ImportPlikuPolon.objects.select_related("uczelnia"),
            pk=self.kwargs["pk"],
            owner=self.request.user,
        )

    def get(self, request, *args, **kwargs):
        return HttpResponseRedirect(_url_wynikow(self._importu(), "widok=spoza"))

    def post(self, request, *args, **kwargs):
        imp = self._importu()
        self.lista = HttpResponseRedirect(_url_wynikow(imp, "widok=spoza"))
        if not imp.dzialania_spoza_polon:
            messages.error(request, "Dla tego importu te działania są niedostępne.")
            return self.lista
        pks = {int(pk) for pk in request.POST.getlist("autor") if pk.isdecimal()}
        akcja = request.POST.get("akcja")
        if akcja == "przywroc":
            return self._przywroc(imp, pks)

        # Tylko osoby z listy tego importu, jeszcze niezałatwione.
        zalatwieni = imp.decyzje_spoza_polon().values("autor")
        osoby = list(
            imp.autorzy_niezmatchowani()
            .filter(autor__in=pks)
            .exclude(autor__in=zalatwieni)
        )
        powod = request.POST.get("powod", "")
        if not osoby:
            messages.warning(request, "Nie zaznaczono żadnej osoby do załatwienia.")
        elif powod not in DecyzjaSpozaPolon.Powod.values:
            messages.warning(request, "Wybierz powód.")
        elif akcja == "zostaw":
            ile = zostaw_bez_zmian(imp, request.user, [o.autor for o in osoby], powod)
            messages.success(
                request, f"Oznaczono jako sprawdzone, bez zmian w danych: {ile}."
            )
        elif akcja == "zakoncz":
            return self._zakoncz(imp, osoby, powod)
        return self.lista

    def _przywroc(self, imp, pks):
        # Zakończone zatrudnienie wraca na listę przez „Cofnij ten zapis”.
        ile, _ = (
            imp.decyzje_spoza_polon()
            .filter(autor__in=pks, decyzja=DecyzjaSpozaPolon.Decyzja.BEZ_ZMIAN)
            .delete()
        )
        messages.success(self.request, f"Przywrócono na listę osób: {ile}.")
        return self.lista

    def _zakoncz(self, imp, osoby, powod):
        request = self.request
        potwierdzam = "potwierdzam" in request.POST
        zatrudnienia = trwajace_zatrudnienia(imp.uczelnia, [o.autor for o in osoby])
        daty = {}
        for osoba in osoby:
            osoba.zatrudnienia = zatrudnienia.get(osoba.autor_id, [])
            osoba.data = request.POST.get(f"data-{osoba.autor_id}", "")
            if potwierdzam and osoba.zatrudnienia:
                daty[osoba.autor_id] = _data(osoba.data)
                osoba.blad = blad_daty(daty[osoba.autor_id], osoba.zatrudnienia)
        do_zmiany = [o for o in osoby if o.zatrudnienia]
        if not do_zmiany:
            messages.warning(
                request,
                "Zaznaczone osoby nie mają w BPP trwającego zatrudnienia "
                "w uczelni. Możesz je oznaczyć „Sprawdzone, zostaw bez zmian”.",
            )
            return self.lista
        if not potwierdzam or any(o.blad for o in do_zmiany):
            return TemplateResponse(
                request,
                "import_polon/zakoncz_zatrudnienia.html",
                {
                    "object": imp,
                    "osoby": do_zmiany,
                    "bez_zatrudnienia": [o for o in osoby if not o.zatrudnienia],
                    "powod": powod,
                    "powod_opis": DecyzjaSpozaPolon.Powod(powod).label,
                    "url_wynikow": self.lista.url,
                },
            )

        zapis, pominieci = zakoncz_zatrudnienia(imp, request.user, daty, powod)
        if zapis is not None:
            messages.success(
                request,
                f"Zakończono zatrudnienie osób: {zapis.liczba_osob}. "
                "Zmianę cofniesz przyciskiem „Cofnij ten zapis”.",
            )
        if pominieci:
            messages.warning(
                request,
                "Pominięto, bo dane w BPP zmieniły się w międzyczasie: "
                + ", ".join(pominieci),
            )
        return self.lista
