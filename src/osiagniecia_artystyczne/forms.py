from dal import autocomplete, forward
from django import forms
from django.db.models import Q
from django.forms import BaseInlineFormSet, inlineformset_factory

from bpp.models import Dyscyplina_Naukowa
from bpp.util.constrainty_inline import (
    ConstraintyInlineFormMixin,
    ConstraintyInlineFormSetMixin,
)

from .models import (
    Osiagniecie_Artystyczne,
    Osiagniecie_Artystyczne_Autor,
    Osiagniecie_Artystyczne_Kolekcja,
    Osiagniecie_Artystyczne_Link,
    Osiagniecie_Artystyczne_Nagroda,
)

#: Dziedzina „sztuka” w kodach dyscyplin BPP (``8.1``, ``8.2``, ``8.3``).
PREFIKS_DYSCYPLIN_ARTYSTYCZNYCH = "8."


def dyscypliny_artystyczne():
    """Dyscypliny dziedziny sztuki; gdy uczelnia ich nie ma w słowniku —
    wszystkie widoczne (rodzaj osiągnięcia i tak pilnuje zgodności)."""
    widoczne = Dyscyplina_Naukowa.objects.filter(widoczna=True)
    artystyczne = widoczne.filter(kod__startswith=PREFIKS_DYSCYPLIN_ARTYSTYCZNYCH)
    return artystyczne if artystyczne.exists() else widoczne


def _kraj_widget():
    return autocomplete.ModelSelect2(url="osiagniecia_artystyczne:kraj-autocomplete")


