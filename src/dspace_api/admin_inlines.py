"""Inline'y DSpace osadzane w adminie uczelni (``bpp.admin.uczelnia``)."""

import logging

from django import forms
from django.contrib import admin, messages
from django.urls import reverse

from dspace_api.client import BLEDY_DSPACE
from dspace_api.models import Mapowanie_Pola_DSpace
from dspace_api.rejestr import kiedy, opis_bledu, rejestr_uczelni

logger = logging.getLogger(__name__)

OSTRZEZENIE_BEZ_REJESTRU = (
    "Nie udało się sprawdzić nazw pól w rejestrze metadanych DSpace ({powod}). "
    "Mapowanie pól zapisano bez tego sprawdzenia — upewnij się, że pola "
    "istnieją w DSpace, bo inaczej DSpace odrzuci wysyłkę rekordu."
)


class Mapowanie_Pola_DSpaceFormSet(forms.BaseInlineFormSet):
    #: Ustawiane przez ``Mapowanie_Pola_DSpaceInline.get_formset``.
    request = None

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        do_sprawdzenia = [
            f
            for f in self.forms
            if f.has_changed()
            and not self._should_delete_form(f)
            and f.cleaned_data.get("wlaczone")
            and f.cleaned_data.get("pole_dspace")
        ]
        if not do_sprawdzenia:
            return
        uczelnia = self.instance
        if uczelnia.pk is None or not (uczelnia.dspace_api_endpoint or "").strip():
            self._ostrzez("uczelnia nie ma zapisanego adresu API DSpace")
            return
        # Lista zapisana w bazie (pobrana przy zmianie danych połączenia
        # albo przyciskiem „Autoryzuj ponownie”); z DSpace tylko, gdy jej
        # jeszcze nie ma. Pola spoza listy NIE sprawdzamy na świeżo —
        # rejestr odświeża administrator, gdy doda pole w DSpace.
        try:
            rejestr = rejestr_uczelni(uczelnia)
        except BLEDY_DSPACE as e:
            logger.warning(
                "DSpace: nie udało się pobrać rejestru metadanych uczelni %s",
                uczelnia.pk,
                exc_info=True,
            )
            self._ostrzez(opis_bledu(e))
            return
        znane = set(rejestr.pola)
        for f in do_sprawdzenia:
            pole = f.cleaned_data["pole_dspace"]
            if pole not in znane:
                f.add_error(
                    "pole_dspace",
                    f"Pola „{pole}” nie ma w rejestrze metadanych DSpace tej "
                    f"uczelni (rejestr pobrano {kiedy(rejestr)}). Wybierz "
                    "istniejące pole albo dodaj je w DSpace (Rejestry → "
                    "Metadane) i odśwież rejestr przyciskiem „Autoryzuj "
                    "ponownie” w sekcji „Repozytorium DSpace”.",
                )

    def _ostrzez(self, powod):
        if self.request is not None:
            messages.warning(self.request, OSTRZEZENIE_BEZ_REJESTRU.format(powod=powod))


class Mapowanie_Pola_DSpaceInline(admin.TabularInline):
    model = Mapowanie_Pola_DSpace
    formset = Mapowanie_Pola_DSpaceFormSet
    fields = ["zrodlo", "pole_dspace", "wlaczone"]
    extra = 0
    verbose_name = "Mapowanie pola BPP → DSpace"
    verbose_name_plural = (
        "Mapowanie pól BPP → DSpace (puste = mapowanie domyślne dla wszystkich pól)"
    )
    classes = ("grp-collapse", "grp-open")

    class Media:
        # Select2 z admina Django (to samo, czego używa ``autocomplete_fields``);
        # kolejność jak w ``AutocompleteMixin.media``.
        js = (
            "admin/js/vendor/jquery/jquery.min.js",
            "admin/js/vendor/select2/select2.full.min.js",
            "admin/js/vendor/select2/i18n/pl.js",
            "admin/js/jquery.init.js",
            "dspace_api/dspace_metadatafield_picker.js",
        )
        css = {
            "screen": (
                "admin/css/vendor/select2/select2.min.css",
                "admin/css/autocomplete.css",
            )
        }

    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        widget = formset.form.base_fields["pole_dspace"].widget
        if obj is not None and obj.pk is not None:
            widget.attrs.update(
                {
                    "class": "dspace-metadatafield-picker",
                    "autocomplete": "off",
                    "data-metadatafields-url": reverse(
                        "admin:dspace_api_mapowanie_dspace_metadatafields"
                    )
                    + f"?uczelnia={obj.pk}",
                }
            )
        return type(formset.__name__, (formset,), {"request": request})
