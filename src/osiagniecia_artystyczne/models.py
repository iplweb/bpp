"""Osiągnięcia artystyczne (FD 697).

Model odwzorowuje formularz osiągnięcia artystycznego w POL-on (moduł
„Osiągnięcia artystyczne”, ``arts-api``): pola rekordu odpowiadają polom
żądania ``POST /v1.0/achievement``, nagrody — ``POST …/award``, kolekcje
i miejsca o szczególnym znaczeniu dla kultury — ``POST …/collection``,
autorzy — ``POST …/author``. Dzięki temu rekord da się kiedyś wysłać do
POL-on bez przebudowy (pola ``polon_*`` czekają na identyfikator i wersję
zwracane przez API). Teraz NIC nie jest wysyłane — ani do POL-on, ani do
PBN — a osiągnięcia nie wchodzą do ewaluacji naukowej.

Zgłoszenie od pracownika to ten sam rekord ze statusem „zgłoszone”:
redaktor przegląda je w module redagowania, poprawia i akceptuje (albo
zwraca do poprawy). Na stronie autora i w raporcie są wyłącznie rekordy
zaakceptowane; na stronie autora — tylko te oznaczone jako widoczne
publicznie.
"""

import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse

#: Handle (np. ``20.500.12345/678``) — rekord w repozytorium DSpace.
HANDLE_RE = re.compile(r"^\d+(\.\d+)*/\S+$")
HANDLE_RESOLVER = "https://hdl.handle.net/"


def kod_dyscypliny_polon(dyscyplina):
    """Kod dyscypliny BPP (``8.1``) w zapisie słowników POL-on (``DS010801N``).

    Zwraca ``None``, gdy kod nie ma postaci ``LICZBA.LICZBA``."""
    if dyscyplina is None:
        return None
    try:
        dziedzina, numer = (int(x) for x in str(dyscyplina.kod).split(".", 1))
    except ValueError:
        return None
    return f"DS01{dziedzina:02d}{numer:02d}N"


class SlownikPolonQuerySet(models.QuerySet):
    def aktualne(self):
        return self.filter(aktualny=True)


class SlownikPolon(models.Model):
    """Pozycja słownika: wczytana z POL-on (``kod``) albo dopisana przez
    redaktora (``kod`` pusty). Pozycji, która zniknęła ze słownika POL-on,
    nie kasujemy (mogą jej używać rekordy) — dostaje ``aktualny=False``."""

    kod = models.CharField(
        "Kod POL-on",
        max_length=32,
        blank=True,
        default="",
        help_text="Kod ze słownika POL-on. Puste dla wartości dopisanych "
        "w BPP — takiej wartości nie da się wysłać do POL-on.",
    )
    nazwa = models.CharField("Nazwa", max_length=1000)
    aktualny = models.BooleanField(
        "Aktualny",
        default=True,
        help_text="Odznaczony: wartość nie jest już podpowiadana w formularzach "
        "(np. zniknęła ze słownika POL-on). Zapisane rekordy zachowują ją.",
    )

    objects = SlownikPolonQuerySet.as_manager()

    class Meta:
        abstract = True
        ordering = ("kod", "nazwa")

    def __str__(self):
        return self.nazwa

    @property
    def z_polon(self):
        return bool(self.kod)


def _unikalny_kod(nazwa_tabeli):
    return models.UniqueConstraint(
        fields=["kod"],
        condition=~Q(kod=""),
        name=f"{nazwa_tabeli}_kod_unikalny",
    )


class Rodzaj_Osiagniecia(SlownikPolon):
    """Rodzaj osiągnięcia artystycznego (POL-on: ``achievementKind``)."""

    kod_dyscypliny_polon = models.CharField(
        "Kod dyscypliny w POL-on",
        max_length=32,
        blank=True,
        default="",
        help_text="Dyscyplina artystyczna, dla której POL-on przewiduje ten "
        "rodzaj (np. DS010801N — sztuki filmowe i teatralne). Puste: rodzaj "
        "dostępny dla każdej dyscypliny.",
    )

    class Meta(SlownikPolon.Meta):
        verbose_name = "rodzaj osiągnięcia artystycznego"
        verbose_name_plural = "rodzaje osiągnięć artystycznych"
        constraints = [_unikalny_kod("oa_rodzaj")]

    def pasuje_do_dyscypliny(self, dyscyplina):
        if not self.kod_dyscypliny_polon or dyscyplina is None:
            return True
        return self.kod_dyscypliny_polon == kod_dyscypliny_polon(dyscyplina)


