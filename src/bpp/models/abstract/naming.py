"""
Modele abstrakcyjne związane z nazwami.
"""

from django.core.cache import cache
from django.db import models
from django.db.models.signals import post_delete, post_save
from django.utils import translation

from bpp.util import safe_tytul_html


class ModelZNazwa(models.Model):
    """Nazwany model."""

    nazwa = models.CharField(max_length=512, unique=True)

    class Meta:
        abstract = True
        ordering = ["nazwa"]

    def __str__(self):
        # FD 669: modele z ``NazwaAngielska`` — nazwa w języku strony.
        return getattr(self, "nazwa_wyswietlana", self.nazwa)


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

    def __str__(self):
        return self.nazwa_wyswietlana

    @property
    def nazwa_wyswietlana(self):
        return nazwa_w_jezyku(self.nazwa, self.nazwa_en)


class SkrotAngielski(models.Model):
    """Opcjonalny skrót angielski (FD 669); ``skrot_wyswietlany`` jak
    ``NazwaAngielska.nazwa_wyswietlana``."""

    skrot_en = models.CharField(
        "Skrót angielski",
        max_length=128,
        blank=True,
        default="",
        help_text="Pokazywany w angielskiej wersji strony publicznej. "
        "Puste = w wersji angielskiej pokazuje się skrót polski.",
    )

    class Meta:
        abstract = True

    @property
    def skrot_wyswietlany(self):
        return nazwa_w_jezyku(self.skrot, self.skrot_en)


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
            return self.nazwa_dopelniacz_angielska()
        if self.nazwa_dopelniacz_field is None or self.nazwa_dopelniacz_field == "":
            return self.nazwa
        return self.nazwa_dopelniacz_field

    def nazwa_dopelniacz_angielska(self):
        """Forma dzierżawcza nazwy dla wersji angielskiej (FD 669): wpisana
        w panelu (``nazwa_dopelniacz_en``), a bez niej utworzona z nazwy
        angielskiej („Medical Institute” → „Medical Institute's”); bez
        nazwy angielskiej — polski mianownik (nie doklejamy „'s” do
        polskiej nazwy)."""
        wpisana = getattr(self, "nazwa_dopelniacz_en", "")
        if wpisana:
            return wpisana
        nazwa_en = getattr(self, "nazwa_en", "")
        if nazwa_en:
            return forma_dzierzawcza(nazwa_en)
        return self.nazwa


def forma_dzierzawcza(nazwa):
    """Angielska forma dzierżawcza: „'s”, a po końcowym „s” sam apostrof."""
    nazwa = nazwa.strip()
    if nazwa.endswith(("'s", "’s", "'", "’")):
        return nazwa
    if nazwa.endswith("s"):
        return nazwa + "'"
    return nazwa + "'s"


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


# --- Słowniki nazw angielskich dla wierszy z ``.values()`` (FD 669) ----------

#: Czas życia słownika w cache; zapis/usunięcie obiektu i tak go czyści.
CZAS_SLOWNIKA_EN = 60 * 60


def _klucz_slownika_en(model):
    return f"fd669:nazwy_en:{model._meta.label_lower}"


def slownik_nazw_en(model):
    """``{nazwa polska: nazwa angielska}`` dla obiektów ``model`` z wpisaną
    nazwą angielską — do miejsc, które mają tylko nazwę z ``.values()``
    (np. statystyki strony autora). Trzymany w cache."""
    klucz = _klucz_slownika_en(model)
    slownik = cache.get(klucz)
    if slownik is None:
        slownik = dict(
            model._default_manager.exclude(nazwa_en="").values_list("nazwa", "nazwa_en")
        )
        cache.set(klucz, slownik, CZAS_SLOWNIKA_EN)
    return slownik


def _wyczysc_slownik_en(sender, instance, **kwargs):
    if isinstance(instance, NazwaAngielska):
        cache.delete(_klucz_slownika_en(type(instance)))


post_save.connect(_wyczysc_slownik_en, dispatch_uid="fd669_wyczysc_slownik_en")
post_delete.connect(_wyczysc_slownik_en, dispatch_uid="fd669_wyczysc_slownik_en_d")
