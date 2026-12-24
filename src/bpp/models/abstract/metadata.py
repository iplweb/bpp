"""
Modele abstrakcyjne związane z metadanymi rekordów.
"""

from django.db import models
from django.db.models import PROTECT, SET_NULL

from bpp.util import sanityzuj_jesli_html


class ModelZAdnotacjami(models.Model):
    """Zawiera adnotację  dla danego obiektu, czyli informacje, które
    użytkownik może sobie dowolnie uzupełnić.
    """

    ostatnio_zmieniony = models.DateTimeField(auto_now=True, null=True, db_index=True)

    adnotacje = models.TextField(
        help_text="""Pole do użytku wewnętrznego -
        wpisane tu informacje nie są wyświetlane na stronach WWW dostępnych
        dla użytkowników końcowych.""",
        default="",
        blank=True,
        null=False,
        db_index=True,
    )

    class Meta:
        abstract = True


class ModelZInformacjaZ(models.Model):
    """Model zawierający pole 'Informacja z' - czyli od kogo została
    dostarczona informacja o publikacji (np. od autora, od redakcji)."""

    informacja_z = models.ForeignKey(
        "Zrodlo_Informacji", SET_NULL, null=True, blank=True
    )

    class Meta:
        abstract = True


class ModelZeStatusem(models.Model):
    """Model zawierający pole statusu korekty, oraz informację, czy
    punktacja została zweryfikowana."""

    status_korekty = models.ForeignKey("Status_Korekty", PROTECT)

    class Meta:
        abstract = True


class ModelZCharakterem(models.Model):
    charakter_formalny = models.ForeignKey(
        "bpp.Charakter_Formalny",
        PROTECT,
        verbose_name="Charakter formalny",
        limit_choices_to={"ukryty": False},
    )

    class Meta:
        abstract = True


class ModelZeSzczegolami(models.Model):
    """Model zawierający pola: informacje, szczegóły, uwagi, słowa kluczowe."""

    informacje = models.TextField("Informacje", blank=True, default="", db_index=True)

    szczegoly = models.CharField(
        "Szczegóły", max_length=512, blank=True, default="", help_text="Np. str. 23-45"
    )

    uwagi = models.TextField(blank=True, default="", db_index=True)

    utworzono = models.DateTimeField(
        "Utworzono", auto_now_add=True, blank=True, null=True
    )

    strony = models.CharField(
        max_length=250,
        blank=True,
        default="",
        help_text="""Jeżeli uzupełnione, to pole będzie eksportowane do
        danych PBN. Jeżeli puste, informacja ta będzie ekstrahowana z
        pola "Szczegóły" w chwili generowania eksportu PBN. Aby uniknąć
        sytuacji, gdy wskutek błędnego wprowadzenia tekstu do pola
        "Szczegóły" informacja ta nie będzie mogła być wyekstrahowana
        z tego pola, kliknij przycisk "Uzupełnij", aby spowodować uzupełnienie
        tego pola na podstawie pola "Szczegóły".
        """,
    )

    tom = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="""Jeżeli uzupełnione, to pole będzie eksportowane do
        danych PBN. Jeżeli puste, informacja ta będzie ekstrahowana z
        pola 'Informacje'. Kliknięcie przycisku "Uzupełnij" powoduje
        również automatyczne wypełnienie tego pola, o ile do formularza
        zostały wprowadzone odpowiednie informacje. """,
    )

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        # Egzekwowane też w ``save()``, bo ``objects.create()`` i importery
        # NIE wołają ``full_clean()`` (wzorzec jak w ``DwaTytuly``).
        self._sanityzuj_pola_szczegolow()
        return super().save(*args, **kwargs)

    def clean(self):
        self._sanityzuj_pola_szczegolow()

    def _sanityzuj_pola_szczegolow(self):
        # Pola renderowane w opisie bibliograficznym przez |safe (także przez
        # zdenormalizowany opis_bibliograficzny_cache na publicznych stronach
        # i w globalnej wyszukiwarce). Sanityzujemy na wejściu tak jak tytuły.
        # Wartości bez ``<`` zostają nietknięte (tanio, bez ``&`` → ``&amp;``).
        self.informacje = sanityzuj_jesli_html(self.informacje)
        self.szczegoly = sanityzuj_jesli_html(self.szczegoly)
        self.uwagi = sanityzuj_jesli_html(self.uwagi)

    # Pole „strony” bywa wpisane różnie (półpauza, „s.”, numer artykułu) —
    # reguły w ``bpp.util.strony``. Brak wartości to pusty napis.
    def pierwsza_strona(self):
        from bpp.util.strony import rozbij_strony

        return rozbij_strony(self.strony)[0] or ""

    def ostatnia_strona(self):
        from bpp.util.strony import rozbij_strony

        return rozbij_strony(self.strony)[1] or ""


class ModelZNumeremZeszytu(models.Model):
    nr_zeszytu = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="""Jeżeli uzupełnione, to pole będzie eksportowane do
        danych PBN. Jeżeli puste, informacja ta będzie ekstrahowana z
        pola 'Informacje'. Kliknięcie przycisku "Uzupełnij" powoduje
        również automatyczne wypełnienie tego pola, o ile do formularza
        zostały wprowadzone odpowiednie informacje. """,
    )

    class Meta:
        abstract = True