class Typ_Osiagniecia(SlownikPolon):
    """Typ osiągnięcia artystycznego (POL-on: ``achievementType``) — doprecyzowanie
    rodzaju."""

    rodzaj = models.ForeignKey(
        Rodzaj_Osiagniecia,
        models.PROTECT,
        related_name="typy",
        verbose_name="Rodzaj osiągnięcia",
    )

    class Meta(SlownikPolon.Meta):
        verbose_name = "typ osiągnięcia artystycznego"
        verbose_name_plural = "typy osiągnięć artystycznych"
        constraints = [_unikalny_kod("oa_typ")]


class Zasieg_Osiagniecia(SlownikPolon):
    """Zasięg (POL-on: ``range`` — ogólnopolski, międzynarodowy)."""

    class Meta(SlownikPolon.Meta):
        verbose_name = "zasięg osiągnięcia artystycznego"
        verbose_name_plural = "zasięgi osiągnięć artystycznych"
        constraints = [_unikalny_kod("oa_zasieg")]


class Kraj(SlownikPolon):
    """Kraj ze słownika POL-on (kod ISO 3166-1 alfa-2)."""

    class Meta(SlownikPolon.Meta):
        verbose_name = "kraj (słownik POL-on)"
        verbose_name_plural = "kraje (słownik POL-on)"
        ordering = ("nazwa",)
        constraints = [_unikalny_kod("oa_kraj")]


class TypAutora(models.TextChoices):
    """POL-on: ``artisticAuthorType``."""

    PRACOWNIK = "EMPLOYEE", "pracownik"
    DOKTORANT = "PHD_STUDENT", "doktorant"
    NIEZNANY = "UNKNOWN", "nieznany"


class StatusOsiagniecia(models.TextChoices):
    ZGLOSZONE = "zgloszone", "zgłoszone — czeka na akceptację"
    ZWROCONE = "zwrocone", "zwrócone do zgłaszającego"
    ZAAKCEPTOWANE = "zaakceptowane", "zaakceptowane"
    ODRZUCONE = "odrzucone", "odrzucone"


class Osiagniecie_ArtystyczneQuerySet(models.QuerySet):
    def zaakceptowane(self):
        return self.filter(status=StatusOsiagniecia.ZAAKCEPTOWANE)

    def publiczne(self):
        return self.zaakceptowane().filter(widoczne_publicznie=True)

    def autora(self, autor):
        return self.filter(autorzy_set__autor=autor).distinct()

    def w_latach(self, od_roku, do_roku):
        """Osiągnięcia zrealizowane LUB upublicznione w podanym okresie."""
        return self.filter(
            Q(rok_realizacji__gte=od_roku, rok_realizacji__lte=do_roku)
            | Q(rok_upublicznienia__gte=od_roku, rok_upublicznienia__lte=do_roku)
        )

    def po_roku(self):
        return self.order_by(
            models.F("rok_upublicznienia").desc(nulls_last=True),
            models.F("rok_realizacji").desc(nulls_last=True),
            "tytul",
        )


