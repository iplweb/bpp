"""Constrainty z kluczem do rodzica w formsetach inline (Django 6.1).

Constraint, w którym występuje klucz do rodzica (np. „jeden identyfikator
danego typu na autora”), dotyczy całego formsetu, a nie pojedynczego wiersza.
Do Django 5.2 formularz wiersza takich constraintów nie sprawdzał. Od 6.1
(``BaseModelForm.validate_constraints``) porównuje każdy wiersz ze stanem bazy
SPRZED zapisu, więc odrzuca poprawne zmiany: usunięcie wiersza i dodanie
w jego miejsce nowego, zamknięcie okresu i otwarcie następnego.

Django koordynuje to między wierszami tylko dla unikalności bez warunku
(``BaseModelFormSet.validate_unique``). Reszta jest tutaj.
"""

from django.db import transaction
from django.db.models import Q, UniqueConstraint
from django.forms.models import InlineForeignKeyField


def _constrainty_z_polem(model, pole):
    """``UniqueConstraint`` modelu, w których polach jest klucz ``pole``."""
    return [
        c
        for c in model._meta.constraints
        if isinstance(c, UniqueConstraint) and pole in c.fields
    ]


class ConstraintyInlineFormMixin:
    """Formularz wiersza: pomija wyłącznie constrainty z kluczem do rodzica
    (jak Django 5.2); pozostałe sprawdza normalnie.

    Formset MUSI sprawdzić pominięte constrainty na stanie końcowym — przez
    ``ConstraintyInlineFormSetMixin`` albo własne ``clean`` — inaczej
    duplikat skończy się ``IntegrityError``.
    """

    def _get_validation_exclusions(self):
        wykluczone = super()._get_validation_exclusions()
        if getattr(self, "_pomijaj_klucz_rodzica", False):
            wykluczone |= {
                nazwa
                for nazwa, pole in self.fields.items()
                if isinstance(pole, InlineForeignKeyField)
            }
        return wykluczone

    def validate_constraints(self):
        self._pomijaj_klucz_rodzica = True
        try:
            super().validate_constraints()
        finally:
            self._pomijaj_klucz_rodzica = False


class NajpierwUsunFormSetMixin:
    """Najpierw usuwa zaznaczone wiersze, potem zapisuje zmienione.

    Django robi to w jednej pętli w kolejności wierszy, więc zmieniony wiersz
    potrafił zderzyć się z wierszem usuwanym dopiero po nim.
    """

    def _przed_zapisem_zmienionych(self, formularze):
        """Zwraca (iterator) zmienione formularze w kolejności zapisu."""
        return formularze

    def save_existing_objects(self, commit=True):
        # Kopia ``BaseModelFormSet.save_existing_objects`` z dwoma przebiegami.
        self.changed_objects = []
        self.deleted_objects = []
        if not self.initial_forms:
            return []

        forms_to_delete = self.deleted_forms
        istniejace = [
            form
            for form in self.initial_forms
            if form.instance._is_pk_set() and not form.instance._state.adding
        ]
        for form in istniejace:
            if form in forms_to_delete:
                self.deleted_objects.append(form.instance)
                self.delete_existing(form.instance, commit=commit)

        zmienione = [
            form
            for form in istniejace
            if form not in forms_to_delete and form.has_changed()
        ]
        if commit:
            zmienione = self._przed_zapisem_zmienionych(zmienione)

        saved_instances = []
        for form in zmienione:
            obj = form.instance
            self.changed_objects.append((obj, form.changed_data))
            saved_instances.append(self.save_existing(form, obj, commit=commit))
            if not commit:
                self.saved_forms.append(form)
        return saved_instances


class ConstraintyInlineFormSetMixin(NajpierwUsunFormSetMixin):
    """Pilnuje na stanie końcowym tego, co pomija ``ConstraintyInlineFormMixin``.

    - ``clean`` — wiersz kolidujący z wierszem w bazie, którego formularz nie
      pokazuje (np. dodanym w międzyczasie przez kogoś innego), to błąd
      walidacji. Kolizje między wierszami formularza: unikalność bez warunku
      sprawdza Django (``validate_unique``), z warunkiem — formset modelu.
    - zapis — w kolejności, w której żaden wiersz nie zderza się z jeszcze
      niezapisanym; przy zamianie „na krzyż” blokujący wiersz jest na chwilę
      zwalniany (wraca z tym samym kluczem głównym).
    """

    def _kolidujace(self, constraint, instancja):
        wartosci = {
            pole: getattr(instancja, instancja._meta.get_field(pole).attname)
            for pole in constraint.fields
        }
        return self.model._base_manager.filter(
            constraint.condition or Q(), **wartosci
        ).exclude(pk=instancja.pk)

    def clean(self):
        super().clean()
        if any(self.errors) or self.instance.pk is None:
            return
        w_formularzu = [f.instance.pk for f in self.forms if f.instance.pk is not None]
        usuwane = self.deleted_forms
        for form in self.forms:
            if form in usuwane or not form.has_changed():
                continue
            for constraint in _constrainty_z_polem(self.model, self.fk.name):
                spoza = self._kolidujace(constraint, form.instance)
                if spoza.exclude(pk__in=w_formularzu).exists():
                    # Komunikat (i warunek constraintu) — z Django.
                    constraint.validate(self.model, form.instance)

    def _blokujace(self, form, czekajace):
        """Klucze wierszy z ``czekajace``, z którymi zderzyłby się zapis."""
        inne = [f.instance.pk for f in czekajace if f is not form]
        return {
            pk
            for constraint in _constrainty_z_polem(self.model, self.fk.name)
            for pk in self._kolidujace(constraint, form.instance)
            .filter(pk__in=inne)
            .values_list("pk", flat=True)
        }

    def _przed_zapisem_zmienionych(self, formularze):
        czekajace = list(formularze)
        while czekajace:
            for form in czekajace:
                if not self._blokujace(form, czekajace):
                    break
            else:
                form = czekajace[0]
                self._zwolnij(self._blokujace(form, czekajace), czekajace)
            czekajace.remove(form)
            yield form

    def _zwolnij(self, klucze, czekajace):
        """Zamiana „na krzyż”: usuwa blokujące wiersze bez sygnałów — zapis
        ich formularzy, kilka linii dalej, wstawia je ponownie."""
        wiersze = self.model._base_manager.filter(pk__in=klucze)
        wiersze._raw_delete(wiersze.db)
        for form in czekajace:
            if form.instance.pk in klucze:
                form.instance._state.adding = True

    @transaction.atomic
    def save(self, commit=True):
        return super().save(commit=commit)
