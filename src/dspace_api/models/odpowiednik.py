"""Odpowiedniki rekordów BPP w repozytorium DSpace — także dla prac, które
trafiły do repozytorium inną drogą niż wysyłka z BPP (FD#658).

Trzy modele:

- ``Odpowiednik_DSpace`` — zatwierdzone powiązanie rekordu BPP z rekordem
  w repozytorium danej uczelni (handle i/lub adres URL). Z niego powstaje
  link na stronie pracy.
- ``Dopasowanie_DSpace`` — jeden przebieg wyszukiwania odpowiedników
  (zadanie w tle dla całej bazy).
- ``Propozycja_Odpowiednika_DSpace`` — kandydat znaleziony w przebiegu,
  czekający na zatwierdzenie przez redaktora.
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.db import models
from django.utils import timezone

#: Przebieg „oczekuje”/„trwa” starszy niż tyle uznajemy za przerwany (np. po
#: awarii procesu w tle) — nie blokuje uruchomienia kolejnego. Pełny przebieg
#: dużej bazy trwa kilka godzin, więc doba to bezpieczny zapas.
ZAWIESZONY_PO = timedelta(hours=24)


class SPOSOB_DOPASOWANIA(models.TextChoices):
    DOI = "doi", "zgodny DOI"
    TYTUL_ROK = "tytul_rok", "zgodny tytuł i rok"
    RECZNIE = "recznie", "wpisany ręcznie"


class PEWNOSC(models.TextChoices):
    PEWNE = "pewne", "pewne (zgodny DOI)"
    PRAWDOPODOBNE = "prawdopodobne", "prawdopodobne (zgodny tytuł i rok)"


class Odpowiednik_DSpace(models.Model):
    content_type = models.ForeignKey(
        "contenttypes.ContentType", on_delete=models.CASCADE
    )
    object_id = models.PositiveIntegerField(db_index=True)
    rekord = GenericForeignKey()

    uczelnia = models.ForeignKey(
        "bpp.Uczelnia", on_delete=models.CASCADE, verbose_name="Uczelnia"
    )

    handle = models.CharField(
        "Handle",
        max_length=255,
        blank=True,
        default="",
        help_text="Trwały identyfikator rekordu w repozytorium, np. 11315/31255.",
    )
    dspace_uuid = models.UUIDField("UUID rekordu w DSpace", null=True, blank=True)
    url = models.URLField(
        "Adres rekordu w repozytorium",
        max_length=1024,
        blank=True,
        default="",
        help_text="Używany, gdy rekord nie ma handle.",
    )
    sposob = models.CharField(
        "Sposób dopasowania",
        max_length=16,
        choices=SPOSOB_DOPASOWANIA.choices,
        default=SPOSOB_DOPASOWANIA.RECZNIE,
    )
    utworzono = models.DateTimeField("Utworzono", auto_now_add=True)
    zmieniono = models.DateTimeField("Zmieniono", auto_now=True)

    class Meta:
        verbose_name = "Odpowiednik w repozytorium DSpace"
        verbose_name_plural = "Odpowiedniki w repozytorium DSpace"
        unique_together = (("content_type", "object_id", "uczelnia"),)

    def __str__(self):
        return self.handle or self.url or f"Odpowiednik {self.pk}"


class Dopasowanie_DSpaceQuerySet(models.QuerySet):
    def w_toku(self):
        """Przebiegi oczekujące albo trwające (także zawieszone)."""
        return self.filter(
            status__in=(
                Dopasowanie_DSpace.STATUS.OCZEKUJE,
                Dopasowanie_DSpace.STATUS.TRWA,
            )
        )

    def trwajace(self):
        """Przebiegi w toku, które nie są jeszcze uznane za zawieszone."""
        return self.w_toku().filter(utworzono__gte=timezone.now() - ZAWIESZONY_PO)

    def zawieszone(self):
        return self.w_toku().filter(utworzono__lt=timezone.now() - ZAWIESZONY_PO)


class Dopasowanie_DSpace(models.Model):
    class STATUS(models.TextChoices):
        OCZEKUJE = "oczekuje", "oczekuje na uruchomienie"
        TRWA = "trwa", "trwa wyszukiwanie"
        ZAKONCZONE = "zakonczone", "zakończone"
        BLAD = "blad", "błąd"

    class KIERUNEK(models.TextChoices):
        OD_BPP = "bpp", "każdy rekord BPP w wyszukiwarce repozytorium"
        OD_REPOZYTORIUM = (
            "repozytorium",
            "całe repozytorium pobrane i porównane z rekordami BPP",
        )

    uczelnia = models.ForeignKey(
        "bpp.Uczelnia", on_delete=models.CASCADE, verbose_name="Uczelnia"
    )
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
    sprawdzono = models.PositiveIntegerField("Sprawdzono rekordów", default=0)
    do_sprawdzenia = models.PositiveIntegerField("Rekordów do sprawdzenia", default=0)
    bez_odpowiednika = models.PositiveIntegerField("Bez odpowiednika", default=0)
    blad = models.TextField("Opis błędu", blank=True, default="")
    kierunek = models.CharField(
        "Sposób wyszukiwania",
        max_length=16,
        choices=KIERUNEK.choices,
        blank=True,
        default="",
        help_text="Wybierany automatycznie: gdy repozytorium jest małe "
        "w porównaniu z BPP, taniej jest pobrać je w całości (po 100 pozycji "
        "na zapytanie) niż pytać o każdy rekord BPP osobno.",
    )
    pozycji_repozytorium = models.PositiveIntegerField(
        "Pozycji w repozytorium", null=True, blank=True
    )
    zastosuj_pewne_od_razu = models.BooleanField(
        "Od razu zastosuj pewne dopasowania (zgodny DOI)",
        default=False,
        help_text="Po zakończeniu wyszukiwania propozycje pewne (zgodny DOI) "
        "zostaną zapisane jako linki do repozytorium bez ręcznego "
        "zatwierdzania. Prawdopodobne (zgodny tytuł i rok) zawsze czekają na "
        "przejrzenie.",
    )
    zastosowano_pewnych = models.PositiveIntegerField(
        "Zastosowano pewnych automatycznie", default=0
    )

    objects = Dopasowanie_DSpaceQuerySet.as_manager()

    class Meta:
        verbose_name = "Wyszukiwanie odpowiedników w DSpace"
        verbose_name_plural = "Wyszukiwania odpowiedników w DSpace"
        ordering = ("-utworzono",)

    def __str__(self):
        kiedy = f"{self.utworzono:%Y-%m-%d %H:%M}" if self.utworzono else "—"
        return f"Wyszukiwanie w DSpace — {self.uczelnia}, {kiedy}"


class Propozycja_Odpowiednika_DSpace(models.Model):
    class DECYZJA(models.TextChoices):
        CZEKA = "czeka", "czeka na decyzję"
        ZASTOSOWANO = "zastosowano", "zastosowano"
        ODRZUCONO = "odrzucono", "odrzucono"

    dopasowanie = models.ForeignKey(
        Dopasowanie_DSpace,
        on_delete=models.CASCADE,
        related_name="propozycje",
        verbose_name="Wyszukiwanie",
    )
    content_type = models.ForeignKey(
        "contenttypes.ContentType", on_delete=models.CASCADE
    )
    object_id = models.PositiveIntegerField(db_index=True)
    rekord = GenericForeignKey()

    tytul_bpp = models.TextField("Tytuł w BPP", blank=True, default="")
    rok_bpp = models.IntegerField("Rok w BPP", null=True, blank=True)

    handle = models.CharField("Handle", max_length=255, blank=True, default="")
    dspace_uuid = models.UUIDField("UUID rekordu w DSpace", null=True, blank=True)
    url = models.URLField(
        "Adres rekordu w repozytorium", max_length=1024, blank=True, default=""
    )
    tytul_dspace = models.TextField("Tytuł w repozytorium", blank=True, default="")
    rok_dspace = models.CharField(
        "Rok w repozytorium", max_length=32, blank=True, default=""
    )
    doi_dspace = models.CharField(
        "DOI w repozytorium", max_length=255, blank=True, default=""
    )
    pewnosc = models.CharField(
        "Pewność", max_length=16, choices=PEWNOSC.choices, db_index=True
    )
    decyzja = models.CharField(
        "Decyzja",
        max_length=16,
        choices=DECYZJA.choices,
        default=DECYZJA.CZEKA,
        db_index=True,
    )

    class Meta:
        verbose_name = "Propozycja odpowiednika w DSpace"
        verbose_name_plural = "Propozycje odpowiedników w DSpace"
        ordering = ("pewnosc", "tytul_bpp", "pk")

    def __str__(self):
        return f"{self.tytul_bpp} → {self.handle or self.url}"