class Osiagniecie_Artystyczne(models.Model):
    # --- pola formularza POL-on (ArtisticAchievementAddRequest) ------------
    tytul = models.TextField("Tytuł", help_text="POL-on: tytuł osiągnięcia.")
    dyscyplina = models.ForeignKey(
        "bpp.Dyscyplina_Naukowa",
        models.PROTECT,
        verbose_name="Dyscyplina",
        related_name="+",
        help_text="Dyscyplina artystyczna, w której powstało osiągnięcie.",
    )
    rodzaj = models.ForeignKey(
        Rodzaj_Osiagniecia,
        models.PROTECT,
        verbose_name="Rodzaj osiągnięcia",
        related_name="+",
    )
    typ = models.ForeignKey(
        Typ_Osiagniecia,
        models.PROTECT,
        verbose_name="Typ osiągnięcia",
        related_name="+",
        null=True,
        blank=True,
    )
    kraj_realizacji = models.ForeignKey(
        Kraj,
        models.PROTECT,
        verbose_name="Kraj realizacji",
        related_name="+",
        null=True,
        blank=True,
    )
    rok_realizacji = models.PositiveSmallIntegerField(
        "Rok realizacji", null=True, blank=True, db_index=True
    )
    kraj_upublicznienia = models.ForeignKey(
        Kraj,
        models.PROTECT,
        verbose_name="Kraj pierwszego upublicznienia",
        related_name="+",
        null=True,
        blank=True,
    )
    rok_upublicznienia = models.PositiveSmallIntegerField(
        "Rok pierwszego upublicznienia", null=True, blank=True, db_index=True
    )
    charakterystyka = models.TextField(
        "Charakterystyka osiągnięcia",
        blank=True,
        default="",
        help_text="Krótki opis: czym jest osiągnięcie, gdzie i kiedy je "
        "pokazano, rola autora.",
    )
    zasieg = models.ForeignKey(
        Zasieg_Osiagniecia,
        models.PROTECT,
        verbose_name="Zasięg",
        related_name="+",
        null=True,
        blank=True,
    )
    nazwa_wydawcy = models.CharField(
        "Nazwa wydawcy / producenta",
        max_length=512,
        blank=True,
        default="",
        help_text="POL-on: nazwa wydawcy — wypełnij, jeśli osiągnięcie zostało "
        "wydane (np. nagranie, publikacja).",
    )

    # --- pola BPP ----------------------------------------------------------
    widoczne_publicznie = models.BooleanField(
        "Widoczne publicznie",
        default=True,
        help_text="Odznacz, żeby osiągnięcie nie było widoczne na publicznej "
        "stronie autora. W raporcie pracownika zostaje.",
    )
    status = models.CharField(
        "Status",
        max_length=16,
        choices=StatusOsiagniecia.choices,
        default=StatusOsiagniecia.ZAAKCEPTOWANE,
        db_index=True,
    )
    uwagi_zglaszajacego = models.TextField(
        "Uwagi zgłaszającego dla redaktora", blank=True, default=""
    )
    przyczyna_zwrotu = models.TextField(
        "Uwagi redaktora dla zgłaszającego",
        blank=True,
        default="",
        help_text="Przy zwrocie albo odrzuceniu zgłoszenia ten tekst trafi "
        "do zgłaszającego e-mailem.",
    )
    zglosil = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        models.SET_NULL,
        verbose_name="Zgłosił",
        null=True,
        blank=True,
        related_name="+",
    )
    utworzono = models.DateTimeField("Utworzono", auto_now_add=True)
    ostatnio_zmieniony = models.DateTimeField(
        "Ostatnio zmieniony", auto_now=True, db_index=True
    )

    # --- przyszła wysyłka do POL-on -----------------------------------------
    polon_id = models.UUIDField(
        "Identyfikator w POL-on",
        null=True,
        blank=True,
        editable=False,
        help_text="Nadawany przez POL-on po wysłaniu rekordu (obecnie "
        "rekordy nie są wysyłane).",
    )
    polon_wersja = models.PositiveIntegerField(
        "Wersja rekordu w POL-on", null=True, blank=True, editable=False
    )

    objects = Osiagniecie_ArtystyczneQuerySet.as_manager()

    class Meta:
        verbose_name = "osiągnięcie artystyczne"
        verbose_name_plural = "osiągnięcia artystyczne"
        ordering = ("-ostatnio_zmieniony",)

    def __str__(self):
        return self.tytul

    def get_absolute_url(self):
        return reverse("osiagniecia_artystyczne:szczegoly", args=(self.pk,))

    @property
    def rok(self):
        return self.rok_upublicznienia or self.rok_realizacji

    @property
    def zaakceptowane(self):
        return self.status == StatusOsiagniecia.ZAAKCEPTOWANE

    def moze_edytowac_zglaszajacy(self, user):
        return (
            user.is_authenticated
            and self.zglosil_id == user.pk
            and self.status in (StatusOsiagniecia.ZGLOSZONE, StatusOsiagniecia.ZWROCONE)
        )

    def clean(self):
        bledy = {}
        if self.rok_realizacji is None and self.rok_upublicznienia is None:
            bledy["rok_realizacji"] = (
                "Podaj rok realizacji albo rok pierwszego upublicznienia."
            )
        if (
            self.rodzaj_id
            and self.dyscyplina_id
            and not self.rodzaj.pasuje_do_dyscypliny(self.dyscyplina)
        ):
            bledy["rodzaj"] = (
                f"Rodzaj „{self.rodzaj}” nie należy do dyscypliny "
                f"„{self.dyscyplina.nazwa}” w słowniku POL-on."
            )
        if self.typ_id and self.rodzaj_id and self.typ.rodzaj_id != self.rodzaj_id:
            bledy["typ"] = f"Typ „{self.typ}” nie należy do rodzaju „{self.rodzaj}”."
        if bledy:
            raise ValidationError(bledy)

    def autorzy_dla_opisu(self):
        return self.autorzy_set.select_related("autor", "autor__tytul").order_by(
            "kolejnosc", "pk"
        )


