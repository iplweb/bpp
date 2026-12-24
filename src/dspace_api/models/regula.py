from django.core.exceptions import ValidationError
from django.db import models

from dspace_api.models.mapowanie import NAZWA_KOLEKCJI_HELP


class Regula_Kolekcji_DSpace(models.Model):
    """Reguła: rekordy pasujące do zapytania DjangoQL trafiają dodatkowo do
    wskazanej kolekcji DSpace (mapowanie itemu, ``mappedCollections``).

    Kolekcja właścicielska wynika nadal z ``Mapowanie_DSpace``; kolekcje
    zmapowane to suma kolekcji wszystkich pasujących, aktywnych reguł."""

    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        on_delete=models.CASCADE,
        verbose_name="Uczelnia",
        related_name="reguly_kolekcji_dspace",
    )
    nazwa = models.CharField("Nazwa", max_length=255)
    zapytanie = models.TextField(
        "Warunek (zapytanie)",
        help_text="Zapytanie DjangoQL po rekordach — takie samo jak na stronie "
        '„Szukaj zapytaniem”, np. jezyk.skrot = "en" albo '
        'charakter_formalny.skrot = "AC" and rok >= 2020.',
    )
    collection_uuid = models.UUIDField("UUID kolekcji DSpace")
    nazwa_kolekcji = models.CharField(
        "Nazwa kolekcji DSpace",
        max_length=255,
        blank=True,
        default="",
        help_text=NAZWA_KOLEKCJI_HELP,
    )
    kolejnosc = models.PositiveSmallIntegerField("Kolejność", default=0)
    aktywna = models.BooleanField("Aktywna", default=True)

    class Meta:
        verbose_name = "Reguła kolekcji DSpace"
        verbose_name_plural = "Reguły kolekcji DSpace"
        ordering = ("uczelnia", "kolejnosc", "nazwa")

    def __str__(self):
        return f"{self.nazwa} → {self.nazwa_kolekcji or self.collection_uuid}"

    def clean(self):
        super().clean()
        from dspace_api.reguly import BladReguly, policz_rekordy

        if not (self.zapytanie or "").strip():
            return
        try:
            policz_rekordy(self.zapytanie)
        except BladReguly as e:
            raise ValidationError({"zapytanie": f"Niepoprawne zapytanie: {e}"}) from e
