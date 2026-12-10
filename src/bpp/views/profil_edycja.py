"""Self-service edycja profilu autora (Faza 2, §3.8): biogram, zdjęcie,
telefon i linki do profili w serwisach zewnętrznych.

Zalogowany użytkownik powiązany z rekordem ``Autor`` edytuje TYLKO własny
biogram, zdjęcie, telefon (FD#667) oraz identyfikatory profili WoS / Scopus / Google Scholar
i adres profilu w portalu uczelni. Układ podstrony jest globalny per-Uczelnia i tu niedostępny (zarządza nim administrator).
"""

import base64

from django import forms
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.files.base import ContentFile
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import UpdateView, View

from bpp.models import Autor
from bpp.permissions import (
    KOMUNIKAT_AUTOR_NIEPOTWIERDZONY,
    autor_czeka_na_potwierdzenie,
)
from bpp.util.biogram import FORMAT_HTML, renderuj_biogram
from bpp.util.edytor_biogramu import (
    BiogramField,
    BiogramFormMixin,
    TytulBiogramuInput,
)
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


class ProfilForm(
    ZdjecieAutoraFormMixin,
    BiogramFormMixin,
    IdentyfikatoryProfiliFormMixin,
    forms.ModelForm,
):
    """Cały profil w jednym formularzu — każdy przycisk zapisuje wszystko."""

    biogram = BiogramField()

    class Meta:
        model = Autor
        fields = [
            "zdjecie",
            "biogram_tytul",
            "biogram",
            "telefon",
            *POLA_PROFILI_ZEWNETRZNYCH,
        ]
        help_texts = {
            "telefon": "Np. +48 81 448 60 00. Kto widzi numer na Twojej "
            "podstronie, ustala administrator w ustawieniach uczelni. Zostaw "
            "puste, żeby go nie pokazywać.",
        }
        # Walidacja, kadr i przetwarzanie zdjęcia: bpp.util.kadrowanie.
        field_classes = {"zdjecie": ZdjecieAutoraField}
        widgets = {
            "zdjecie": ZdjecieZKadremInput,
            "biogram_tytul": TytulBiogramuInput,
        }


#: Części strony (kotwice). Wartość ``zapisz`` mówi tylko, przy którym
#: przycisku pokazać „Zapisano” — zapisywane jest zawsze wszystko.
SEKCJE_PROFILU = ("zdjecie", "biogram", "kontakt", "profile")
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
        # Gdy uczelnia wymaga potwierdzenia, powiązanie dobrane automatycznie
        # (po e-mailu albo imieniu i nazwisku) nie daje praw do strony autora
        # — dopiero potwierdzone przez administratora kont.
        if request.user.is_authenticated and autor_czeka_na_potwierdzenie(
            request.user, request
        ):
            messages.warning(request, KOMUNIKAT_AUTOR_NIEPOTWIERDZONY)
            return redirect("bpp:profil-uzytkownika")
        return super().dispatch(request, *args, **kwargs)


class ProfilEdycjaView(WymagajAutoraMixin, UpdateView):
    form_class = ProfilForm
    template_name = "bpp/profil_edycja.html"

    def get_object(self, queryset=None):
        # Świeża kopia: walidacja ModelForm zmienia obiekt w pamięci, a
        # ``request.user.autor`` służy też pozostałym częściom strony.
        return self._autor()

    def _autor(self):
        return Autor.objects.get(pk=self.request.user.autor.pk)

    @property
    def _przez_fetch(self):
        """Wysłane przez JS: błędy pokazujemy bez przeładowania strony, żeby
        nie zgubić wybranego pliku ze zdjęciem."""
        return self.request.headers.get("X-Requested-With") == "XMLHttpRequest"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Zapisany stan — ``object`` może nieść zmiany z błędnego formularza.
        context["autor"] = self._autor()
        context["pola_profili"] = POLA_PROFILI_ZEWNETRZNYCH
        context["zapisano"] = self.request.session.pop(SESJA_ZAPISANO, None)
        return context

    def get_success_url(self):
        return f"{reverse('bpp:profil-edycja')}#{self._sekcja()}"

    def _sekcja(self):
        sekcja = self.request.POST.get("zapisz")
        return sekcja if sekcja in SEKCJE_PROFILU else SEKCJE_PROFILU[0]

    def form_invalid(self, form):
        if not self._przez_fetch:
            return super().form_invalid(form)
        return JsonResponse(
            {
                "podsumowanie": render_to_string(
                    "bpp/_profil_bledy.html", {"form": form}
                ),
                # Nie wprost: ErrorList serializuje się jako pusta lista.
                "pola": {pole: list(bledy) for pole, bledy in form.errors.items()},
            },
            status=422,
        )

    def form_valid(self, form):
        self.request.session[SESJA_ZAPISANO] = self._sekcja()
        odpowiedz = self._zapisz(form)
        if self._przez_fetch:
            return JsonResponse({"adres": odpowiedz.url})
        return odpowiedz

    def _zapisz(self, form):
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
    """Podgląd własnej strony autora w okienku na stronie — nic nie zapisuje.

    GET pokazuje stan zapisany, POST (przycisk „Podgląd strony” formularza) —
    stan z nałożonymi, niezapisanymi zmianami.
    Widoczność strony jak w ``AutorView``.
    """

    def get_object(self, queryset=None):
        return get_object_or_404(self.get_queryset(), pk=self.request.user.autor.pk)

    def get(self, request, *args, **kwargs):
        return self._pokaz(self.get_object())

    def post(self, request, *args, **kwargs):
        # Formularz nakłada zmiany na obiekt, którego nie zapisujemy.
        autor = self.get_object()
        form = ProfilForm(request.POST, request.FILES, instance=autor)
        if not form.is_valid():
            # Walidacja zmieniła obiekt w pamięci — pokaż świeży.
            return self._pokaz(self.get_object(), bledy=form.errors)
        if isinstance(form.cleaned_data.get("zdjecie"), ContentFile):
            autor.zdjecie = _ZdjeciePodgladu(form.cleaned_data["zdjecie"])
        return self._pokaz(autor, niezapisane=form.has_changed())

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
