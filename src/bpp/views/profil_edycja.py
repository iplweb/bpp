"""Self-service edycja profilu autora (Faza 2, §3.8): biogram, zdjęcie
i linki do profili w serwisach zewnętrznych.

Zalogowany użytkownik powiązany z rekordem ``Autor`` edytuje TYLKO własny
biogram (Markdown/HTML + podgląd na żywo), zdjęcie oraz identyfikatory
profili WoS / Scopus / Google Scholar i adres profilu w portalu uczelni. Układ podstrony jest
globalny per-Uczelnia i tu niedostępny (zarządza nim administrator).
"""

import base64

from django import forms
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.files.base import ContentFile
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import UpdateView, View

from bpp.models import Autor
from bpp.util.biogram import FORMAT_HTML, renderuj_biogram
from bpp.util.edytor_biogramu import BiogramField, BiogramFormMixin
from bpp.util.identyfikatory import IdentyfikatoryProfiliFormMixin
from bpp.util.kadrowanie import (
    ZdjecieAutoraField,
    ZdjecieAutoraFormMixin,
    ZdjecieZKadremInput,
)
from bpp.views.browse import AutorView
from bpp.wersjonowanie import zmiana_ze_strony

POLA_PROFILI_ZEWNETRZNYCH = (
    "wos_researcherid",
    "scopus_author_id",
    "google_scholar_id",
    "url_profilu_uczelni",
)


class ZdjecieForm(ZdjecieAutoraFormMixin, forms.ModelForm):
    class Meta:
        model = Autor
        fields = ["zdjecie"]
        # Walidacja, kadr i przetwarzanie zdjęcia: bpp.util.kadrowanie.
        field_classes = {"zdjecie": ZdjecieAutoraField}
        widgets = {"zdjecie": ZdjecieZKadremInput}


class BiogramForm(BiogramFormMixin, forms.ModelForm):
    biogram = BiogramField()

    class Meta:
        model = Autor
        fields = ["biogram"]


class ProfileZewnetrzneForm(IdentyfikatoryProfiliFormMixin, forms.ModelForm):
    class Meta:
        model = Autor
        fields = POLA_PROFILI_ZEWNETRZNYCH


#: Niezależne części strony: każda ma własny formularz i przycisk zapisu.
#: Klucz = wartość ukrytego pola ``sekcja`` i kotwica na stronie.
SEKCJE_PROFILU = {
    "zdjecie": ZdjecieForm,
    "biogram": BiogramForm,
    "profile": ProfileZewnetrzneForm,
}
#: Klucz sesji: sekcja, przy której po przekierowaniu pokazujemy „Zapisano”
#: (zwykły komunikat wyświetla się na górze strony, poza kadrem).
SESJA_ZAPISANO = "profil_edycja_zapisano"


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
    template_name = "bpp/profil_edycja.html"

    def get_object(self, queryset=None):
        # Świeża kopia: walidacja ModelForm zmienia obiekt w pamięci, a
        # ``request.user.autor`` służy też pozostałym częściom strony.
        return self._autor()

    def _autor(self):
        return Autor.objects.get(pk=self.request.user.autor.pk)

    def post(self, request, *args, **kwargs):
        self.sekcja = request.POST.get("sekcja")
        if self.sekcja not in SEKCJE_PROFILU:
            return HttpResponseBadRequest("Nieznana część profilu.")
        return super().post(request, *args, **kwargs)

    def get_form_class(self):
        return SEKCJE_PROFILU[self.sekcja]

    def get_context_data(self, **kwargs):
        # Wysłany z błędami formularz (``form``) zastępuje swoją sekcję;
        # pozostałe pokazują stan z bazy.
        wyslany = kwargs.get("form")
        # UpdateView bez ``form`` budowałby go sam, a GET nie ma sekcji.
        kwargs.setdefault("form", None)
        autor = self._autor()
        context = super().get_context_data(**kwargs)
        context["autor"] = autor
        context["formularze"] = {
            sekcja: wyslany
            if wyslany is not None and sekcja == self.sekcja
            else klasa(instance=autor)
            for sekcja, klasa in SEKCJE_PROFILU.items()
        }
        context["zapisano"] = self.request.session.pop(SESJA_ZAPISANO, None)
        return context

    def get_success_url(self):
        return f"{reverse('bpp:profil-edycja')}#{self.sekcja}"

    def form_valid(self, form):
        self.request.session[SESJA_ZAPISANO] = self.sekcja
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


class _ZdjeciePodgladu:
    """Niezapisane zdjęcie: szablon strony autora potrzebuje tylko ``url``."""

    def __init__(self, plik):
        dane = base64.b64encode(plik.read()).decode("ascii")
        self.url = f"data:image/webp;base64,{dane}"


@method_decorator(never_cache, name="dispatch")
class ProfilPodgladView(WymagajAutoraMixin, AutorView):
    """Podgląd własnej strony autora w nowym oknie — nic nie zapisuje.

    GET pokazuje stan zapisany, POST (przycisk „Podgląd strony” w jednej
    z części formularza) — stan z nałożonymi, niezapisanymi zmianami.
    Widoczność strony jak w ``AutorView``.
    """

    def get_object(self, queryset=None):
        return get_object_or_404(self.get_queryset(), pk=self.request.user.autor.pk)

    def get(self, request, *args, **kwargs):
        return self._pokaz(self.get_object())

    def post(self, request, *args, **kwargs):
        # JS dokłada do wysyłanej części pozostałe (bez JS jest tylko jedna).
        sekcje = request.POST.getlist("sekcja")
        if not sekcje or not set(sekcje) <= set(SEKCJE_PROFILU):
            return HttpResponseBadRequest("Nieznana część profilu.")
        # Formularze nakładają zmiany na ten sam, niezapisywany obiekt.
        autor = self.get_object()
        formularze = [
            SEKCJE_PROFILU[sekcja](request.POST, request.FILES, instance=autor)
            for sekcja in dict.fromkeys(sekcje)
        ]
        bledy = {}
        for form in formularze:
            bledy.update(form.errors)
        if bledy:
            # Walidacja zmieniła obiekt w pamięci — pokaż świeży.
            return self._pokaz(self.get_object(), bledy=bledy)
        for form in formularze:
            zdjecie = form.cleaned_data.get("zdjecie")
            if isinstance(zdjecie, ContentFile):
                autor.zdjecie = _ZdjeciePodgladu(zdjecie)
        return self._pokaz(
            autor, niezapisane=any(form.has_changed() for form in formularze)
        )

    def _pokaz(self, autor, **podglad):
        self.object = autor
        return self.render_to_response(
            self.get_context_data(
                object=autor, podglad_profilu={"jest": True, **podglad}
            )
        )


class ProfilBiogramPodgladView(WymagajAutoraMixin, View):
    """Serwerowy render podglądu biogramu (AJAX) — ten sam pipeline sanityzacji
    co przy zapisie, więc podgląd jest wierny i bezpieczny."""

    def post(self, request, *args, **kwargs):
        html = renderuj_biogram(request.POST.get("biogram", ""), FORMAT_HTML)
        return JsonResponse({"html": html})
