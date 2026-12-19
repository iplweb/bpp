from denorm import denormalized, depend_on_fields, depend_on_related
from dirtyfields.dirtyfields import DirtyFieldsMixin
from django.contrib.contenttypes.fields import GenericRelation
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import CASCADE, PROTECT, SET_NULL, JSONField, Q

from bpp.models import (
    BazaModeluStreszczen,
    BazaModeluTytulow,
    ManagerModeliZOplataZaPublikacjeMixin,
    MaProcentyMixin,
    ModelZeSlowamiKluczowymi,
    ModelZKwartylami,
    ModelZOplataZaPublikacje,
    parse_informacje,
    wez_zakres_stron,
)
from bpp.models.abstract import (
    BazaModeluOdpowiedzialnosciAutorow,
    DodajAutoraMixin,
    DwaTytuly,
    ModelOpcjonalnieNieEksportowanyDoAPI,
    ModelPunktowany,
    ModelRecenzowany,
    ModelTypowany,
    ModelWybitny,
    ModelZAbsolutnymUrl,
    ModelZAdnotacjami,
    ModelZCharakterem,
    ModelZDanymiBadawczymi,
    ModelZDOI,
    ModelZeStatusem,
    ModelZeSzczegolami,
    ModelZeZnakamiWydawniczymi,
    ModelZInformacjaZ,
    ModelZISSN,
    ModelZKonferencja,
    ModelZLiczbaCytowan,
    ModelZMiejscemPrzechowywania,
    ModelZNumeremZeszytu,
    ModelZOpenAccess,
    ModelZOpenAccessMiesiacIRokUdostepnienia,
    ModelZPBN_UID,
    ModelZPolamiEwaluacjiPBN,
    ModelZPrzeliczaniemDyscyplin,
    ModelZPubmedID,
    ModelZRokiem,
    ModelZWWW,
    Wydawnictwo_Baza,
)
from bpp.models.soft_delete import (
    BppDzieckoPublikacjiMixin,
    BppPublikacjaSoftDeleteMixin,
    BppSoftDeleteManager,
)
from bpp.models.system import Zewnetrzna_Baza_Danych
from bpp.models.util import ZapobiegajNiewlasciwymCharakterom
from import_common.normalization import normalize_numer_zeszytu


class Wydawnictwo_Ciagle_Autor(
    DirtyFieldsMixin,
    BppDzieckoPublikacjiMixin,
    BazaModeluOdpowiedzialnosciAutorow,
):
    """Powiązanie autora do wydawnictwa ciągłego."""

    rekord = models.ForeignKey(
        "Wydawnictwo_Ciagle",
        CASCADE,
        related_name="autorzy_set",
        # Auto-indeks FK redundantny: unique_together ma rekord jako kolumnę
        # wiodącą — pokrywa lookup po rekord i kaskadę usuwania.
        db_index=False,
    )

    class Meta:
        verbose_name = "powiązanie autora z wyd. ciągłym"
        verbose_name_plural = "powiązania autorów z wyd. ciągłymi"
        app_label = "bpp"
        ordering = ("kolejnosc",)
        # Unikalność (rekord, kolejnosc) pilnuje w bazie odroczone ograniczenie
        # (migracja 0132) -- celowo NIE ma go tutaj, bo Django sprawdzałoby je
        # wierszami osobno i blokowało zamianę autorów miejscami w adminie.
        # W formsecie inline'a sprawdza je ``_sprawdz_powtorzona_kolejnosc``.
        unique_together = [
            ("rekord", "autor", "typ_odpowiedzialnosci"),
        ]


class ModelZOpenAccessWydawnictwoCiagle(
    ModelZOpenAccess, ModelZOpenAccessMiesiacIRokUdostepnienia
):
    openaccess_tryb_dostepu = models.ForeignKey(
        "Tryb_OpenAccess_Wydawnictwo_Ciagle",
        SET_NULL,
        verbose_name="OpenAccess: tryb dostępu",
        blank=True,
        null=True,
    )

    class Meta:
        abstract = True


