from django.conf import settings
from django.db import models


class Przeliczenie_Kolekcji_DSpace(models.Model):
    """Przebieg w tle: uzgodnienie kolekcji zmapowanych (reguły kolekcji)
    dla rekordów już wysłanych do DSpace — bez ponownej wysyłki metadanych."""

    class STATUS(models.TextChoices):
        OCZEKUJE = "oczekuje", "oczekuje na uruchomienie"
        TRWA = "trwa", "trwa przeliczanie"
        ZAKONCZONE = "zakonczone", "zakończone"
        BLAD = "blad", "błąd"

    uczelnia = models.ForeignKey(
        "bpp.Uczelnia", on_delete=models.CASCADE, verbose_name="Uczelnia"
    )
    reguly = models.JSONField(
        "Reguły (ID)",
        default=list,
        blank=True,
        help_text="Pusta lista = wszystkie rekordy uczelni wysłane do DSpace.",
    )
    zakres = models.CharField("Zakres", max_length=500, blank=True, default="")
    utworzono = models.DateTimeField("Uruchomiono", auto_now_add=True)
    zakonczono = models.DateTimeField("Zakończono", null=True, blank=True)
    utworzyl = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="Uruchomił",
    )
    status = models.CharField(
        "Stan", max_length=16, choices=STATUS.choices, default=STATUS.OCZEKUJE
    )
    do_przeliczenia = models.PositiveIntegerField("Rekordów do przeliczenia", default=0)
    przeliczono = models.PositiveIntegerField("Przeliczono", default=0)
    dodano = models.PositiveIntegerField("Dodano przypięć", default=0)
    usunieto = models.PositiveIntegerField("Usunięto przypięć", default=0)
    bledy = models.PositiveIntegerField("Rekordów z błędem", default=0)
    blad = models.TextField("Opis błędu", blank=True, default="")

    class Meta:
        verbose_name = "Przeliczenie kolekcji DSpace"
        verbose_name_plural = "Przeliczenia kolekcji DSpace"
        ordering = ("-utworzono",)

    def __str__(self):
        return f"{self.uczelnia} — {self.zakres or 'przeliczenie kolekcji'}"
