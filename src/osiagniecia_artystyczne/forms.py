from dal import autocomplete, forward
from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory

from bpp.models import Dyscyplina_Naukowa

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
        self.fields["dyscyplina"].queryset = dyscypliny_artystyczne()
        zasieg = self.fields["zasieg"]
        zasieg.queryset = zasieg.queryset.filter(aktualny=True)


class AutorForm(forms.ModelForm):
    class Meta:
        model = Osiagniecie_Artystyczne_Autor
        fields = ["autor", "typ_autora", "dyscyplina"]
        widgets = {
            "autor": autocomplete.ModelSelect2(url="bpp:public-autor-autocomplete"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["dyscyplina"].queryset = Dyscyplina_Naukowa.objects.filter(
            widoczna=True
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


class AutorzyFormSet(BaseInlineFormSet):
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

    def save(self, commit=True):
        obiekty = super().save(commit=False)
        # Kolejność = kolejność wierszy formularza.
        numer = {
            id(form.instance): i
            for i, form in enumerate(self.forms)
            if form.cleaned_data and not form.cleaned_data.get("DELETE")
        }
        for obj in obiekty:
            obj.kolejnosc = numer.get(id(obj), obj.kolejnosc)
            if commit:
                obj.save()
        if commit:
            for obj in self.deleted_objects:
                obj.delete()
        return obiekty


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
