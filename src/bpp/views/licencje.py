"""Publiczna strona z licencjami BPP i składników zewnętrznych (#1196)."""

from django.conf import settings
from django.http import FileResponse, Http404
from django.urls import reverse
from django.utils.translation import gettext
from django.views.generic import TemplateView

from bpp.licencje import licencja_bpp, spis_licencji
from bpp.seo import StronaSeo

NAZWA_PLIKU_SPISU = "THIRD_PARTY_LICENSES.txt"


class LicencjeView(TemplateView):
    template_name = "licencje/licencje.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["licencja_bpp"] = licencja_bpp()
        context["spis"] = spis_licencji()
        context["nazwa_pliku_spisu"] = NAZWA_PLIKU_SPISU
        tytul, sciezka = gettext("Licencje"), reverse("licencje")
        context["seo"] = StronaSeo(
            request=self.request,
            tytul=tytul,
            opis=gettext(
                "Licencja systemu BPP oraz licencje bibliotek i innych "
                "składników, z których korzysta serwis."
            ),
            sciezka=sciezka,
            okruszki=[(tytul, sciezka)],
        )
        return context


def licencje_txt(request):
    """``THIRD_PARTY_LICENSES.txt`` jako zwykły tekst (do pobrania)."""
    try:
        plik = open(settings.BPP_THIRD_PARTY_LICENSES_PATH, "rb")
    except FileNotFoundError as e:
        raise Http404("Brak pliku z licencjami składników zewnętrznych") from e
    # FileResponse zamyka plik po wysłaniu odpowiedzi.
    return FileResponse(
        plik,
        content_type="text/plain; charset=utf-8",
        filename=NAZWA_PLIKU_SPISU,
    )
