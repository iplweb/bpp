from denorm import denormalized, depend_on_fields, depend_on_related
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import CASCADE, PROTECT, SET_NULL, JSONField, Q
from django.utils.functional import cached_property

from bpp.models import (
    BazaModeluOdpowiedzialnosciAutorow,
    ModelOpcjonalnieNieEksportowanyDoAPI,
    ModelPunktowany,
    ModelRecenzowany,
    ModelZAdnotacjami,
    ModelZeSlowamiKluczowymi,
    ModelZeStatusem,
    ModelZeSzczegolami,
    ModelZInformacjaZ,
    ModelZPrzeliczaniemDyscyplin,
    ModelZRokiem,
    ModelZWWW,
)
from bpp.models.abstract import (
    DodajAutoraMixin,
    MaProcentyMixin,
    ModelZAbsolutnymUrl,
    RekordBPPBaza,
)
from bpp.models.autor import Autor
from bpp.models.slowniki_stale import cached_if_found, wpis_slownika
from bpp.models.soft_delete import (
    BppDzieckoPublikacjiMixin,
    BppPublikacjaSoftDeleteMixin,
)
from bpp.models.system import Charakter_Formalny, Jezyk
from bpp.util import safe_tytul_html


class Patent_Autor(BppDzieckoPublikacjiMixin, BazaModeluOdpowiedzialnosciAutorow):
    """Powiązanie autora do patentu."""

    rekord = models.ForeignKey(
        "Patent",
        CASCADE,
        related_name="autorzy_set",
        # Auto-indeks FK redundantny: unique_together ma rekord jako kolumnę
        # wiodącą — pokrywa lookup po rekord i kaskadę usuwania.
        db_index=False,
    )

    class Meta:
        verbose_name = "powiązanie autora z patentem"
        verbose_name_plural = "powiązania autorów z patentami"
        app_label = "bpp"
        ordering = ("kolejnosc",)
        # Unikalność (rekord, kolejnosc) pilnuje w bazie odroczone ograniczenie
        # (migracja 0132) -- celowo NIE ma go tutaj, bo Django sprawdzałoby je
        # wierszami osobno i blokowało zamianę autorów miejscami w adminie.
        # W formsecie inline'a sprawdza je ``_sprawdz_powtorzona_kolejnosc``.
        unique_together = [
            ("rekord", "autor", "typ_odpowiedzialnosci"),
        ]


class _Patent_PropertyCache:
    # Brak wpisu w słowniku -> None (nie DoesNotExist); patrz slowniki_stale.
    @cached_if_found
    def charakter_formalny(self):
        return wpis_slownika(Charakter_Formalny, skrot="PAT")

    @cached_if_found
    def jezyk(self):
        return wpis_slownika(Jezyk, nazwa__icontains="polski")


_Patent_PropertyCache = _Patent_PropertyCache()


class TypPatentu(models.TextChoices):
    """Klasyfikacja niezależna od słownika „Rodzaj prawa patentowego”
    (patent / wzór użytkowy / wzór przemysłowy)."""

    POLSKI = "polski", "polski"
    ZAGRANICZNY = "zagraniczny", "zagraniczny"


