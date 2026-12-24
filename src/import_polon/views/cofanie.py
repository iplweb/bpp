"""„Cofnij ten import” dla importów dyscyplin i absencji (z pliku i z API)."""

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone

from import_polon.cofanie_widok import widok_cofniecia
from import_polon.models import (
    ImportPlikuAbsencji,
    ImportPlikuPolon,
    ZapisWybranychOsob,
)

from .plik_polon import BaseImportPlikuPolonMixin

__all__ = ["cofnij_import_polon", "cofnij_zapis_wybranych", "cofnij_import_absencji"]


def _sprawdz_grupe(user):
    # Ta sama bramka co pozostałe widoki importów (``GroupRequiredMixin``).
    grupa = BaseImportPlikuPolonMixin.group_required
    if not (user.is_superuser or user.groups.filter(name=grupa).exists()):
        raise PermissionDenied


@login_required
def cofnij_import_polon(request, pk):
    _sprawdz_grupe(request.user)
    imp = get_object_or_404(ImportPlikuPolon, pk=pk, owner=request.user)
    zrodlo = "z API POL-on" if imp.zrodlo == imp.Zrodlo.API else "z pliku POL-on"
    return widok_cofniecia(
        request,
        imp,
        tytul=f"Cofnięcie importu dyscyplin {zrodlo} (rok {imp.rok})",
        opis_importu=f"import dyscyplin {zrodlo} nr {imp.pk}, rok {imp.rok}",
        url_wynikow=reverse("import_polon:importplikupolon-results", args=[imp.pk]),
    )


@login_required
def cofnij_zapis_wybranych(request, pk):
    _sprawdz_grupe(request.user)
    zapis = get_object_or_404(
        ZapisWybranychOsob.objects.select_related("parent"),
        pk=pk,
        parent__owner=request.user,
    )
    imp = zapis.parent
    kiedy = timezone.localtime(zapis.utworzono)
    with transaction.atomic():
        odpowiedz = widok_cofniecia(
            request,
            zapis,
            tytul=f"Cofnięcie zapisu z {kiedy:%Y-%m-%d %H:%M} (rok {imp.rok})",
            opis_importu=(
                f"zapis wybranych osób z importu dyscyplin z API POL-on "
                f"nr {imp.pk}, rok {imp.rok}"
            ),
            co="zapis",
            url_wynikow=reverse("import_polon:importplikupolon-results", args=[imp.pk]),
        )
        if request.method == "POST":
            zapis.zwolnij_przywrocone()
    return odpowiedz


@login_required
def cofnij_import_absencji(request, pk):
    _sprawdz_grupe(request.user)
    imp = get_object_or_404(ImportPlikuAbsencji, pk=pk, owner=request.user)
    zrodlo = "z API POL-on" if imp.zrodlo == imp.Zrodlo.API else "z pliku"
    return widok_cofniecia(
        request,
        imp,
        tytul=f"Cofnięcie importu nieobecności {zrodlo}",
        opis_importu=f"import nieobecności {zrodlo} nr {imp.pk}",
        url_wynikow=reverse("import_polon:importplikuabsencji-results", args=[imp.pk]),
    )