class Osiagniecie_Artystyczne_Autor(models.Model):
    """Autor osiągnięcia (POL-on: ``ArtisticAuthorAddRequest``)."""

    rekord = models.ForeignKey(
        Osiagniecie_Artystyczne,
        models.CASCADE,
        related_name="autorzy_set",
    )
    autor = models.ForeignKey(
        "bpp.Autor",
        models.PROTECT,
        related_name="osiagniecia_artystyczne_set",
        verbose_name="Autor",
    )
    kolejnosc = models.PositiveSmallIntegerField("Kolejność", default=0)
    typ_autora = models.CharField(
        "Typ autora",
        max_length=16,
        choices=TypAutora.choices,
        default=TypAutora.PRACOWNIK,
        help_text="POL-on: pracownik, doktorant albo nieznany.",
    )
    dyscyplina = models.ForeignKey(
        "bpp.Dyscyplina_Naukowa",
        models.PROTECT,
        verbose_name="Dyscyplina autora",
        null=True,
        blank=True,
        related_name="+",
        help_text="Dyscyplina, do której autor przypisuje osiągnięcie.",
    )
    data_oswiadczenia = models.DateField(
        "Data oświadczenia",
        null=True,
        blank=True,
        help_text="POL-on: data oświadczenia autora (wypełnij, jeśli autor "
        "złożył oświadczenie).",
    )

    class Meta:
        verbose_name = "autor osiągnięcia artystycznego"
        verbose_name_plural = "autorzy osiągnięcia artystycznego"
        ordering = ("kolejnosc", "pk")
        constraints = [
            models.UniqueConstraint(
                fields=["rekord", "autor"], name="oa_autor_unikalny_w_rekordzie"
            )
        ]

    def __str__(self):
        return str(self.autor)


class Osiagniecie_Artystyczne_Nagroda(models.Model):
    """Nagroda lub wyróżnienie (POL-on: ``ArtisticAwardAddRequest``)."""

    rekord = models.ForeignKey(
        Osiagniecie_Artystyczne, models.CASCADE, related_name="nagrody"
    )
    nazwa_konkursu = models.CharField("Nazwa konkursu / nagrody", max_length=1000)
    rok = models.PositiveSmallIntegerField("Rok", null=True, blank=True)
    kraj = models.ForeignKey(
        Kraj,
        models.PROTECT,
        verbose_name="Kraj przyznania",
        null=True,
        blank=True,
        related_name="+",
    )
    instytucja = models.CharField(
        "Instytucja przyznająca", max_length=1000, blank=True, default=""
    )
    charakterystyka = models.TextField(
        "Charakterystyka nagrody", blank=True, default=""
    )

    class Meta:
        verbose_name = "nagroda lub wyróżnienie"
        verbose_name_plural = "nagrody i wyróżnienia"
        ordering = ("rok", "pk")

    def __str__(self):
        return self.nazwa_konkursu


class Osiagniecie_Artystyczne_Kolekcja(models.Model):
    """Prestiżowa kolekcja albo miejsce o szczególnym znaczeniu dla kultury
    (POL-on: ``ArtisticCollectionAddEditRequest``)."""

    rekord = models.ForeignKey(
        Osiagniecie_Artystyczne, models.CASCADE, related_name="kolekcje"
    )
    tytul_lub_miejsce = models.CharField("Nazwa kolekcji lub miejsca", max_length=1000)
    kraj = models.ForeignKey(
        Kraj,
        models.PROTECT,
        verbose_name="Kraj",
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = "kolekcja lub miejsce o szczególnym znaczeniu dla kultury"
        verbose_name_plural = "kolekcje i miejsca o szczególnym znaczeniu dla kultury"
        ordering = ("pk",)

    def __str__(self):
        return self.tytul_lub_miejsce


def waliduj_adres_lub_handle(wartosc):
    wartosc = (wartosc or "").strip()
    if HANDLE_RE.match(wartosc):
        return
    try:
        URLValidator(schemes=["http", "https"])(wartosc)
    except ValidationError as e:
        raise ValidationError(
            "Wpisz adres strony (https://…) albo handle rekordu, np. 20.500.12345/678."
        ) from e


class Osiagniecie_Artystyczne_Link(models.Model):
    """Odnośnik do materiałów dodatkowych — zwykle rekord w repozytorium
    (eRIKA, DSpace), w którym są zdjęcia, nagrania, recenzje."""

    rekord = models.ForeignKey(
        Osiagniecie_Artystyczne, models.CASCADE, related_name="linki"
    )
    adres = models.CharField(
        "Adres lub handle",
        max_length=1000,
        validators=[waliduj_adres_lub_handle],
        help_text="Adres rekordu w repozytorium (np. w eRIKA) albo sam "
        "handle, np. 20.500.12345/678.",
    )
    opis = models.CharField(
        "Opis",
        max_length=255,
        blank=True,
        default="",
        help_text="Np. „Zdjęcia z wystawy w repozytorium eRIKA”.",
    )

    class Meta:
        verbose_name = "link do materiałów dodatkowych"
        verbose_name_plural = "linki do materiałów dodatkowych"
        ordering = ("pk",)

    def __str__(self):
        return self.opis or self.adres

    @property
    def url(self):
        adres = self.adres.strip()
        if HANDLE_RE.match(adres):
            return HANDLE_RESOLVER + adres
        return adres