class Patent(
    BppPublikacjaSoftDeleteMixin,
    RekordBPPBaza,
    ModelZRokiem,
    ModelZeStatusem,
    ModelZWWW,
    ModelRecenzowany,
    ModelPunktowany,
    ModelZeSzczegolami,
    ModelZeSlowamiKluczowymi,
    ModelZInformacjaZ,
    ModelZAdnotacjami,
    MaProcentyMixin,
    DodajAutoraMixin,
    ModelZAbsolutnymUrl,
    ModelOpcjonalnieNieEksportowanyDoAPI,
    ModelZPrzeliczaniemDyscyplin,
):
    tytul_oryginalny = models.TextField("Tytuł oryginalny", db_index=True)

    data_zgloszenia = models.DateField("Data zgłoszenia", null=True, blank=True)

    numer_zgloszenia = models.CharField(  # noqa: DJ001
        # legacy null=True (jest na produkcji); zmiana wymagałaby migracji.
        "Numer zgłoszenia",
        max_length=255,
        null=True,
        blank=True,
    )

    data_decyzji = models.DateField("Data decyzji", null=True, blank=True)

    data_opublikowania = models.DateField(
        "Data opublikowania",
        null=True,
        blank=True,
        help_text="Data ogłoszenia o udzieleniu prawa, np. w „Wiadomościach "
        "Urzędu Patentowego”. Niezależna od daty decyzji.",
    )

    numer_prawa_wylacznego = models.CharField(  # noqa: DJ001
        # legacy null=True (jest na produkcji); zmiana wymagałaby migracji.
        "Numer prawa wyłącznego",
        max_length=255,
        null=True,
        blank=True,
    )

    rodzaj_prawa = models.ForeignKey(
        "bpp.Rodzaj_Prawa_Patentowego", PROTECT, null=True, blank=True
    )

    wdrozenie = models.BooleanField("Wdrożenie", null=True, blank=True, default=None)

    wydzial = models.ForeignKey("bpp.Jednostka", SET_NULL, null=True, blank=True)

    uprawnieni = models.TextField(
        "Uprawnieni",
        blank=True,
        default="",
        help_text="Podmioty uprawnione z patentu — także spoza uczelni — "
        "wpisane tak, jak mają się pojawić w opisie bibliograficznym, np. "
        "„Politechnika X, Uniwersytet Y, Warszawa”. "
        "Powiązanie z jednostką uczelni (do raportów) wybierz w polu "
        "„Wydzial”.",
    )

    typ_patentu = models.CharField(
        "Typ patentu",
        max_length=16,
        choices=TypPatentu.choices,
        blank=True,
        default="",
        help_text="Polski albo zagraniczny. Rodzaj prawa (patent, wzór "
        "użytkowy…) wybierz w polu „Rodzaj prawa”.",
    )

    kraj = models.CharField(
        "Kraj",
        max_length=100,
        blank=True,
        default="",
        help_text="Kraj, w którym udzielono prawa. Wypełnij tylko dla "
        "patentu zagranicznego.",
    )

    pierwszenstwo_nr_zgloszenia = models.CharField(
        "Pierwszeństwo z polskiego patentu o nr zgłoszenia",
        max_length=255,
        blank=True,
        default="",
        help_text="Numer zgłoszenia polskiego patentu, z którego patent "
        "zagraniczny wywodzi pierwszeństwo, np. „P.123456”. Wpisz numer "
        "ręcznie — także wtedy, gdy polski patent jest w bazie (numery nie "
        "zawsze są takie same jak w polu „Numer zgłoszenia”). Wypełnij tylko "
        "dla patentu zagranicznego.",
    )

    autor_rekordu_klass = Patent_Autor
    autorzy = models.ManyToManyField(Autor, through=autor_rekordu_klass)

    class Meta:
        verbose_name = "patent"
        verbose_name_plural = "patenty"
        app_label = "bpp"
        indexes = [
            # Indeks CZĘŚCIOWY — uzasadnienie przy `wc_deleted_at_idx`
            # (`wydawnictwo_ciagle.py`, Meta klasy Wydawnictwo_Ciagle).
            models.Index(
                fields=["deleted_at"],
                name="patent_deleted_at_idx",
                condition=Q(deleted_at__isnull=False),
            ),
        ]

    def __str__(self):
        return self.tytul_oryginalny

    @cached_property
    def charakter_formalny(self):
        return _Patent_PropertyCache.charakter_formalny

    @cached_property
    def jezyk(self):
        return _Patent_PropertyCache.jezyk

    def clean(self):
        # DwaTytuly.clean() w wydaniu jedno-tytułowym...
        self.tytul_oryginalny = safe_tytul_html(self.tytul_oryginalny)
        ModelZeSzczegolami.clean(self)

        self.uprawnieni = (self.uprawnieni or "").strip()
        self.kraj = (self.kraj or "").strip()
        self.pierwszenstwo_nr_zgloszenia = (
            self.pierwszenstwo_nr_zgloszenia or ""
        ).strip()
        if self.typ_patentu != TypPatentu.ZAGRANICZNY:
            bledy = {}
            if self.kraj:
                bledy["kraj"] = (
                    "Kraj podaje się tylko dla patentu zagranicznego "
                    "— ustaw „Typ patentu” na „zagraniczny” albo wyczyść "
                    "to pole."
                )
            if self.pierwszenstwo_nr_zgloszenia:
                bledy["pierwszenstwo_nr_zgloszenia"] = (
                    "Pierwszeństwo z polskiego patentu podaje się tylko dla "
                    "patentu zagranicznego — ustaw „Typ patentu” na "
                    "„zagraniczny” albo wyczyść to pole."
                )
            if bledy:
                raise ValidationError(bledy)

    def typ_patentu_z_krajem(self):
        """„zagraniczny / Kanada”, „polski” albo pusty napis."""
        typ = self.get_typ_patentu_display() if self.typ_patentu else ""
        return " / ".join(x for x in (typ, self.kraj) if x)

    def adres_publikacji_dla_opisu(self):
        return self.public_www or self.www or ""

    def ma_dane_patentowe_w_opisie(self):
        return bool(
            self.dane_patentowe_dla_opisu() or self.adres_publikacji_dla_opisu()
        )

    def dane_patentowe_dla_opisu(self):
        """Pary (etykieta, wartość) dopisywane do opisu bibliograficznego.

        Zwraca WYŁĄCZNIE pola wypełnione — szablon łączy je przecinkami, więc
        puste pole nie zostawia po sobie ani etykiety, ani separatora.
        """
        ret = []
        strony = (self.strony or "").strip()
        # „Strony” bywały dotąd wpisywane do „Szczegółów” — nie powtarzaj.
        if strony and strony not in (self.szczegoly or ""):
            ret.append(("s.", strony))
        if self.numer_zgloszenia:
            ret.append(("Nr zgłoszenia:", self.numer_zgloszenia))
        # FD#449: we wzorcu patentu zagranicznego pierwszeństwo stoi tam,
        # gdzie przy polskim numer zgłoszenia — przed datą zgłoszenia.
        if self.pierwszenstwo_nr_zgloszenia:
            ret.append(
                (
                    "Pierwszeństwo z polskiego patentu o nr zgłoszenia:",
                    self.pierwszenstwo_nr_zgloszenia,
                )
            )
        for etykieta, data in (
            ("Data zgłoszenia:", self.data_zgloszenia),
            ("Data decyzji:", self.data_decyzji),
            ("Data opublikowania:", self.data_opublikowania),
        ):
            if data:
                ret.append((etykieta, data.strftime("%d.%m.%Y")))
        return ret

    def save(self, *args, **kwargs):
        # Egzekwuj sanityzację tytułu także na ścieżce objects.create()/import,
        # która nie woła full_clean().
        self.tytul_oryginalny = safe_tytul_html(self.tytul_oryginalny)
        return super().save(*args, **kwargs)

    #
    # Cache framework by django-denorm-iplweb
    #

    # ``slug`` nie jest daną wejściową żadnego innego pola denorm —
    # przeliczenie sluga nie może przeliczać opisu i punktacji rekordu.
    denorm_always_skip = ("ostatnio_zmieniony", "slug")

    @denormalized(JSONField, blank=True, null=True)
    @depend_on_related(
        "bpp.Patent_Autor",
        only=(
            "autor_id",
            "jednostka_id",
            "typ_odpowiedzialnosci_id",
            "afiliuje",
            "dyscyplina_naukowa_id",
            "upowaznienie_pbn",
            "przypieta",
        ),
    )
    def cached_punkty_dyscyplin(self):
        # TODO: idealnie byłoby uzależnić zmiane od pola 'rok' które by było identyczne
        # dla bpp.Poziom_Wydawcy, rok i id z nadrzędnego. Składnia SQLowa ewentualnie
        # jakis zapis django-podobny mile widziany.
        return self.przelicz_punkty_dyscyplin()

    @denormalized(models.TextField, default="")
    @depend_on_related(
        "bpp.Patent_Autor",
        only=("zapisany_jako", "typ_odpowiedzialnosci_id", "kolejnosc"),
    )
    @depend_on_related("bpp.Status_Korekty")
    def opis_bibliograficzny_cache(self):
        return self.opis_bibliograficzny()

    @denormalized(ArrayField, base_field=models.TextField(), blank=True, null=True)
    @depend_on_related(
        "bpp.Autor",
        only=(
            "nazwisko",
            "imiona",
        ),
    )
    @depend_on_related("bpp.Patent_Autor", only=("kolejnosc",))
    def opis_bibliograficzny_autorzy_cache(self):
        return [
            f"{x.autor.nazwisko} {x.autor.imiona}" for x in self.autorzy_dla_opisu()
        ]

    @denormalized(models.TextField, blank=True, null=True)
    @depend_on_related(
        "bpp.Patent_Autor",
        only=("zapisany_jako", "kolejnosc"),
    )
    def opis_bibliograficzny_zapisani_autorzy_cache(self):
        return ", ".join([x.zapisany_jako for x in self.autorzy_dla_opisu()])

    # Slug zależy tylko od tytułu (``get_slug``) — autorzy i źródło nie
    # zmieniają adresu strony rekordu.
    @denormalized(
        models.SlugField,
        max_length=400,
        unique=True,
        db_index=True,
        null=True,
        blank=True,
    )
    @depend_on_fields("tytul_oryginalny")
    def slug(self):
        return self.get_slug()

    def to_bibtex(self):
        """Export this patent to BibTeX format."""
        from bpp.export.bibtex import patent_to_bibtex

        return patent_to_bibtex(self)
