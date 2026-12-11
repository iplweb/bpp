"""Identyfikatory autora w serwisach zewnętrznych definiowanych w słowniku
(FD#708): Ludzie Nauki, Most Wiedzy, OpenAlex, ResearchGate i kolejne,
które administrator doda sam.

ORCID, PBN, WoS, Scopus i Google Scholar zostają polami ``Autor`` — mają
własną walidację i integracje. Ten słownik jest dla serwisów, w których
wystarczy etykieta i link.

Szablon adresu ma znacznik ``{id}``, w który wstawiamy identyfikator, np.
``https://mostwiedzy.pl/pl/{id}``. Użytkownik może wkleić cały adres
profilu: jeśli pasuje do szablonu, zapisujemy sam identyfikator, a jeśli nie
pasuje (serwis zmienił adresy, szablon jest pusty) — zapisujemy adres
w całości i linkujemy do niego wprost.
"""

import re
from urllib.parse import quote

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import CASCADE, PROTECT

from bpp.models.autor import Autor

__all__ = ["Typ_Identyfikatora_Autora", "Identyfikator_Autora"]

ZNACZNIK_ID = "{id}"

_ADRES_WWW = re.compile(r"^https?://", re.IGNORECASE)
# Początek adresu, który pomijamy przy dopasowaniu do szablonu: ludzie wklejają
# adresy z „www.” i bez, z http i https.
_PREFIKS_ADRESU = re.compile(r"^https?://(www\.)?", re.IGNORECASE)


def jest_adresem_www(wartosc):
    return bool(_ADRES_WWW.match(wartosc or ""))


def waliduj_szablon_url(wartosc):
    if not wartosc:
        return
    if not jest_adresem_www(wartosc):
        raise ValidationError(
            "Szablon adresu musi zaczynać się od http:// albo https://.",
            code="szablon_url_bez_http",
        )
    if wartosc.count(ZNACZNIK_ID) != 1:
        raise ValidationError(
            "Szablon adresu musi zawierać dokładnie jeden znacznik {id} — "
            "w jego miejsce zostanie wstawiony identyfikator autora, np. "
            "https://mostwiedzy.pl/pl/{id}.",
            code="szablon_url_bez_znacznika",
        )


class Typ_Identyfikatora_Autora(models.Model):
    nazwa = models.CharField(
        "Nazwa",
        max_length=100,
        unique=True,
        help_text="Etykieta na stronie autora i w formularzach, np. „Most Wiedzy”.",
    )
    szablon_url = models.CharField(
        "Szablon adresu profilu",
        max_length=500,
        blank=True,
        default="",
        validators=[waliduj_szablon_url],
        help_text="Adres profilu ze znacznikiem {id} w miejscu identyfikatora, "
        "np. https://mostwiedzy.pl/pl/{id}. Puste pole: przy autorze wpisuje "
        "się cały adres profilu.",
    )
    podpowiedz = models.CharField(
        "Podpowiedź",
        max_length=200,
        blank=True,
        default="",
        help_text="Tekst pomocy przy polu w formularzu autora, np. "
        "„Np. jan-kowalski,123456-0”.",
    )
    kolejnosc = models.PositiveSmallIntegerField(
        "Kolejność",
        default=0,
        help_text="Kolejność na stronie autora i w formularzach (rosnąco).",
    )

    class Meta:
        app_label = "bpp"
        verbose_name = "typ identyfikatora autora"
        verbose_name_plural = "typy identyfikatorów autorów"
        ordering = ("kolejnosc", "nazwa")

    def __str__(self):
        return self.nazwa

    def normalizuj(self, wartosc):
        """Sam identyfikator z wklejonego adresu profilu, jeśli adres pasuje
        do szablonu; w przeciwnym razie wartość bez zmian (oczyszczona)."""
        wartosc = (wartosc or "").strip()
        if not wartosc or not self.szablon_url or not jest_adresem_www(wartosc):
            return wartosc
        przed, po = self.szablon_url.split(ZNACZNIK_ID, 1)
        przed = _PREFIKS_ADRESU.sub("", przed).lower()
        bez_prefiksu = _PREFIKS_ADRESU.sub("", wartosc)
        if not bez_prefiksu.lower().startswith(przed):
            return wartosc
        srodek = bez_prefiksu[len(przed) :]
        if po:
            if not srodek.endswith(po):
                return wartosc
            srodek = srodek[: -len(po)]
        else:
            # Szablon kończy się identyfikatorem — końcówki typu „/bio”,
            # parametry i kotwice adresu nie należą do identyfikatora.
            srodek = re.split(r"[/?#]", srodek, maxsplit=1)[0]
        return srodek or wartosc

    def url_dla(self, wartosc):
        """Adres profilu albo pusty napis, gdy nie da się go zbudować."""
        if jest_adresem_www(wartosc):
            return wartosc
        if not wartosc or not self.szablon_url:
            return ""
        return self.szablon_url.replace(
            ZNACZNIK_ID, quote(wartosc, safe=",;:@-._~!$'()*+=")
        )


class Identyfikator_Autora(models.Model):
    autor = models.ForeignKey(Autor, CASCADE, related_name="identyfikatory")
    typ = models.ForeignKey(
        Typ_Identyfikatora_Autora,
        PROTECT,
        verbose_name="Serwis",
        related_name="identyfikatory_autorow",
    )
    wartosc = models.CharField(
        "Identyfikator lub adres profilu",
        max_length=1024,
        help_text="Można wkleić cały adres profilu.",
    )

    class Meta:
        app_label = "bpp"
        verbose_name = "identyfikator autora"
        verbose_name_plural = "identyfikatory autora w innych serwisach"
        ordering = ("typ__kolejnosc", "typ__nazwa")
        constraints = [
            models.UniqueConstraint(
                fields=["autor", "typ"],
                name="bpp_identyfikator_autora_jeden_na_serwis",
                violation_error_message="Ten autor ma już identyfikator "
                "w tym serwisie.",
            )
        ]

    def __str__(self):
        return f"{self.typ}: {self.wartosc}"

    def save(self, *args, **kwargs):
        self._normalizuj()
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        self._normalizuj()

    def _normalizuj(self):
        if self.typ_id is not None:
            self.wartosc = self.typ.normalizuj(self.wartosc)

    @property
    def url(self):
        return self.typ.url_dla(self.wartosc)

    @property
    def jest_adresem(self):
        """Zapisano cały adres (nie pasował do szablonu) — na stronie
        pokazujemy wtedy „Profil”, a nie długi adres."""
        return jest_adresem_www(self.wartosc)
