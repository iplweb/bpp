"""Pole formularza na zdjęcie autora z opcjonalnym wyborem kadru.

Użycie w ``ModelForm`` (strona publiczna i admin)::

    class Meta:
        field_classes = {"zdjecie": ZdjecieAutoraField}
        widgets = {"zdjecie": ZdjecieZKadremInput}

razem z ``ZdjecieAutoraFormMixin``, który przechowuje oryginał do późniejszej
zmiany kadru.

Widget renderuje edytor kadru i ukryte pole ``<nazwa>-kadr``; szablon strony
musi wypisać ``{{ form.media }}`` (admin robi to sam). Puste pole kadru (brak
JS, „Kadruj automatycznie”, format nieobsługiwany przez przeglądarkę) oznacza
przycięcie centralne.
"""

from django import forms
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.urls import reverse

from bpp.models.oryginal_zdjecia import OryginalZdjeciaAutora
from bpp.util.obrazy import (
    KOMUNIKAT_ZLY_KADR,
    MAKS_ROZMIAR_PLIKU_ZDJECIA,
    Kadr,
    proporcja_kadru,
    przetworz_zdjecie_autora,
    przygotuj_oryginal,
)


def parsuj_kadr(wartosc):
    """Zamień kadr z przeglądarki na ``Kadr``; puste → ``None``.

    Dwa formaty: ``"x,y,bok,obrot"`` (kwadrat — także wszystkie kadry
    zapisane, zanim doszedł kadr portretowy) i ``"x,y,szerokosc,wysokosc,obrot"``
    (portret 3:4).
    """
    if not wartosc:
        return None
    try:
        liczby = [int(v) for v in wartosc.split(",")]
    except ValueError as e:
        raise ValidationError(KOMUNIKAT_ZLY_KADR) from e
    if len(liczby) == 4:
        x, y, bok, obrot = liczby
        wysokosc = None
    elif len(liczby) == 5:
        x, y, bok, wysokosc, obrot = liczby
    else:
        raise ValidationError(KOMUNIKAT_ZLY_KADR)
    if bok <= 0 or (wysokosc is not None and wysokosc <= 0):
        raise ValidationError(KOMUNIKAT_ZLY_KADR)
    if obrot not in (0, 90, 180, 270):
        raise ValidationError(KOMUNIKAT_ZLY_KADR)
    kadr = Kadr(x, y, bok, obrot, wysokosc)
    if proporcja_kadru(kadr) is None:
        raise ValidationError(KOMUNIKAT_ZLY_KADR)
    return kadr


def zapis_kadru(kadr):
    """Odwrotność ``parsuj_kadr``; kwadrat zawsze w krótszym formacie."""
    if kadr is None:
        return ""
    if kadr.wysokosc is None or kadr.wysokosc == kadr.bok:
        liczby = (kadr.x, kadr.y, kadr.bok, kadr.obrot)
    else:
        liczby = (kadr.x, kadr.y, kadr.bok, kadr.wysokosc, kadr.obrot)
    return ",".join(str(int(v)) for v in liczby)


class KadrZapisanego(str):
    """Surowy kadr dla zdjęcia już zapisanego (wysłany bez nowego pliku)."""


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
        widget = context["widget"]
        widget["nazwa_kadru"] = self.nazwa_kadru(name)
        autor = getattr(value, "instance", None)
        if widget.get("is_initial") and autor is not None and autor.pk:
            oryginal = OryginalZdjeciaAutora.objects.dla_autora(autor)
            widget["adres_oryginalu"] = reverse(
                "bpp:oryginal-zdjecia-autora", args=[autor.pk]
            )
            widget["kadr_zapisany"] = oryginal.kadr if oryginal else ""
        return context

    def value_from_datadict(self, data, files, name):
        plik = super().value_from_datadict(data, files, name)
        kadr = data.get(self.nazwa_kadru(name), "")
        if isinstance(plik, UploadedFile):
            # Kadr podróżuje z plikiem do ``ZdjecieAutoraField.clean``.
            plik.kadr = kadr
        elif plik is None and kadr:
            # Bez nowego pliku (i bez „Wyczyść”) — nowy kadr zapisanego zdjęcia.
            return KadrZapisanego(kadr)
        return plik


class ZdjecieAutoraField(forms.ImageField):
    """Świeżo wgrany plik → kwadrat albo portret WebP; niezmieniony przechodzi
    bez zmian."""

    widget = ZdjecieZKadremInput

    def clean(self, data, initial=None):
        if isinstance(data, KadrZapisanego):
            return self._nowy_kadr(data, initial)
        plik = super().clean(data, initial)
        if not isinstance(plik, UploadedFile):
            return plik
        if plik.size > MAKS_ROZMIAR_PLIKU_ZDJECIA:
            raise ValidationError("Maksymalny rozmiar pliku zdjęcia to 5 MB.")
        kadr = parsuj_kadr(getattr(plik, "kadr", ""))
        wynik = przetworz_zdjecie_autora(plik, nazwa=plik.name, kadr=kadr)
        wynik.oryginal, wynik.kadr = przygotuj_oryginal(plik, kadr)
        return wynik

    def _nowy_kadr(self, surowy, initial):
        """Wytnij nowy kadr z oryginału, a gdy go nie ma (zdjęcie sprzed
        przechowywania oryginałów) — z zapisanego zdjęcia, które od tej pory
        samo jest oryginałem (kolejne zmiany nie pogarszają go dalej)."""
        kadr = parsuj_kadr(surowy)
        if not initial:
            raise ValidationError(KOMUNIKAT_ZLY_KADR)
        oryginal = OryginalZdjeciaAutora.objects.dla_autora(initial.instance)
        zrodlo = oryginal.plik if oryginal else initial
        try:
            with zrodlo.storage.open(zrodlo.name) as plik:
                wynik = przetworz_zdjecie_autora(plik, nazwa=initial.name, kadr=kadr)
                wynik.kadr = kadr
                wynik.oryginal = None
                if oryginal is None:
                    wynik.oryginal, wynik.kadr = przygotuj_oryginal(plik, kadr)
        except FileNotFoundError as e:
            raise ValidationError(
                "Brak zapisanego pliku zdjęcia. Wgraj zdjęcie ponownie."
            ) from e
        return wynik


class ZdjecieAutoraFormMixin:
    """Przechowuje oryginał razem z zapisem zdjęcia (``zdjecie``)."""

    def _save_m2m(self):
        super()._save_m2m()
        if "zdjecie" not in self.changed_data:
            return
        zdjecie = self.cleaned_data["zdjecie"]
        if hasattr(zdjecie, "oryginal"):
            OryginalZdjeciaAutora.objects.zapisz(
                self.instance, zdjecie.oryginal, zapis_kadru(zdjecie.kadr)
            )
        elif zdjecie is False:
            for rekord in OryginalZdjeciaAutora.objects.filter(
                autor_id=self.instance.pk
            ):
                rekord.delete()
