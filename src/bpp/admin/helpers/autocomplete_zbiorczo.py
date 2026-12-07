"""Wybrane pozycje widżetów autocomplete — jedno zapytanie na formset.

Widżet ``autocomplete.ModelSelect2`` (django-autocomplete-light) renderuje
tylko WYBRANĄ pozycję (``<option selected>``), ale żeby poznać jej etykietę,
w każdym wierszu formsetu osobno pyta bazę:
``queryset.filter(pk__in=[wybrana])``. W formularzu publikacji z 25 autorami
to po jednym zapytaniu na wiersz dla autora, jednostki i dyscypliny.

``ModelSelect2Zbiorczo`` + ``AutocompleteZbiorczoFormSetMixin`` zbierają
wybrane wartości ze wszystkich wierszy formsetu i czytają je jednym
zapytaniem na pole — tym samym querysetem pola, więc wynik (także to, co
queryset odfiltrowuje) i wyrenderowany HTML są takie same jak dotąd.
Walidacja idzie dalej przez ``queryset`` pola, bez zmian.
"""

from dal import autocomplete
from django.core.exceptions import ValidationError
from django.forms import ModelChoiceField


class WybranePozycjeFormsetu:
    """Obiekty wybrane w jednym polu we wszystkich wierszach formsetu.

    Czyta je leniwie, przy renderowaniu pierwszego widżetu — wtedy wszystkie
    formularze formsetu już istnieją.
    """

    def __init__(self, formset, nazwa_pola):
        self.formset = formset
        self.nazwa_pola = nazwa_pola
        self._odczytane = None

    def _odczytaj(self, pole):
        klucz_glowny = pole.queryset.model._meta.pk
        wartosci = set()
        for form in self.formset.forms:
            if self.nazwa_pola not in form.fields:
                continue
            wartosc = form[self.nazwa_pola].value()
            if wartosc in pole.empty_values:
                continue
            try:
                klucz_glowny.to_python(wartosc)
            except ValidationError:
                # Wartość, której nie da się użyć w ``pk__in`` (np. śmieci
                # z POST-a). Widżet tego wiersza wróci do zwykłego
                # zachowania django-autocomplete-light.
                continue
            wartosci.add(str(wartosc))

        obiekty = {}
        if wartosci:
            for obiekt in pole.queryset.filter(pk__in=wartosci):
                obiekty[str(obiekt.pk)] = obiekt
        return wartosci, obiekty

    def dla(self, pole, wybrane):
        """Lista obiektów dla ``wybrane`` albo ``None``, gdy nie wszystkie
        wartości zostały odczytane zbiorczo."""
        if self._odczytane is None:
            self._odczytane = self._odczytaj(pole)
        sprawdzone, obiekty = self._odczytane
        if not all(pk in sprawdzone for pk in wybrane):
            return None
        # Wartość spoza querysetu pola (np. usunięta) — jak w filtrze dal:
        # nie ma jej na liście.
        return [obiekty[pk] for pk in wybrane if pk in obiekty]


class ModelSelect2Zbiorczo(autocomplete.ModelSelect2):
    """``ModelSelect2``, który bierze wybraną pozycję z odczytu zbiorczego.

    Bez podpiętego odczytu (formularz poza formsetem, ``empty_form``)
    działa dokładnie jak ``ModelSelect2``.
    """

    wybrane_pozycje = None

    def filter_choices_to_render(self, selected_choices):
        wybrane = [c for c in selected_choices if c]
        if self.wybrane_pozycje is not None and wybrane:
            pole = self.choices.field
            obiekty = self.wybrane_pozycje.dla(pole, wybrane)
            if obiekty is not None:
                # Te same pozycje, które dałby ``ModelChoiceIterator`` po
                # przefiltrowaniu querysetu: pusta etykieta + wybrane.
                pozycje = []
                if pole.empty_label is not None:
                    pozycje.append(("", pole.empty_label))
                pozycje.extend(self.choices.choice(obiekt) for obiekt in obiekty)
                self.choices = pozycje
                return
        super().filter_choices_to_render(selected_choices)


class AutocompleteZbiorczoFormSetMixin:
    """Mixin formsetu: wybrane pozycje autocomplete jednym zapytaniem.

    Działa dla pól z ``pola_autocomplete_zbiorczo``, których widżet to
    ``ModelSelect2Zbiorczo``. Odczyt idzie querysetem pola z pierwszego
    wiersza, więc te pola nie mogą mieć querysetu zależnego od wiersza.
    """

    pola_autocomplete_zbiorczo = ()

    def _construct_form(self, i, **kwargs):
        form = super()._construct_form(i, **kwargs)
        if not hasattr(self, "_wybrane_pozycje"):
            self._wybrane_pozycje = {
                nazwa: WybranePozycjeFormsetu(self, nazwa)
                for nazwa in self.pola_autocomplete_zbiorczo
            }
        for nazwa, wybrane_pozycje in self._wybrane_pozycje.items():
            pole = form.fields.get(nazwa)
            if not isinstance(pole, ModelChoiceField):
                continue
            if isinstance(pole.widget, ModelSelect2Zbiorczo):
                pole.widget.wybrane_pozycje = wybrane_pozycje
        return form