class Osiagniecie_ArtystyczneForm(forms.ModelForm):
    """Pola formularza POL-on. Wspólny dla zgłoszenia i modułu redagowania."""

    class Meta:
        model = Osiagniecie_Artystyczne
        fields = [
            "tytul",
            "dyscyplina",
            "rodzaj",
            "typ",
            "rok_realizacji",
            "kraj_realizacji",
            "rok_upublicznienia",
            "kraj_upublicznienia",
            "zasieg",
            "nazwa_wydawcy",
            "charakterystyka",
            "widoczne_publicznie",
        ]
        widgets = {
            "tytul": forms.Textarea(attrs={"rows": 2}),
            "charakterystyka": forms.Textarea(attrs={"rows": 5}),
            "rodzaj": autocomplete.ModelSelect2(
                url="osiagniecia_artystyczne:rodzaj-autocomplete",
                forward=[forward.Field("dyscyplina")],
                attrs={"data-placeholder": "najpierw wybierz dyscyplinę"},
            ),
            "typ": autocomplete.ModelSelect2(
                url="osiagniecia_artystyczne:typ-autocomplete",
                forward=[forward.Field("rodzaj")],
                attrs={"data-placeholder": "najpierw wybierz rodzaj"},
            ),
            "kraj_realizacji": _kraj_widget(),
            "kraj_upublicznienia": _kraj_widget(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Wartość już zapisana w rekordzie zostaje do wyboru, nawet gdy
        # dyscyplinę ukryto albo zasięg zniknął ze słownika POL-on.
        instancja = self.instance
        self.fields["dyscyplina"].queryset = Dyscyplina_Naukowa.objects.filter(
            Q(pk__in=dyscypliny_artystyczne()) | Q(pk=instancja.dyscyplina_id)
        )
        zasieg = self.fields["zasieg"]
        zasieg.queryset = zasieg.queryset.filter(
            Q(aktualny=True) | Q(pk=instancja.zasieg_id)
        )


class AutorForm(ConstraintyInlineFormMixin, forms.ModelForm):
    class Meta:
        model = Osiagniecie_Artystyczne_Autor
        fields = ["autor", "typ_autora", "dyscyplina"]
        widgets = {
            "autor": autocomplete.ModelSelect2(url="bpp:public-autor-autocomplete"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["dyscyplina"].queryset = Dyscyplina_Naukowa.objects.filter(
            Q(widoczna=True) | Q(pk=self.instance.dyscyplina_id)
        )


class NagrodaForm(forms.ModelForm):
    class Meta:
        model = Osiagniecie_Artystyczne_Nagroda
        fields = ["nazwa_konkursu", "rok", "kraj", "instytucja", "charakterystyka"]
        widgets = {
            "kraj": _kraj_widget(),
            "charakterystyka": forms.Textarea(attrs={"rows": 2}),
        }


class KolekcjaForm(forms.ModelForm):
    class Meta:
        model = Osiagniecie_Artystyczne_Kolekcja
        fields = ["tytul_lub_miejsce", "kraj"]
        widgets = {"kraj": _kraj_widget()}


class LinkForm(forms.ModelForm):
    class Meta:
        model = Osiagniecie_Artystyczne_Link
        fields = ["adres", "opis"]


class AutorzyFormSet(ConstraintyInlineFormSetMixin, BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        autorzy = []
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get("DELETE"):
                continue
            autor = form.cleaned_data.get("autor")
            if autor is not None:
                if autor in autorzy:
                    raise forms.ValidationError(
                        f"Autor „{autor}” jest wpisany więcej niż raz."
                    )
                autorzy.append(autor)
        if not autorzy:
            raise forms.ValidationError("Podaj co najmniej jednego autora.")

    def _zostajace(self):
        """Wiersze do zapisu, w docelowej kolejności autorów: pole
        „Kolejność” (moduł redagowania), a bez niego — kolejność wierszy."""
        usuwane = set(map(id, self.deleted_forms))
        wiersze = [
            f
            for f in self.forms
            if id(f) not in usuwane
            and f.cleaned_data.get("autor") is not None
            and (f.instance.pk is not None or f.has_changed())
        ]
        return sorted(
            enumerate(wiersze),
            key=lambda para: (para[1].cleaned_data.get("kolejnosc", para[0]), para[0]),
        )

    def save(self, commit=True):
        """Zapis odporny na unikalność (rekord, autor): najpierw kasujemy
        usunięte wiersze i wiersze ze zmienionym autorem (te wracają niżej
        INSERT-em z tym samym kluczem, więc zachowują np. datę oświadczenia),
        dopiero potem zapisujemy — dzięki temu można zamienić autorów
        miejscami albo usunąć i dopisać tego samego autora."""
        if not commit:
            raise ValueError("Formset autorów zapisuje się tylko z commit=True.")
        model = self.model
        # Do komunikatu o zmianie w historii admina (jak w ``BaseModelFormSet``).
        self.new_objects, self.changed_objects, self.deleted_objects = [], [], []
        for form in self.deleted_forms:
            if form.instance.pk is not None:
                self.deleted_objects.append(form.instance)
                form.instance.delete()
        zostajace = [f for _, f in self._zostajace()]
        model.objects.filter(
            rekord=self.instance,
            pk__in=[
                f.instance.pk
                for f in zostajace
                if f.instance.pk is not None and "autor" in f.changed_data
            ],
        ).delete()
        wynik = []
        for numer, form in enumerate(zostajace):
            if form.instance.pk is None:
                self.new_objects.append(form.instance)
            elif form.has_changed():
                self.changed_objects.append((form.instance, form.changed_data))
            obj = form.save(commit=False)
            obj.rekord = self.instance
            obj.kolejnosc = numer
            obj.save()
            wynik.append(obj)
        return wynik


def _formset(model, form, extra, formset=BaseInlineFormSet, **kw):
    return inlineformset_factory(
        Osiagniecie_Artystyczne,
        model,
        form=form,
        formset=formset,
        extra=extra,
        can_delete=True,
        **kw,
    )


AutorzyInlineFormSet = _formset(
    Osiagniecie_Artystyczne_Autor, AutorForm, 1, formset=AutorzyFormSet
)
NagrodyInlineFormSet = _formset(Osiagniecie_Artystyczne_Nagroda, NagrodaForm, 0)
KolekcjeInlineFormSet = _formset(Osiagniecie_Artystyczne_Kolekcja, KolekcjaForm, 0)
LinkiInlineFormSet = _formset(Osiagniecie_Artystyczne_Link, LinkForm, 1)

#: (prefiks, klasa, nagłówek, opis) — kolejność sekcji w formularzu.
FORMSETY = (
    (
        "autorzy",
        AutorzyInlineFormSet,
        "Autorzy",
        "Kolejność wierszy to kolejność autorów.",
    ),
    (
        "nagrody",
        NagrodyInlineFormSet,
        "Nagrody i wyróżnienia",
        "Nagrody przyznane za to osiągnięcie (jeśli były).",
    ),
    (
        "kolekcje",
        KolekcjeInlineFormSet,
        "Prestiżowe kolekcje i miejsca o szczególnym znaczeniu dla kultury",
        "Kolekcje, do których trafiło dzieło, albo miejsca, w których je "
        "pokazano (jeśli dotyczy).",
    ),
    (
        "linki",
        LinkiInlineFormSet,
        "Materiały dodatkowe (np. rekord w repozytorium eRIKA)",
        "Adres rekordu w repozytorium ze zdjęciami, nagraniami, recenzjami.",
    ),
)


class UwagiForm(forms.Form):
    uwagi_zglaszajacego = forms.CharField(
        label="Uwagi dla redaktora",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
