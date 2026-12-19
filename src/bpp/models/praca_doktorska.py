from denorm import denormalized, depend_on_fields, depend_on_related
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import PROTECT, SET_NULL, Q
from django.utils.functional import cached_property

from bpp.models import (
    Charakter_Formalny,
    ModelZOplataZaPublikacje,
    ModelZPBN_UID,
    NieMaProcentowMixin,
)
from bpp.models.abstract import DwaTytuly
from bpp.models.slowniki_stale import cached_if_found, wpis_slownika
from bpp.models.soft_delete import BppPublikacjaSoftDeleteMixin

from .autor import Autor
from .struktura import Jednostka
from .system import Typ_Odpowiedzialnosci
from .wydawnictwo_zwarte import Wydawnictwo_Zwarte_Baza


class Praca_Doktorska_Baza(
    NieMaProcentowMixin,
    ModelZPBN_UID,
    ModelZOplataZaPublikacje,
    Wydawnictwo_Zwarte_Baza,
):
    jednostka = models.ForeignKey(Jednostka, PROTECT)

    @property
    def autorzy_set(self):
        class FakeAutorDoktoratuHabilitacji:
            autor = self.autor
            jednostka = self.jednostka
            zapisany_jako = f"{self.autor.nazwisko or ''} {self.autor.imiona or ''}"

        class FakeSet(list):
            def all(self):
                return self

            def first(self):
                # Doktorat/habilitacja ma dokładnie jednego autora (pole
                # `autor`, nie relacja M2M), ale kod wołający traktuje wynik
                # jak queryset. Bez `first()` leciał AttributeError — m.in.
                # w bpp.export.bibtex.generate_bibtex_key.
                return self[0] if self else None

            def select_related(self, *args, **kw):
                return self

            def odpiete_dyscypliny(self, *args, **kw):
                return FakeSet([])

            def exclude(self, *args, **kw):
                return self

            def exists(self):
                # NIE jest to sprzeczność z `first()` powyżej. `exists()` na
                # FakeSet jest osiągalne wyłącznie po łańcuchu `exclude(...)`
                # (patrz Rekord.ma_odpiete_dyscypliny), a `exclude()` tutaj
                # IGNORUJE warunki i zwraca self. Twarde False znaczy więc
                # „brak autorów z odpiętą dyscypliną", nie „brak autorów" —
                # doktorat nie ma czego odpinać. Gdyby zwracało True, strona
                # rekordu renderowałaby pusty box „odpięte dyscypliny".
                return False

        ret = FakeAutorDoktoratuHabilitacji()
        ret.typ_odpowiedzialnosci = (
            _Praca_Doktorska_PropertyCache.typ_odpowiedzialnosci_autor
        )
        return FakeSet([ret])

    def autorzy_dla_opisu(self):
        return self.autorzy_set

    class Meta:
        abstract = True

    #
    # Cache framework by django-denorm-iplweb
    #

    # ``slug`` nie jest daną wejściową żadnego innego pola denorm —
    # przeliczenie sluga nie może przeliczać opisu i punktacji rekordu.
    denorm_always_skip = ("ostatnio_zmieniony", "slug")

    @denormalized(models.TextField, default="")
    @depend_on_related(
        "bpp.Autor",
        foreign_key="autor",
        only=("nazwisko", "imiona", "tytul_id"),
    )
    @depend_on_related("bpp.Jednostka", only=("nazwa", "skrot", "wydzial_id"))
    @depend_on_related("bpp.Status_Korekty")
    def opis_bibliograficzny_cache(self):
        return self.opis_bibliograficzny()

    @denormalized(ArrayField, base_field=models.TextField(), blank=True, null=True)
    @depend_on_related(
        "bpp.Autor",
        foreign_key="autor",
        only=(
            "nazwisko",
            "imiona",
        ),
    )
    @depend_on_fields("autor_id")
    def opis_bibliograficzny_autorzy_cache(self):
        return [f"{self.autor.nazwisko} {self.autor.imiona}"]

    @denormalized(models.TextField, blank=True, null=True)
    @depend_on_related(
        "bpp.Autor",
        foreign_key="autor",
        only=(
            "nazwisko",
            "imiona",
        ),
    )
    @depend_on_fields("autor_id")
    def opis_bibliograficzny_zapisani_autorzy_cache(self):
        return f"{self.autor.nazwisko} {self.autor.imiona}"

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


class _Praca_Doktorska_PropertyCache:
    # Brak wpisu w słowniku -> None (nie DoesNotExist); patrz slowniki_stale.
    @cached_if_found
    def charakter_formalny(self):
        return wpis_slownika(Charakter_Formalny, skrot="D")

    @cached_if_found
    def typ_odpowiedzialnosci_autor(self):
        return wpis_slownika(Typ_Odpowiedzialnosci, skrot="aut.")


_Praca_Doktorska_PropertyCache = _Praca_Doktorska_PropertyCache()


class Praca_Doktorska(BppPublikacjaSoftDeleteMixin, Praca_Doktorska_Baza):
    # PROTECT — patrz komentarz przy ``BazaModeluOdpowiedzialnosciAutorow.
    # autor``. Doktorat bez autora nie ma sensu jako rekord bibliograficzny.
    autor = models.ForeignKey(Autor, PROTECT)

    promotor = models.ForeignKey(
        Autor, SET_NULL, related_name="promotor_doktoratu", blank=True, null=True
    )

    @cached_property
    def charakter_formalny(self):
        return _Praca_Doktorska_PropertyCache.charakter_formalny

    class Meta:
        verbose_name = "praca doktorska"
        verbose_name_plural = "prace doktorskie"
        app_label = "bpp"
        ordering = ("rok", "tytul_oryginalny")
        indexes = [
            # Indeks CZĘŚCIOWY — uzasadnienie przy `wc_deleted_at_idx`
            # (`wydawnictwo_ciagle.py`, Meta klasy Wydawnictwo_Ciagle).
            models.Index(
                fields=["deleted_at"],
                name="pdok_deleted_at_idx",
                condition=Q(deleted_at__isnull=False),
            ),
        ]

    def clean(self):
        DwaTytuly.clean(self)
        ModelZOplataZaPublikacje.clean(self)

    def to_bibtex(self):
        """Export this doctoral thesis to BibTeX format."""
        from bpp.export.bibtex import praca_doktorska_to_bibtex

        return praca_doktorska_to_bibtex(self)
