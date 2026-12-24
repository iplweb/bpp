"""Własne tłumaczenia angielskie tekstów interfejsu, wpisywane w panelu.

FD 669. Administrator widzi na stronie angielskiej tekst nieprzetłumaczony
albo przetłumaczony źle i sam dopisuje tłumaczenie — bez nowego wydania.
Wpis z bazy ma pierwszeństwo przed katalogiem ``locale/en`` (patrz
``bpp.tlumaczenia_z_bazy``). Dotyczy wyłącznie tekstów interfejsu
oznaczonych do tłumaczenia; danych z bazy (tytuły prac, nazwy jednostek)
nie obejmuje — do tego służą pola „Nazwa angielska” w słownikach.
"""

import re

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import MD5

#: ``%(nazwa)s``, ``%(liczba)d``, ``%s`` — zmienne wstawiane przez program.
ZMIENNA = re.compile(r"%(?:\(\w+\))?[sdifr]")

#: Znacznik HTML (``<strong>``, ``</a>``, ``<br/>``…).
ZNACZNIK = re.compile(r"<[^<>]+>")


def _zmienne(tekst):
    return set(ZMIENNA.findall(tekst or ""))


def _znaczniki(tekst):
    return set(ZNACZNIK.findall(tekst or ""))


class Tlumaczenie(models.Model):
    tekst_zrodlowy = models.TextField(
        "Tekst źródłowy (po polsku)",
        help_text="Tekst interfejsu dokładnie tak, jak jest w programie "
        "(z polskimi znakami, zmiennymi typu %(rok)s i znacznikami HTML). "
        "Podpowiedzi pokazują teksty znane z katalogu tłumaczeń.",
    )
    kontekst = models.CharField(
        "Kontekst",
        max_length=255,
        blank=True,
        default="",
        help_text="Zwykle puste. Wypełnij tylko, gdy ten sam tekst ma w "
        "katalogu kilka znaczeń rozróżnionych kontekstem.",
    )
    tlumaczenie_en = models.TextField(
        "Tłumaczenie angielskie",
        help_text="Zachowaj zmienne (np. %(rok)s) i znaczniki HTML z tekstu "
        "źródłowego. Innych znaczników dodać nie można — tłumaczenie jest "
        "pokazywane jak zwykły tekst.",
    )
    tlumaczenie_en_mnoga = models.TextField(
        "Tłumaczenie angielskie — liczba mnoga",
        blank=True,
        default="",
        help_text="Tylko dla tekstów z liczbą (np. „%(liczba)s prac”): forma "
        "dla liczby różnej od 1. Puste = forma mnoga z katalogu.",
    )
    aktywne = models.BooleanField("Aktywne", default=True, db_index=True)
    utworzono = models.DateTimeField("Utworzono", auto_now_add=True)
    zmieniono = models.DateTimeField("Zmieniono", auto_now=True)

    class Meta:
        verbose_name = "tłumaczenie"
        verbose_name_plural = "tłumaczenia"
        ordering = ["tekst_zrodlowy", "kontekst"]
        app_label = "bpp"
        constraints = [
            # Skrót zamiast samego tekstu: indeks btree w PostgreSQL ma limit
            # długości wiersza, a teksty źródłowe bywają akapitami.
            models.UniqueConstraint(
                MD5("tekst_zrodlowy"),
                "kontekst",
                name="bpp_tlumaczenie_unikalny_tekst",
                violation_error_message="Tłumaczenie tego tekstu (w tym "
                "kontekście) już istnieje.",
            ),
        ]

    def __str__(self):
        tekst = self.tekst_zrodlowy
        if len(tekst) > 80:
            tekst = tekst[:77] + "…"
        if self.kontekst:
            return f"{tekst} [{self.kontekst}]"
        return tekst

    def clean(self):
        super().clean()
        dozwolone_zmienne = _zmienne(self.tekst_zrodlowy)
        dozwolone_znaczniki = _znaczniki(self.tekst_zrodlowy)
        if self.tlumaczenie_en_mnoga:
            # Forma mnoga może użyć zmiennych formy mnogiej z katalogu.
            from bpp.tlumaczenia_z_bazy import tekst_mnogi_z_katalogu

            dozwolone_zmienne |= _zmienne(
                tekst_mnogi_z_katalogu(self.tekst_zrodlowy, self.kontekst)
            )
        bledy = {}
        for pole in ("tlumaczenie_en", "tlumaczenie_en_mnoga"):
            wartosc = getattr(self, pole)
            nadmiarowe = _zmienne(wartosc) - dozwolone_zmienne
            if nadmiarowe:
                bledy[pole] = "Zmiennych nie ma w tekście źródłowym: " + ", ".join(
                    sorted(nadmiarowe)
                )
                continue
            obce = _znaczniki(wartosc) - dozwolone_znaczniki
            if obce:
                bledy[pole] = (
                    "Znaczników HTML nie ma w tekście źródłowym: "
                    + ", ".join(sorted(obce))
                    + ". Można używać tylko znaczników z tekstu źródłowego."
                )
        if bledy:
            raise ValidationError(bledy)