class Wydawnictwo_Ciagle_Manager(
    ManagerModeliZOplataZaPublikacjeMixin, BppSoftDeleteManager
):
    """Menedżer opłat PRZEPLECIONY z filtrem soft-delete (faza 02).

    Nośna jest DRUGA BAZA, nie kolejność. Do fazy 02 stało tu
    ``models.Manager``, więc ``objects`` w ogóle nie znało ``deleted_at``
    i pokazywało kosz — mimo że model dziedziczył już
    ``BppPublikacjaSoftDeleteMixin`` (menedżer zadeklarowany w ciele klasy
    przesłania ten wniesiony przez bazę abstrakcyjną). Podmiana na
    ``BppSoftDeleteManager`` to naprawia.

    Kolejność baz jest natomiast WYŁĄCZNIE konwencją (mixiny przed klasą
    bazową) — sprawdzone mutacyjnie: odwrócenie jej nie zmienia zachowania.
    Powód: ``ManagerModeliZOplataZaPublikacjeMixin`` NIE jest menedżerem,
    tylko czystym mixinem z jedną metodą (``self.exclude(...)``), więc nie
    wnosi własnego ``get_queryset()`` i nie ma o co konkurować w MRO.
    Dzięki temu ``rekordy_z_oplata()`` operuje na już-przefiltrowanym
    querysecie bez jednej linijki kodu o soft-delete.
    """


