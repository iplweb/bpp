"""Nakładka okolicznościowa na wygląd strony: żałoba, święta, własna okazja.

To nie motyw: nie zmienia kolorów uczelni, tylko na pewien czas dokłada
ozdobę i komunikat. Kiedy i komu ją pokazać — ``bpp.okolicznosci``;
ustawienia — konfigurator wyglądu, krok „Okoliczności”.
"""

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.models import Q

from bpp import okolicznosci
from bpp.util.pliki_uczelni import waliduj_logo

MAKS_PRZESUNIECIE_DNI = 14


class OkolicznoscWygladu(models.Model):
    class Rodzaj(models.TextChoices):
        ZALOBA = okolicznosci.ZALOBA, "Żałoba"
        BOZE_NARODZENIE = okolicznosci.BOZE_NARODZENIE, "Boże Narodzenie"
        NOWY_ROK = okolicznosci.NOWY_ROK, "Nowy Rok"
        WIELKANOC = okolicznosci.WIELKANOC, "Wielkanoc"
        WLASNA = okolicznosci.WLASNA, "Własna"

    uczelnia = models.ForeignKey(
        "bpp.Uczelnia", on_delete=models.CASCADE, related_name="okolicznosci_wygladu"
    )
    rodzaj = models.CharField(max_length=20, choices=Rodzaj.choices)
    wlaczona = models.BooleanField("Włączona", default=False)
    # Żałoba i „Własna”; święta mają dni wyliczane co roku.
    poczatek = models.DateField("Od", null=True, blank=True)
    koniec = models.DateField("Do (włącznie)", null=True, blank=True)
    dni_wczesniej = models.PositiveSmallIntegerField(
        "Zacznij wcześniej o dni",
        default=0,
        validators=[MaxValueValidator(MAKS_PRZESUNIECIE_DNI)],
    )
    dni_dluzej = models.PositiveSmallIntegerField(
        "Skończ później o dni",
        default=0,
        validators=[MaxValueValidator(MAKS_PRZESUNIECIE_DNI)],
    )
    nazwa = models.CharField("Nazwa", max_length=100, blank=True)
    komunikat = models.CharField("Komunikat", max_length=200, blank=True)
    komunikat_en = models.CharField(
        "Komunikat po angielsku", max_length=200, blank=True
    )
    grafika = models.FileField(
        "Grafika", upload_to="okolicznosci", blank=True, default=""
    )
    zmieniono = models.DateTimeField(auto_now=True)
    zmienil = models.ForeignKey(
        "bpp.BppUser",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ("rodzaj", "poczatek", "pk")
        constraints = [
            models.UniqueConstraint(
                fields=("uczelnia", "rodzaj"),
                condition=~Q(rodzaj=okolicznosci.WLASNA),
                name="okolicznosc_wygladu_jedna_na_rodzaj",
            )
        ]
        verbose_name = "okoliczność w wyglądzie strony"
        verbose_name_plural = "okoliczności w wyglądzie strony"

    def __str__(self):
        return self.nazwa or self.get_rodzaj_display()

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        okolicznosci.uniewaznij(self.uczelnia_id)

    def delete(self, *args, **kwargs):
        wynik = super().delete(*args, **kwargs)
        okolicznosci.uniewaznij(self.uczelnia_id)
        return wynik

    def clean(self):
        # Święta mają dni wyliczane co roku i wbudowaną grafikę.
        if self.rodzaj in okolicznosci.SWIETA:
            return
        bledy = self._bledy_dni()
        if self.rodzaj == okolicznosci.WLASNA:
            bledy.update(self._bledy_wlasnej())
        if bledy:
            raise ValidationError(bledy)

    def _bledy_dni(self):
        bledy = {}
        if not self.poczatek:
            bledy["poczatek"] = "Podaj pierwszy dzień."
        if not self.koniec:
            bledy["koniec"] = "Podaj ostatni dzień — potem nakładka zniknie sama."
        elif self.poczatek and self.koniec < self.poczatek:
            bledy["koniec"] = "Ostatni dzień jest wcześniejszy niż pierwszy."
        return bledy

    def _bledy_wlasnej(self):
        bledy = {}
        if not self.nazwa:
            bledy["nazwa"] = "Podaj nazwę."
        if not self.grafika and not self.komunikat:
            bledy["komunikat"] = "Wgraj grafikę albo wpisz komunikat."
        if self.grafika and not self.grafika._committed:
            try:
                waliduj_logo(self.grafika)
            except ValidationError as e:
                bledy["grafika"] = e.messages
        return bledy
