"""Self-service edycja profilu autora (Faza 2, §3.8): biogram, zdjęcie,
telefon i linki do profili w serwisach zewnętrznych.

Zalogowany użytkownik powiązany z rekordem ``Autor`` edytuje TYLKO własny
biogram, zdjęcie, telefon (FD#667) oraz identyfikatory w serwisach ze słownika
typów identyfikatorów (FD#708: Web of Science, Scopus, Google Scholar, portal
uczelni, Most Wiedzy…). Układ podstrony jest globalny per-Uczelnia i tu
niedostępny (zarządza nim administrator).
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
from django.utils.functional import cached_property
from django.views.decorators.cache import never_cache
from django.views.generic import UpdateView, View

from bpp.models import Autor, Identyfikator_Autora, Typ_Identyfikatora_Autora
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
from bpp.util.kadrowanie import (
    ZdjecieAutoraField,
    ZdjecieAutoraFormMixin,
    ZdjecieZKadremInput,
)
from bpp.views.browse import AutorView
from bpp.wersjonowanie import zmiana_ze_strony

PREFIKS_POLA_IDENTYFIKATORA = "identyfikator_"


class IdentyfikatoryZeSlownikaFormMixin:
    """Po jednym polu na każdy typ ze słownika „Typy identyfikatorów autorów”
    (FD#708). Pusta wartość usuwa identyfikator autora w tym serwisie.

    Wpisy systemowe (ORCID, PBN, …) pomijamy — ich wartości są w polach
    autora i autor ich tu nie zmienia."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.typy_identyfikatorow = list(
            Typ_Identyfikatora_Autora.objects.filter(klucz_systemowy__isnull=True)
        )
        obecne = {}
        if self.instance.pk is not None:
            obecne = {
                i.typ_id: i.wartosc
                for i in Identyfikator_Autora.objects.filter(autor=self.instance)
            }
        for typ in self.typy_identyfikatorow:
            self.fields[self._nazwa_pola(typ)] = forms.CharField(
                label=typ.nazwa,
                required=False,
                max_length=1024,
                initial=obecne.get(typ.pk, ""),
                help_text=typ.podpowiedz or "Można wkleić cały adres profilu.",
            )

    @staticmethod
    def _nazwa_pola(typ):
        return f"{PREFIKS_POLA_IDENTYFIKATORA}{typ.pk}"

    @property
    def pola_identyfikatorow(self):
        return [self._nazwa_pola(typ) for typ in self.typy_identyfikatorow]

    def _pominiete_w_danych(self, nazwa):
        """Pola nie ma w wysłanych danych (np. strona otwarta przed dodaniem
        typu) — identyfikator zostaje bez zmian, jak pola modelu."""
        pole = self.fields[nazwa]
        return pole.widget.value_omitted_from_data(
            self.data, self.files, self.add_prefix(nazwa)
        )

    @cached_property
    def changed_data(self):
        # Pole pominięte w danych nie jest zmianą (inaczej „zmieniłby się”
        # każdy identyfikator, którego strona nie wysłała).
        return [
            nazwa
            for nazwa in super().changed_data
            if nazwa not in self.pola_identyfikatorow
            or not self._pominiete_w_danych(nazwa)
        ]

    def clean(self):
        cleaned_data = super().clean()
        for typ in self.typy_identyfikatorow:
            nazwa = self._nazwa_pola(typ)
            if self._pominiete_w_danych(nazwa) or nazwa not in cleaned_data:
                continue
            wartosc = typ.normalizuj(cleaned_data[nazwa])
            try:
                typ.waliduj_wartosc(wartosc)
            except forms.ValidationError as e:
                self.add_error(nazwa, e)
                continue
            cleaned_data[nazwa] = wartosc
        return cleaned_data

    def _wartosci_identyfikatorow(self):
        """``{typ: wartość po normalizacji}`` — puste = do usunięcia."""
        wynik = {}
        for typ in self.typy_identyfikatorow:
            nazwa = self._nazwa_pola(typ)
            if self._pominiete_w_danych(nazwa):
                wartosc = self.fields[nazwa].initial
            else:
                wartosc = self.cleaned_data.get(nazwa)
            wynik[typ] = typ.normalizuj(wartosc)
        return wynik

    def identyfikatory_z_formularza(self):
        """Niezapisane ``Identyfikator_Autora`` z wartości formularza."""
        return [
            Identyfikator_Autora(autor=self.instance, typ=typ, wartosc=wartosc)
            for typ, wartosc in self._wartosci_identyfikatorow().items()
            if wartosc
        ]

    def zapisz_identyfikatory(self):
        for typ, wartosc in self._wartosci_identyfikatorow().items():
            if self._pominiete_w_danych(self._nazwa_pola(typ)):
                continue
            if wartosc:
                Identyfikator_Autora.objects.update_or_create(
                    autor=self.instance, typ=typ, defaults={"wartosc": wartosc}
                )
            else:
                Identyfikator_Autora.objects.filter(
                    autor=self.instance, typ=typ
                ).delete()

    def save(self, commit=True):
        instance = super().save(commit=commit)
        if commit:
            self.zapisz_identyfikatory()
        return instance


class ProfilForm(
    IdentyfikatoryZeSlownikaFormMixin,
    ZdjecieAutoraFormMixin,
    BiogramFormMixin,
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
        context["pola_profili"] = context["form"].pola_identyfikatorow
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
        autor.__dict__["identyfikatory_do_wyswietlenia"] = (
            form.identyfikatory_z_formularza()
        )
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
