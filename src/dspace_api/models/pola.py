from django.core.exceptions import ValidationError
from django.db import models

from dspace_api.pola import DOMYSLNE_POLA, ZRODLA, walidator_pola_dspace


class Mapowanie_Pola_DSpace(models.Model):
    """Nadpisuje domyślne mapowanie jednego pola źródłowego BPP na pole
    metadanych DSpace dla jednej uczelni.

    Brak wiersza dla źródła = mapowanie domyślne z kodu
    (``dspace_api.pola.DOMYSLNE_POLA``)."""

    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        on_delete=models.CASCADE,
        verbose_name="Uczelnia",
        related_name="mapowania_pol_dspace",
    )
    zrodlo = models.CharField("Pole w BPP", max_length=40, choices=ZRODLA)
    pole_dspace = models.CharField(
        "Pole w DSpace",
        max_length=255,
        blank=True,
        default="",
        validators=[walidator_pola_dspace],
        help_text="schemat.element[.kwalifikator], np. dc.identifier.uri. "
        "Puste przy wyłączonym polu.",
    )
    wlaczone = models.BooleanField(
        "Wysyłaj",
        default=True,
        help_text="Odznacz, żeby tego pola w ogóle nie wysyłać do DSpace.",
    )

    class Meta:
        verbose_name = "Mapowanie pola DSpace"
        verbose_name_plural = "Mapowanie pól BPP → DSpace"
        unique_together = (("uczelnia", "zrodlo"),)
        ordering = ("uczelnia", "zrodlo")

    def __str__(self):
        cel = self.pole_dspace if self.wlaczone else "(nie wysyłaj)"
        return f"{self.get_zrodlo_display()} → {cel}"

    @property
    def domyslne_pole(self):
        return DOMYSLNE_POLA.get(self.zrodlo)

    def clean(self):
        super().clean()
        if self.wlaczone and not self.pole_dspace:
            raise ValidationError(
                {"pole_dspace": "Podaj pole DSpace albo odznacz „Wysyłaj”."}
            )