class Wydawnictwo_Ciagle(
    BppPublikacjaSoftDeleteMixin,
    ZapobiegajNiewlasciwymCharakterom,
    Wydawnictwo_Baza,
    DwaTytuly,
    ModelZRokiem,
    ModelZeStatusem,
    ModelZAbsolutnymUrl,
    ModelZWWW,
    ModelZPubmedID,
    ModelZDOI,
    ModelZDanymiBadawczymi,
    ModelRecenzowany,
    ModelPunktowany,
    ModelTypowany,
    ModelZeSzczegolami,
    ModelZeSlowamiKluczowymi,
    ModelZISSN,
    ModelZInformacjaZ,
    ModelZAdnotacjami,
    ModelZCharakterem,
    ModelZOpenAccessWydawnictwoCiagle,
    ModelZeZnakamiWydawniczymi,
    ModelZNumeremZeszytu,
    ModelZKonferencja,
    ModelWybitny,
    ModelZPBN_UID,
    ModelZPolamiEwaluacjiPBN,
    ModelZOplataZaPublikacje,
    ModelZLiczbaCytowan,
    ModelZMiejscemPrzechowywania,
    ModelOpcjonalnieNieEksportowanyDoAPI,
    MaProcentyMixin,
    DodajAutoraMixin,
    DirtyFieldsMixin,
    ModelZPrzeliczaniemDyscyplin,
    ModelZKwartylami,
):
    """Wydawnictwo ciągłe, czyli artykuły z czasopism, komentarze, listy
    do redakcji, publikacje w suplemencie, etc."""

    autor_rekordu_klass = Wydawnictwo_Ciagle_Autor
    autorzy = models.ManyToManyField("Autor", through=autor_rekordu_klass)

    # Odwrotna strona ``Nagroda`` (GenericForeignKey) — jak w zwartych.
    # Potrzebna do śledzenia nagród w historii wersji (FD#587); nie tworzy
    # kolumny, więc bez migracji.
    nagrody = GenericRelation("bpp.Nagroda")

    zrodlo = models.ForeignKey(
        "Zrodlo", null=True, verbose_name="Źródło", on_delete=models.SET_NULL
    )

    # To pole nie służy w bazie danych do niczego - jedyne co, to w adminie
    # w wygodny sposób chcemy wyświetlić przycisk 'uzupelnij punktacje', jak
    # się okazuje, przy używaniu standardowych procedur w Django jest to
    # z tego co na dziś dzień umiem, mocno utrudnione.
    uzupelnij_punktacje = models.BooleanField(default=False)

    class Meta:
        verbose_name = "wydawnictwo ciągłe"
        verbose_name_plural = "wydawnictwa ciągłe"
        app_label = "bpp"
        indexes = [
            # Indeks CZĘŚCIOWY (`WHERE deleted_at IS NOT NULL`) — ten sam
            # wzorzec i to samo uzasadnienie, co `wc_autor_deleted_at_idx`
            # wyżej (faza 01): predykat `deleted_at IS NULL` pasuje do ~100%
            # wierszy, więc planner nigdy nie wybrałby pod niego indeksu, a
            # pełny btree byłby wyłącznie kosztem (rozmiar + wpis przy
            # każdym INSERT/UPDATE publikacji). Selektywne jest zapytanie
            # ODWROTNE — kosz/audyt (`deleted_objects`) — i to ono dostaje
            # tu mikroskopijny indeks. KANONICZNE UZASADNIENIE dla
            # wszystkich pięciu tabel publikacji.
            models.Index(
                fields=["deleted_at"],
                name="wc_deleted_at_idx",
                condition=Q(deleted_at__isnull=False),
            ),
        ]

    def punktacja_zrodla(self):
        """Funkcja - skrót do użycia w templatkach, zwraca punktację zrodla
        za rok z tego rekordu (self)"""

        from bpp.models.zrodlo import Punktacja_Zrodla

        if hasattr(self, "zrodlo_id") and self.zrodlo_id is not None:
            try:
                return self.zrodlo.punktacja_zrodla_set.get(rok=self.rok)
            except Punktacja_Zrodla.DoesNotExist:
                pass

    def numer_wydania(self):  # issue
        # „0” to nie numer zeszytu, tylko znacznik trybu ciągłego (FD#742).
        if hasattr(self, "nr_zeszytu"):
            if self.nr_zeszytu:
                return normalize_numer_zeszytu(self.nr_zeszytu)

        return normalize_numer_zeszytu(parse_informacje(self.informacje, "numer"))

    def w_trybie_ciaglym(self):
        """Czy „Nr zeszytu” to „0” — tak Crossref oznacza artykuły
        publikowane na bieżąco w ramach tomu, bez zeszytów (FD#742)."""
        nr = (self.nr_zeszytu or "").strip()
        return bool(nr) and normalize_numer_zeszytu(nr) is None

    def numer_tomu(self):
        if hasattr(self, "tom"):
            if self.tom:
                return self.tom
        return parse_informacje(self.informacje, "tom")

    def zakres_stron(self):
        if self.strony:
            return self.strony
        else:
            strony = wez_zakres_stron(self.szczegoly)
            if strony:
                return strony

    objects = Wydawnictwo_Ciagle_Manager()

    #
    # Cache framework by django-denorm-iplweb
    #

    # ``slug`` nie jest daną wejściową żadnego innego pola denorm —
    # przeliczenie sluga nie może przeliczać opisu i punktacji rekordu.
    denorm_always_skip = ("ostatnio_zmieniony", "slug")

    @denormalized(JSONField, blank=True, null=True)
    @depend_on_related(
        "bpp.Wydawnictwo_Ciagle_Autor",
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

    def informacje_z_pol_dla_opisu(self):
        """Zastępcze „Informacje” do opisu bibliograficznego (FD#724).

        Gdy redaktor nie wpisał „Informacji” (typowe dla rekordów z importu
        z PBN i z importera publikacji), opis składamy z pól Rok, Tom,
        Nr zeszytu, a — gdy puste są też „Szczegóły” — także Strony, np.
        „2026, t. 26, nr 3, s. 12-34”. Ręcznie wpisanych „Informacji” nie
        ruszamy (zwracamy pusty ciąg), żeby niczego nie dublować.
        """
        if self.informacje:
            return ""

        czesci = []
        if self.rok:
            czesci.append(str(self.rok))
        if self.tom:
            czesci.append(f"t. {self.tom}")
        if nr_zeszytu := normalize_numer_zeszytu(self.nr_zeszytu):
            czesci.append(f"nr {nr_zeszytu}")
        strony = (self.strony or "").strip().rstrip(".,").strip()
        if strony and not self.szczegoly:
            # „s.” tylko przed samym zakresem/numerem strony. Wartości z własnym
            # przedrostkiem („s. 55–60”, „pp. 12-15”, „art. 16579”) zostają
            # jak są; końcową kropkę ucinamy, bo szablon stawia własną.
            if strony[0].isdigit():
                strony = f"s. {strony}"
            czesci.append(strony)
        return ", ".join(czesci)

    @denormalized(models.TextField, default="")
    @depend_on_related(
        "bpp.Wydawnictwo_Ciagle_Autor",
        only=("zapisany_jako", "typ_odpowiedzialnosci_id", "kolejnosc"),
    )
    @depend_on_related("bpp.Zrodlo", only=("nazwa", "skrot"))
    @depend_on_related("bpp.Charakter_Formalny")
    @depend_on_related("bpp.Typ_KBN")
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
    @depend_on_related("bpp.Wydawnictwo_Ciagle_Autor", only=("kolejnosc",))
    def opis_bibliograficzny_autorzy_cache(self):
        return [
            f"{x.autor.nazwisko} {x.autor.imiona}" for x in self.autorzy_dla_opisu()
        ]

    @denormalized(models.TextField, blank=True, null=True)
    @depend_on_related(
        "bpp.Wydawnictwo_Ciagle_Autor",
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
        """Export this publication to BibTeX format."""
        from bpp.export.bibtex import wydawnictwo_ciagle_to_bibtex

        return wydawnictwo_ciagle_to_bibtex(self)

    def clean(self):
        DwaTytuly.clean(self)
        ModelZeSzczegolami.clean(self)
        ModelZOplataZaPublikacje.clean(self)
        ModelZOpenAccessMiesiacIRokUdostepnienia.clean(self)


class Wydawnictwo_Ciagle_Zewnetrzna_Baza_Danych(
    BppDzieckoPublikacjiMixin, models.Model
):
    rekord = models.ForeignKey(
        Wydawnictwo_Ciagle, CASCADE, related_name="zewnetrzna_baza_danych"
    )
    baza = models.ForeignKey(Zewnetrzna_Baza_Danych, PROTECT)
    info = models.CharField(
        verbose_name="Informacje dodatkowe", max_length=512, blank=True, default=""
    )

    class Meta:
        verbose_name = "powiązanie wyd. ciągłego z zewn. bazą danych"
        verbose_name_plural = "powiązania wyd. ciągłych z zewn. bazami danych"

    def __str__(self):
        return f"{self.baza}"


class Wydawnictwo_Ciagle_Tytul(BazaModeluTytulow):
    rekord = models.ForeignKey(
        Wydawnictwo_Ciagle, CASCADE, related_name="dodatkowe_tytuly"
    )

    class Meta:
        verbose_name = "dodatkowy tytuł wydawnictwa ciągłego"
        verbose_name_plural = "dodatkowe tytuły wydawnictw ciągłych"
        unique_together = [("rekord", "kod_jezyka_pbn")]

    def __str__(self):
        return f"Tytuł rekordu {self.rekord_id} w języku {self.kod_jezyka_pbn}"


class Wydawnictwo_Ciagle_Streszczenie(BppDzieckoPublikacjiMixin, BazaModeluStreszczen):
    rekord = models.ForeignKey(Wydawnictwo_Ciagle, CASCADE, related_name="streszczenia")

    class Meta:
        verbose_name = "streszczenie wydawnictwa ciągłego"
        verbose_name_plural = "streszczenia wydawnictw ciągłych"

    def __str__(self):
        try:
            str(self.rekord)
        except Wydawnictwo_Ciagle.DoesNotExist:
            # Może nie istnieć w sytuacji, gdy jesteśmy w trakcie kasowania rekordu, zaś easyaudit
            # chce zalogować takie wydarzenie.
            return f"Streszczenie usuniętego rekordu o ID: {self.rekord_id}"

        if self.jezyk_streszczenia_id is not None:
            return (
                f"Streszczenie rekordu {self.rekord} w języku {self.jezyk_streszczenia}"
            )
        return f"Streszczenie rekordu {self.rekord}"
