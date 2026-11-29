"""Self-service edycja profilu autora (Faza 2, §3.8): biogram, zdjęcie
i linki do profili w serwisach zewnętrznych.

Zalogowany użytkownik powiązany z rekordem ``Autor`` edytuje TYLKO własny
biogram (Markdown/HTML + podgląd na żywo), zdjęcie oraz identyfikatory
profili WoS / Scopus / Google Scholar i adres profilu w portalu uczelni. Układ podstrony jest
globalny per-Uczelnia i tu niedostępny (zarządza nim administrator).
"""

from django import forms
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import UpdateView, View

from bpp.models import Autor
from bpp.util.biogram import renderuj_biogram
from bpp.util.identyfikatory import IdentyfikatoryProfiliFormMixin
from bpp.util.kadrowanie import ZdjecieAutoraField, ZdjecieZKadremInput
from bpp.wersjonowanie import zmiana_ze_strony

POLA_PROFILI_ZEWNETRZNYCH = (
    "wos_researcherid",
    "scopus_author_id",
    "google_scholar_id",
    "url_profilu_uczelni",
)


class AutorProfilForm(IdentyfikatoryProfiliFormMixin, forms.ModelForm):
    class Meta:
        model = Autor
        fields = [
            "zdjecie",
            "biogram",
            "biogram_format",
            *POLA_PROFILI_ZEWNETRZNYCH,
        ]
        # Walidacja, kadr i przetwarzanie zdjęcia: bpp.util.kadrowanie.
        field_classes = {"zdjecie": ZdjecieAutoraField}
        widgets = {"zdjecie": ZdjecieZKadremInput}


class WymagajAutoraMixin(LoginRequiredMixin):
    """Dostęp tylko dla zalogowanego użytkownika z powiązanym ``user.autor``.

    Anonim → przekierowanie na login (LoginRequiredMixin). Zalogowany bez
    powiązanego autora → przekierowanie na „Mój profil" z komunikatem.
    """

    def dispatch(self, request, *args, **kwargs):
        if (
            request.user.is_authenticated
            and getattr(request.user, "autor", None) is None
        ):
            messages.warning(
                request,
                "Twoje konto nie jest powiązane z autorem — nie ma czego edytować.",
            )
            return redirect("bpp:profil-uzytkownika")
        return super().dispatch(request, *args, **kwargs)


class ProfilEdycjaView(WymagajAutoraMixin, UpdateView):
    form_class = AutorProfilForm
    template_name = "bpp/profil_edycja.html"
    success_url = reverse_lazy("bpp:profil-uzytkownika")

    def get_object(self, queryset=None):
        return self.request.user.autor

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["pola_profili"] = POLA_PROFILI_ZEWNETRZNYCH
        return context

    def form_valid(self, form):
        messages.success(self.request, "Zapisano zmiany w profilu.")
        if not form.has_changed():
            return super().form_valid(form)
        zmienione = ", ".join(
            str(form.fields[pole].label) for pole in form.changed_data
        )
        with zmiana_ze_strony(
            self.request.user,
            self.object,
            f"Samodzielna edycja profilu przez stronę: {zmienione}.",
        ):
            return super().form_valid(form)


class ProfilBiogramPodgladView(WymagajAutoraMixin, View):
    """Serwerowy render podglądu biogramu (AJAX) — ten sam pipeline sanityzacji
    co przy zapisie, więc podgląd jest wierny i bezpieczny."""

    def post(self, request, *args, **kwargs):
        html = renderuj_biogram(
            request.POST.get("biogram", ""),
            request.POST.get("biogram_format", "md"),
        )
        return JsonResponse({"html": html})
