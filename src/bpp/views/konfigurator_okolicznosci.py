"""Krok „Okoliczności” konfiguratora wyglądu: żałoba, święta, własna okazja.

Zapis działa od razu, bez „Zastosuj” — to nakładka na stronę, nie część
motywu. Żałobę włącza i wyłącza każdy z dostępem do konfiguratora (bywa
pilna), resztę superużytkownik.
"""

from django import forms
from django.core.exceptions import PermissionDenied
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.timezone import localdate
from django.views.decorators.http import require_POST

from bpp import okolicznosci
from bpp.konfigurator_dostep import konfigurator_wymagany
from bpp.models import OkolicznoscWygladu

Rodzaj = OkolicznoscWygladu.Rodzaj

_POLA = {
    okolicznosci.ZALOBA: (
        "wlaczona",
        "poczatek",
        "koniec",
        "komunikat",
        "komunikat_en",
    ),
    okolicznosci.WLASNA: (
        "wlaczona",
        "nazwa",
        "poczatek",
        "koniec",
        "komunikat",
        "komunikat_en",
        "grafika",
    ),
    **dict.fromkeys(okolicznosci.SWIETA, ("wlaczona", "dni_wczesniej", "dni_dluzej")),
}


def moze_zmieniac(user, rodzaj):
    """Zakłada dostęp do konfiguratora (``konfigurator_wymagany``)."""
    return user.is_superuser or rodzaj == okolicznosci.ZALOBA


def _uczelnia(request):
    uczelnia = getattr(request, "_uczelnia", None)
    if uczelnia is None:
        raise Http404("Brak uczelni dla tej strony.")
    return uczelnia


def _data(wartosc):
    return wartosc.isoformat() if wartosc else ""


def _pozycja(o, dzis, user):
    poczatek, koniec = o.poczatek, o.koniec
    if o.rodzaj in okolicznosci.SWIETA:
        poczatek, koniec = okolicznosci.okres(
            o.rodzaj, dzis, o.dni_wczesniej, o.dni_dluzej
        )
    return {
        "id": o.pk,
        "rodzaj": o.rodzaj,
        "tytul": o.get_rodzaj_display(),
        "wlaczona": o.wlaczona,
        "poczatek": _data(poczatek),
        "koniec": _data(koniec),
        "dni_wczesniej": o.dni_wczesniej,
        "dni_dluzej": o.dni_dluzej,
        "nazwa": o.nazwa,
        "komunikat": o.komunikat,
        "komunikat_en": o.komunikat_en,
        "grafika_url": o.grafika.url if o.grafika else "",
        "mozna_zmienic": moze_zmieniac(user, o.rodzaj),
    }


def stan(request, uczelnia):
    """Wszystko, co pokazuje krok „Okoliczności”."""
    dzis = localdate()
    zapisane = list(OkolicznoscWygladu.objects.filter(uczelnia=uczelnia))
    wg_rodzaju = {o.rodzaj: o for o in zapisane if o.rodzaj != Rodzaj.WLASNA}
    stale = [
        wg_rodzaju.get(r) or OkolicznoscWygladu(uczelnia=uczelnia, rodzaj=r)
        for r in Rodzaj.values
        if r != Rodzaj.WLASNA
    ]
    wlasne = [o for o in zapisane if o.rodzaj == Rodzaj.WLASNA]
    aktywna = okolicznosci.aktywna(uczelnia, dzis)
    return {
        "dzis": _data(dzis),
        "stale": [_pozycja(o, dzis, request.user) for o in stale],
        "wlasne": [_pozycja(o, dzis, request.user) for o in wlasne],
        "mozna_dodac_wlasna": moze_zmieniac(request.user, Rodzaj.WLASNA),
        "aktywna": (
            {
                "id": aktywna.pk,
                "nazwa": str(next(o for o in zapisane if o.pk == aktywna.pk)),
                "koniec": _data(aktywna.koniec),
                "co_roku": aktywna.rodzaj in okolicznosci.SWIETA,
                "mozna_zmienic": moze_zmieniac(request.user, aktywna.rodzaj),
            }
            if aktywna
            else None
        ),
        "adres_zapisz": reverse("bpp:konfigurator_okolicznosci_zapisz"),
        "adres_wylacz": reverse(
            "bpp:konfigurator_okolicznosci_wylacz", args=(0,)
        ).replace("/0/", "/{id}/"),
        "adres_usun": reverse("bpp:konfigurator_okolicznosci_usun", args=(0,)).replace(
            "/0/", "/{id}/"
        ),
    }


def _odpowiedz(request, uczelnia, **dodatki):
    return JsonResponse({"ok": True, "stan": stan(request, uczelnia), **dodatki})


def _do_zmiany(request, uczelnia, pk):
    o = get_object_or_404(OkolicznoscWygladu, pk=pk, uczelnia=uczelnia)
    if not moze_zmieniac(request.user, o.rodzaj):
        raise PermissionDenied
    return o


@require_POST
@konfigurator_wymagany
def konfigurator_okolicznosci_zapisz(request):
    uczelnia = _uczelnia(request)
    rodzaj = request.POST.get("rodzaj")
    if rodzaj not in _POLA:
        return JsonResponse(
            {"bledy": {"rodzaj": ["Nieznana okoliczność."]}}, status=400
        )
    if not moze_zmieniac(request.user, rodzaj):
        raise PermissionDenied

    zapisane = OkolicznoscWygladu.objects.filter(uczelnia=uczelnia, rodzaj=rodzaj)
    pk = request.POST.get("id", "")
    if rodzaj != Rodzaj.WLASNA:
        obiekt = zapisane.first()
    elif not pk:
        obiekt = None
    elif pk.isdecimal():
        obiekt = get_object_or_404(zapisane, pk=int(pk))
    else:
        raise Http404
    obiekt = obiekt or OkolicznoscWygladu(uczelnia=uczelnia, rodzaj=rodzaj)

    formularz = forms.modelform_factory(OkolicznoscWygladu, fields=_POLA[rodzaj])(
        request.POST, request.FILES, instance=obiekt
    )
    if not formularz.is_valid():
        return JsonResponse({"bledy": formularz.errors}, status=400)
    formularz.instance.zmienil = request.user
    obiekt = formularz.save()
    return _odpowiedz(request, uczelnia, id=obiekt.pk)


@require_POST
@konfigurator_wymagany
def konfigurator_okolicznosci_wylacz(request, pk):
    uczelnia = _uczelnia(request)
    o = _do_zmiany(request, uczelnia, pk)
    o.wlaczona = False
    o.zmienil = request.user
    o.save(update_fields=["wlaczona", "zmienil", "zmieniono"])
    return _odpowiedz(request, uczelnia)


@require_POST
@konfigurator_wymagany
def konfigurator_okolicznosci_usun(request, pk):
    """Tylko „Własna” — pozostałe rodzaje są zawsze, można je wyłączyć."""
    uczelnia = _uczelnia(request)
    o = _do_zmiany(request, uczelnia, pk)
    if o.rodzaj != Rodzaj.WLASNA:
        raise Http404
    o.delete()
    return _odpowiedz(request, uczelnia)
