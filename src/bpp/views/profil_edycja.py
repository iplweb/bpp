"""Self-service edycja profilu autora (Faza 2, §3.8): biogram, zdjęcie
i linki do profili w serwisach zewnętrznych.

Zalogowany użytkownik powiązany z rekordem ``Autor`` edytuje TYLKO własny
biogram (Markdown/HTML + podgląd na żywo), zdjęcie oraz identyfikatory
profili WoS / Scopus / Google Scholar i adres profilu w portalu uczelni. Układ podstrony jest
globalny per-Uczelnia i tu niedostępny (zarządza nim administrator).

Administrator (superużytkownik) może tym samym formularzem edytować profil
dowolnego autora — adresy z ``pk`` autora.
"""

from django import forms
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import UploadedFile
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.generic import UpdateView, View

from bpp.models import Autor
from bpp.util.biogram import renderuj_biogram
from bpp.util.identyfikatory import IdentyfikatoryProfiliFormMixin
from bpp.util.obrazy import MAKS_ROZMIAR_PLIKU_ZDJECIA, przetworz_zdjecie_autora
from bpp.views.browse import AutorView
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

    def clean_zdjecie(self):
        """Waliduj rozmiar i przeskaluj świeżo wgrane zdjęcie (kwadrat WebP).

        Reużycie tej samej logiki co w adminie — jeden punkt prawdy dla
        przetwarzania zdjęcia. Niezmieniony plik przechodzi bez przetwarzania.
        """
        plik = self.cleaned_data.get("zdjecie")
        if not isinstance(plik, UploadedFile):
            return plik
        if plik.size > MAKS_ROZMIAR_PLIKU_ZDJECIA:
            raise forms.ValidationError("Maksymalny rozmiar pliku zdjęcia to 5 MB.")
        return przetworz_zdjecie_autora(plik, nazwa=plik.name)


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


class EdytowanyAutorMixin(WymagajAutoraMixin):
    """Autor, którego profil edytujemy: własny albo — z ``pk`` w adresie,
    tylko dla superużytkownika — dowolny."""

    def dispatch(self, request, *args, **kwargs):
        pk = kwargs.get("pk")
        if pk is None or not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        if not request.user.is_superuser:
            raise PermissionDenied
        # Z pominięciem WymagajAutoraMixin: administrator nie musi mieć
        # własnego powiązanego autora.
        return super(WymagajAutoraMixin, self).dispatch(request, *args, **kwargs)

    @property
    def cudzy_profil(self):
        return "pk" in self.kwargs

    def get_edytowany_autor(self):
        if self.cudzy_profil:
            return get_object_or_404(Autor, pk=self.kwargs["pk"])
        return self.request.user.autor

    def adres_profilu(self, nazwa):
        """Adres widoku ``nazwa`` dla edytowanego autora."""
        if self.cudzy_profil:
            return reverse(f"bpp:{nazwa}-autora", args=[self.kwargs["pk"]])
        return reverse(f"bpp:{nazwa}")


class ProfilEdycjaView(EdytowanyAutorMixin, UpdateView):
    form_class = AutorProfilForm
    template_name = "bpp/profil_edycja.html"

    def get_object(self, queryset=None):
        return self.get_edytowany_autor()

    def get_success_url(self):
        if self.cudzy_profil:
            return reverse("bpp:browse_autor", args=[self.object.pk])
        return reverse("bpp:profil-uzytkownika")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["pola_profili"] = POLA_PROFILI_ZEWNETRZNYCH
        context["cudzy_profil"] = self.cudzy_profil
        context["url_powrotu"] = self.get_success_url()
        context["url_podgladu"] = self.adres_profilu("profil-podglad")
        context["url_podgladu_biogramu"] = self.adres_profilu("profil-biogram-podglad")
        return context

    def form_invalid(self, form):
        pola = ", ".join(
            str(form.fields[pole].label) for pole in form.errors if pole in form.fields
        )
        komunikat = "Nie zapisano zmian w profilu — popraw błędy w formularzu"
        messages.error(
            self.request, f"{komunikat}: {pola}." if pola else f"{komunikat}."
        )
        return super().form_invalid(form)

    def form_valid(self, form):
        messages.success(self.request, "Zapisano zmiany w profilu.")
        if not form.has_changed():
            return super().form_valid(form)
        zmienione = ", ".join(
            str(form.fields[pole].label) for pole in form.changed_data
        )
        rodzaj = (
            "Edycja profilu przez administratora na stronie"
            if self.cudzy_profil
            else "Samodzielna edycja profilu przez stronę"
        )
        with zmiana_ze_strony(
            self.request.user,
            self.object,
            f"{rodzaj}: {zmienione}.",
        ):
            return super().form_valid(form)


class ProfilPodgladView(EdytowanyAutorMixin, AutorView):
    """Podgląd strony autora z NIEZAPISANYMI wartościami formularza edycji.

    Formularz wysyła tu swoje dane (``formaction``) do panelu na stronie
    edycji albo do nowej karty. Wartości trafiają tylko na obiekt w pamięci —
    nic nie jest zapisywane. Nowo wybrane zdjęcie pomijamy: plik istnieje
    dopiero po zapisie, podgląd pokazuje dotychczasowe.
    """

    http_method_names = ["get", "post", "head", "options"]
    template_name = "bpp/profil_podglad.html"

    def get(self, request, *args, **kwargs):
        # Odświeżenie/wklejenie adresu: bez danych formularza nie ma podglądu.
        return redirect(self.adres_profilu("profil-edycja"))

    def post(self, request, *args, **kwargs):
        self.object = self.get_edytowany_autor()
        form = AutorProfilForm(request.POST, instance=self.object)
        # Pole poza formularzem nie ruszy ani pliku, ani „wyczyść zdjęcie”.
        del form.fields["zdjecie"]
        if not form.is_valid():
            return render(request, "bpp/profil_podglad_bledy.html", {"form": form})
        return self.render_to_response(self.get_context_data(object=self.object))


class ProfilBiogramPodgladView(EdytowanyAutorMixin, View):
    """Serwerowy render podglądu biogramu (AJAX) — ten sam pipeline sanityzacji
    co przy zapisie, więc podgląd jest wierny i bezpieczny."""

    def post(self, request, *args, **kwargs):
        html = renderuj_biogram(
            request.POST.get("biogram", ""),
            request.POST.get("biogram_format", "md"),
        )
        return JsonResponse({"html": html})
