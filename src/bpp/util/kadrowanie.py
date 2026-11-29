"""Pole formularza na zdjęcie autora z opcjonalnym wyborem kadru.

Użycie w ``ModelForm`` (strona publiczna i admin)::

    class Meta:
        field_classes = {"zdjecie": ZdjecieAutoraField}
        widgets = {"zdjecie": ZdjecieZKadremInput}

Widget renderuje edytor kadru i ukryte pole ``<nazwa>-kadr``; szablon strony
musi wypisać ``{{ form.media }}`` (admin robi to sam). Puste pole kadru (brak
JS, „Kadruj automatycznie”, format nieobsługiwany przez przeglądarkę) oznacza
przycięcie centralne.
"""

from django import forms
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile

from bpp.util.obrazy import (
    KOMUNIKAT_ZLY_KADR,
    MAKS_ROZMIAR_PLIKU_ZDJECIA,
    Kadr,
    przetworz_zdjecie_autora,
)


def parsuj_kadr(wartosc):
    """Zamień ``"x,y,bok,obrot"`` z przeglądarki na ``Kadr``; puste → ``None``."""
    if not wartosc:
        return None
    try:
        x, y, bok, obrot = (int(v) for v in wartosc.split(","))
    except ValueError as e:
        # Nie-liczba albo zła liczba współrzędnych.
        raise ValidationError(KOMUNIKAT_ZLY_KADR) from e
    if bok <= 0 or obrot not in (0, 90, 180, 270):
        raise ValidationError(KOMUNIKAT_ZLY_KADR)
    return Kadr(x, y, bok, obrot)


class ZdjecieZKadremInput(forms.ClearableFileInput):
    template_name = "bpp/widgets/zdjecie_z_kadrem.html"

    class Media:
        css = {"all": ["bpp/css/kadrowanie-zdjecia.css"]}
        js = [forms.Script("bpp/js/kadrowanie-zdjecia.js", type="module")]

    @staticmethod
    def nazwa_kadru(name):
        return f"{name}-kadr"

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        context["widget"]["nazwa_kadru"] = self.nazwa_kadru(name)
        return context

    def value_from_datadict(self, data, files, name):
        plik = super().value_from_datadict(data, files, name)
        if isinstance(plik, UploadedFile):
            # Kadr dotyczy wyłącznie świeżo wgranego pliku — podróżuje z nim
            # do ``ZdjecieAutoraField.clean``.
            plik.kadr = data.get(self.nazwa_kadru(name), "")
        return plik


class ZdjecieAutoraField(forms.ImageField):
    """Świeżo wgrany plik → kwadrat WebP; niezmieniony przechodzi bez zmian."""

    widget = ZdjecieZKadremInput

    def clean(self, data, initial=None):
        plik = super().clean(data, initial)
        if not isinstance(plik, UploadedFile):
            return plik
        if plik.size > MAKS_ROZMIAR_PLIKU_ZDJECIA:
            raise ValidationError("Maksymalny rozmiar pliku zdjęcia to 5 MB.")
        kadr = parsuj_kadr(getattr(plik, "kadr", ""))
        return przetworz_zdjecie_autora(plik, nazwa=plik.name, kadr=kadr)
