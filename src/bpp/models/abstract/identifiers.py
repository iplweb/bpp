"""
Modele abstrakcyjne związane z identyfikatorami zewnętrznymi.
"""

import re

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import models

from bpp import const
from bpp.fields import DOIField


class ModelZPBN_ID(models.Model):
    """Zawiera informacje o PBN_ID"""

    pbn_id = models.IntegerField(
        verbose_name="[Przestarzałe] Identyfikator PBN",
        help_text="[Pole o znaczeniu historycznym] Identyfikator w systemie Polskiej Bibliografii Naukowej (PBN)",
        null=True,
        blank=True,
        unique=True,
        db_index=True,
    )

    class Meta:
        abstract = True


class ModelZISSN(models.Model):
    """Model z numerem ISSN oraz E-ISSN"""

    issn = models.CharField("ISSN", max_length=32, blank=True, default="")
    e_issn = models.CharField("e-ISSN", max_length=32, blank=True, default="")

    class Meta:
        abstract = True


class ModelZISBN(models.Model):
    """Model z numerem ISBN oraz E-ISBN"""

    isbn = models.CharField(
        "ISBN", max_length=64, blank=True, default="", db_index=True
    )
    e_isbn = models.CharField(
        "E-ISBN", max_length=64, blank=True, default="", db_index=True
    )

    class Meta:
        abstract = True


class ModelZDOI(models.Model):
    doi = DOIField(const.DOI_FIELD_LABEL, null=True, blank=True, db_index=True)

    class Meta:
        abstract = True


class ModelZPubmedID(models.Model):
    pubmed_id = models.BigIntegerField(
        "PubMed ID", blank=True, null=True, help_text="Identyfikator PubMed (PMID)"
    )
    pmc_id = models.CharField(
        "PubMed Central ID", max_length=32, blank=True, default=""
    )

    class Meta:
        abstract = True


# FD#707: DOI w postaci „10.<prefiks>/<sufiks>” (bez https://doi.org/).
_GOLY_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")


def waliduj_link_do_danych_badawczych(wartosc):
    """Dozwolony jest pełny adres http(s) albo sam DOI (``10.xxxx/...``)."""
    wartosc = (wartosc or "").strip()
    if not wartosc or _GOLY_DOI_RE.match(wartosc):
        return
    try:
        URLValidator(schemes=["http", "https"])(wartosc)
    except ValidationError:
        raise ValidationError(
            "Wpisz pełny adres zbioru danych (zaczynający się od https://) "
            "albo sam DOI, np. 10.18150/ABCDEF."
        ) from None


class ModelZDanymiBadawczymi(models.Model):
    """FD#707: link do surowych danych badawczych (np. zbiór w RepOD)."""

    dane_badawcze = models.CharField(
        "Surowe dane badawcze",
        max_length=1024,
        blank=True,
        default="",
        validators=[waliduj_link_do_danych_badawczych],
        help_text="Link albo DOI zbioru danych badawczych, na których oparto "
        "pracę, np. https://doi.org/10.18150/ABCDEF (RepOD) albo sam "
        "10.18150/ABCDEF. Na stronie pracy pokazywany w karcie „Linki "
        "zewnętrzne” jako „Surowe dane badawcze”.",
    )

    class Meta:
        abstract = True

    @property
    def dane_badawcze_url(self):
        """Adres zbioru danych do kliknięcia; sam DOI → https://doi.org/…"""
        wartosc = (self.dane_badawcze or "").strip()
        if not wartosc:
            return ""
        if _GOLY_DOI_RE.match(wartosc):
            return f"https://doi.org/{wartosc}"
        return wartosc
