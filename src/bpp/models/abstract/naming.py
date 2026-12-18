"""
Modele abstrakcyjne związane z nazwami.
"""

from django.db import models
from django.utils import translation

from bpp.util import safe_tytul_html


class ModelZNazwa(models.Model):
    """Nazwany model."""

    nazwa = models.CharField(max_length=512, unique=True)

    class Meta:
        abstract = True
        ordering = ["nazwa"]

    def __str__(self):
        return self.nazwa


class NazwaISkrot(ModelZNazwa):
    """Model z nazwą i ze skrótem"""

    skrot = models.CharField(max_length=128, unique=True)

    class Meta:
        abstract = True


def _po_angielsku():
    return translation.get_language() == "en"


def nazwa_w_jezyku(nazwa, nazwa_en):
    """Nazwa do pokazania w bieżącym języku — wersja dla wierszy z
    ``.values()``; obiekty mają ``nazwa_wyswietlana`` (FD 669)."""
    if nazwa_en and _po_angielsku():
        return nazwa_en
    return nazwa


class NazwaAngielska(models.Model):
    """Opcjonalna nazwa angielska do angielskiej wersji strony (FD 669).

    ``nazwa_wyswietlana`` to JEDYNE miejsce wyboru nazwy wg języka: po
    angielsku nazwa angielska, a gdy jej brak — polska; po polsku zawsze
    polska. Panel redagowania jest zawsze po polsku, więc tam pokazuje
    się nazwa polska.
    """

    nazwa_en = models.CharField(
        "Nazwa angielska",
        max_length=512,
        blank=True,
        default="",
        help_text="Pokazywana w angielskiej wersji strony publicznej. "
        "Puste = w wersji angielskiej pokazuje się nazwa polska.",
    )

    class Meta:
        abstract = True

    @property
    def nazwa_wyswietlana(self):
        return nazwa_w_jezyku(self.nazwa, self.nazwa_en)


class NazwaWDopelniaczu(models.Model):
    nazwa_dopelniacz_field = models.CharField(
        "Nazwa w dopełniaczu", max_length=512, blank=True, default=""
    )

    class Meta:
        abstract = True

    def nazwa_dopelniacz(self):
        if not hasattr(self, "nazwa"):
            return self.nazwa_dopelniacz_field
        if _po_angielsku():
            # Angielski nie ma dopełniacza: nazwa angielska, a bez niej
            # polski mianownik („University of X” / „Uniwersytet X”).
            return getattr(self, "nazwa_wyswietlana", self.nazwa)
        if self.nazwa_dopelniacz_field is None or self.nazwa_dopelniacz_field == "":
            return self.nazwa
        return self.nazwa_dopelniacz_field


class DwaTytuly(models.Model):
    """Model zawierający dwa tytuły: tytuł oryginalny pracy oraz tytuł
    przetłumaczony."""

    tytul_oryginalny = models.TextField("Tytuł oryginalny", db_index=True)
    tytul = models.TextField("Tytuł", blank=True, default="", db_index=True)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self._sanityzuj_tytuly()
        return super().save(*args, **kwargs)

    def clean(self):
        self._sanityzuj_tytuly()

    def _sanityzuj_tytuly(self):
        # Wąska allowlista (kursywa, sub/sup, pogrubienie — bez tagów blokowych
        # i bez atrybutów) plus zamiana pseudo-znaczników liter greckich na
        # Unicode. Egzekwowane też w ``save()``, bo ``objects.create()`` i
        # importery NIE wołają ``full_clean()``.
        self.tytul_oryginalny = safe_tytul_html(self.tytul_oryginalny)
        self.tytul = safe_tytul_html(self.tytul)
