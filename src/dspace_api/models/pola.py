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


class Rejestr_Pol_DSpace(models.Model):
    """Zapisana lista pól z rejestru metadanych DSpace uczelni.

    Pobierana raz — przy zmianie danych połączenia z DSpace w ustawieniach
    uczelni albo przyciskiem „Autoryzuj ponownie” — i trzymana, dopóki ktoś
    jej nie odświeży. Z niej korzystają podpowiedzi i sprawdzanie pól przy
    mapowaniu, więc zapis formularza uczelni nie odpytuje DSpace."""

    uczelnia = models.OneToOneField(
        "bpp.Uczelnia",
        on_delete=models.CASCADE,
        verbose_name="Uczelnia",
        related_name="rejestr_pol_dspace",
    )
    adres_api = models.CharField(
        "Adres API DSpace",
        max_length=512,
        help_text="Adres, z którego pobrano rejestr. Po zmianie adresu "
        "w ustawieniach uczelni zapisana lista nie jest używana.",
    )
    pola = models.JSONField("Pola rejestru", default=list)
    pobrano = models.DateTimeField("Pobrano")

    class Meta:
        verbose_name = "Rejestr pól DSpace"
        verbose_name_plural = "Rejestry pól DSpace"

    def __str__(self):
        return f"Rejestr pól DSpace: {self.uczelnia} ({len(self.pola)} pól)"
