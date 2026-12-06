"""Admin: pliki PDF przesłane do importera (dostawca „Plik PDF”).

Importer zapisuje przesłane PDF-y na dysku (``pdf_storage``), bo odczyt idzie
w zadaniu w tle. Plików nikt nie kasuje sam — administrator decyduje tutaj,
co i kiedy usunąć: zaznaczone, starsze niż N dni, albo pliki importów już
zakończonych. Po skasowaniu pliku dokończony import niczego nie traci (dane
są w sesji); ponowne pobranie danych w tej sesji zgłosi brak pliku.
"""

from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.template.defaultfilters import filesizeformat
from django.template.response import TemplateResponse
from django.utils import timezone

from . import pdf_storage
from .models import ImportSession

#: Sesje, którym plik PDF nie jest już potrzebny.
STATUSY_ZAKONCZONE = {
    ImportSession.Status.COMPLETED,
    ImportSession.Status.CANCELLED,
    ImportSession.Status.IMPORT_FAILED,
}

DOMYSLNIE_DNI = 30


def _niepotrzebny(plik) -> bool:
    """Plik bez sesji albo wszystkie jego sesje zakończone."""
    return all(s.status in STATUSY_ZAKONCZONE for s in plik.sesje)


def _do_skasowania(request, pliki):
    """Klucze plików wybranych akcją z formularza (``None`` = zła akcja)."""
    akcja = request.POST.get("akcja")
    if akcja == "zaznaczone":
        wybrane = set(request.POST.getlist("plik"))
        return [p.hex for p in pliki if p.hex in wybrane]
    if akcja == "starsze":
        try:
            dni = int(request.POST.get("dni", ""))
        except ValueError:
            return None
        if dni < 0:
            return None
        granica = timezone.now() - timedelta(days=dni)
        return [p.hex for p in pliki if p.zmieniony < granica]
    if akcja == "zakonczone":
        return [p.hex for p in pliki if _niepotrzebny(p)]
    return None


def pliki_pdf_view(model_admin, request):
    if not model_admin.has_view_permission(request):
        raise PermissionDenied
    mozna_kasowac = model_admin.has_delete_permission(request)

    pobierz = request.GET.get("pobierz")
    if pobierz:
        sciezka = pdf_storage.sciezka_pdf(f"{pobierz}/plik.pdf")
        if sciezka is None:
            raise Http404("Nie ma takiego pliku.")
        nazwa = next(
            (p.nazwa for p in pdf_storage.lista_plikow() if p.hex == pobierz),
            f"{pobierz}.pdf",
        )
        return FileResponse(open(sciezka, "rb"), as_attachment=True, filename=nazwa)

    pliki = pdf_storage.lista_plikow()
    for plik in pliki:
        for sesja in plik.sesje:
            sesja.zakonczona = sesja.status in STATUSY_ZAKONCZONE

    if request.method == "POST":
        if not mozna_kasowac:
            raise PermissionDenied
        hexy = _do_skasowania(request, pliki)
        if hexy is None:
            messages.error(request, "Nieznana akcja albo błędna liczba dni.")
        elif not hexy:
            messages.info(request, "Żaden plik nie pasuje — nic nie skasowano.")
        else:
            liczba, bajty = pdf_storage.usun_pliki(hexy)
            messages.success(
                request,
                f"Skasowano plików: {liczba} ({filesizeformat(bajty)}).",
            )
        return HttpResponseRedirect(request.path)

    context = {
        **model_admin.admin_site.each_context(request),
        "opts": model_admin.model._meta,
        "title": "Pliki PDF przesłane do importera",
        "pliki": pliki,
        "laczny_rozmiar": sum(p.rozmiar for p in pliki),
        "liczba_niepotrzebnych": sum(1 for p in pliki if _niepotrzebny(p)),
        "mozna_kasowac": mozna_kasowac,
        "domyslnie_dni": DOMYSLNIE_DNI,
        "katalog": pdf_storage.katalog_pdf(),
    }
    return TemplateResponse(
        request, "admin/importer_publikacji/pliki_pdf.html", context
    )
