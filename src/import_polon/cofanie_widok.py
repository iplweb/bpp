"""Ekran „Cofnij ten import” — wspólny dla importów dyscyplin, absencji
(z pliku i z API POL-on) i autorów z API POL-on.

GET pokazuje, co zostanie przywrócone, a co pominięte jako konflikt
(zmienione po imporcie); POST cofa. Po cofnięciu ta sama strona pokazuje
wynik. Cofnąć może tylko właściciel importu (jak zapis do bazy).
"""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse

from .cofanie import cofnij, plan
from .models import ZmianaZImportu


def widok_cofniecia(request, imp, *, tytul, opis_importu, url_wynikow, co="import"):
    """``co`` — co cofamy, do napisów: „import” albo „zapis”."""
    if imp.owner_id != request.user.pk:
        raise PermissionDenied
    if request.method == "POST":
        if not imp.mozna_cofnac:
            messages.error(
                request,
                "Cofnąć można tylko zapisany do bazy import, który nie był "
                "jeszcze cofnięty.",
            )
        else:
            pozycje = cofnij(imp, request.user, opis_importu)
            przywrocono = sum(1 for p in pozycje if p.do_przywrocenia)
            konfliktow = len(pozycje) - przywrocono
            tekst = f"Cofnięto {co}: przywrócono {przywrocono} zmian."
            if konfliktow:
                messages.warning(
                    request,
                    f"{tekst} Pominięto {konfliktow} — zmienione po imporcie "
                    "(lista niżej).",
                )
            else:
                messages.success(request, tekst)
        return HttpResponseRedirect(request.path)

    pozycje = plan(imp) if imp.mozna_cofnac else []
    wykonane = (
        imp.zmiany_z_importu.exclude(wynik_cofniecia="")
        .select_related("autor")
        # Konflikty (pominięte) najpierw.
        .order_by("wynik_cofniecia", "-pk")
    )
    return TemplateResponse(
        request,
        "import_polon/cofnij_import.html",
        {
            "imp": imp,
            "tytul": tytul,
            "co": co,
            "url_wynikow": url_wynikow,
            # Konflikty na górze — to je trzeba obejrzeć (kolejność
            # wykonania cofnięcia ustala ``cofnij``, nie ta lista).
            "pozycje": sorted(pozycje, key=lambda p: p.do_przywrocenia),
            "do_przywrocenia": sum(1 for p in pozycje if p.do_przywrocenia),
            "konfliktow": sum(1 for p in pozycje if not p.do_przywrocenia),
            "wykonane": wykonane,
            "cofniecie": imp.cofniecie,
            "KONFLIKT": ZmianaZImportu.Wynik.KONFLIKT,
        },
    )
