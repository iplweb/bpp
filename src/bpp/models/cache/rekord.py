import denorm
from django.contrib.contenttypes.models import ContentType
from django.contrib.postgres.fields.array import ArrayField
from django.contrib.postgres.search import SearchVectorField as VectorField
from django.db import connections, models, router
from django.db.models.deletion import DO_NOTHING
from django.db.models.expressions import RawSQL
from django.urls import reverse
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _
from taggit.managers import TaggableManager, _TaggableManager

from bpp.models.abstract import (
    ModelPunktowanyBaza,
    ModelRecenzowany,
    ModelTypowany,
    ModelZCharakterem,
    ModelZDOI,
    ModelZeSlowamiKluczowymi,
    ModelZeStatusem,
    ModelZeSzczegolami,
    ModelZeZnakamiWydawniczymi,
    ModelZISBN,
    ModelZKonferencja,
    ModelZKwartylami,
    ModelZOpenAccess,
    ModelZPBN_UID,
    ModelZRokiem,
    ModelZWWW,
)
from bpp.models.abstract.aliasy_mnisw import (
    AliasyMNiSWQuerySetMixin,
    SkrotyDSLZAliasami,
)
from bpp.models.fields import TupleField
from bpp.models.util import ModelZOpisemBibliograficznym
from bpp.util import FulltextSearchMixin

from .punktacja import Cache_Punktacja_Autora, Cache_Punktacja_Dyscypliny
from .views import SlowaKluczoweView

#: Nazwy typów rekordu (polskie msgid = ``verbose_name`` modeli), FD 669.
NAZWY_TYPOW_REKORDU = {
    "wydawnictwo_ciagle": _("wydawnictwo ciągłe"),
    "wydawnictwo_zwarte": _("wydawnictwo zwarte"),
    "patent": _("patent"),
    "praca_doktorska": _("praca doktorska"),
    "praca_habilitacyjna": _("praca habilitacyjna"),
}


class RekordQuerySet(AliasyMNiSWQuerySetMixin, models.QuerySet):
    """QuerySet rekordów: sortowanie także po aliasach ``punkty_mnisw`` /
    ``typ_mnisw`` (FD#527) — patrz ``AliasyMNiSWQuerySetMixin``."""


class RekordManager(FulltextSearchMixin, models.Manager):
    fts_field = "search_index"

    def get_queryset(self):
        return RekordQuerySet(self.model, using=self._db)

    def get_for_model(self, model):
        pk = (ContentType.objects.get_for_model(model).pk, model.pk)
        return self.get(pk=pk)

    def prace_autora(self, autor):
        """Prace autora, każda raz.

        Podzapytanie ``pk IN (SELECT rekord_id FROM bpp_autorzy_mat …)``
        zamiast JOIN-a z ``DISTINCT``: przy JOIN-ie baza deduplikowała
        szerokie wiersze ``bpp_rekord_mat`` (wszystkie kolumny), co na
        stronie autora z 1447 pracami (baza UML) kosztowało 24–96 ms na
        każdą z pięciu list. Zbiór wyników jest ten sam, a queryset nie
        ma ``DISTINCT``, więc ``order_by`` po dowolnym polu działa bez
        dokładania go do listy kolumn.

        Kto dokleja filtr po ``autorzy__…``, dokłada JOIN i sam musi
        zadbać o ``.distinct()`` (jak niżej ``prace_autor_i_typ``).
        """
        from bpp.models.cache.autorzy import Autorzy

        return self.filter(
            pk__in=Autorzy.objects.filter(autor=autor).values("rekord_id")
        )

    def prace_autora_z_afiliowanych_jednostek(self, autor):
        """
        Funkcja zwraca prace danego autora, należące tylko i wyłącznie
        do jednostek skupiających pracowników, gdzie autor jest zaznaczony jako
        afiliowany.
        """
        return (
            self.prace_autora(autor)
            .filter(
                autorzy__autor=autor,
                autorzy__jednostka__skupia_pracownikow=True,
                autorzy__afiliuje=True,
            )
            .distinct()
        )

    def prace_autor_i_typ(self, autor, skrot):
        from bpp.models import Typ_Odpowiedzialnosci

        return (
            self.prace_autora(autor)
            .filter(
                autorzy__typ_odpowiedzialnosci_id=Typ_Odpowiedzialnosci.objects.get(
                    skrot=skrot
                ).pk
            )
            .distinct()
        )

    def prace_jednostki(self, jednostka, afiliowane=None):
        if afiliowane is None:
            return self.filter(
                autorzy__jednostka__pk__in=list(
                    jednostka.get_descendants(include_self=True).values_list(
                        "pk", flat=True
                    )
                )
            ).distinct()

        return self.filter(
            autorzy__jednostka__pk__in=list(
                jednostka.get_descendants(include_self=True).values_list(
                    "pk", flat=True
                )
            ),
            autorzy__afiliuje=afiliowane,
        ).distinct()

    def prace_wydzialu(self, wydzial, afiliowane=None):
        # Faza B (#438): ``wydzial`` to teraz jednostka-KORZEŃ (self-FK). Prace
        # poddrzewa łapie ``autorzy__jednostka__wydzial=korzeń``; prace samego
        # korzenia — ``autorzy__jednostka=korzeń`` (korzeń ma ``wydzial=NULL``).
        w_poddrzewie = models.Q(autorzy__jednostka__wydzial=wydzial) | models.Q(
            autorzy__jednostka=wydzial
        )
        if afiliowane is None:
            return self.filter(w_poddrzewie).distinct()

        return self.filter(w_poddrzewie, autorzy__afiliuje=afiliowane).distinct()

    def redaktorzy_z_jednostki(self, jednostka):
        from bpp.models import Typ_Odpowiedzialnosci

        return self.filter(
            autorzy__jednostka=jednostka,
            autorzy__typ_odpowiedzialnosci_id=Typ_Odpowiedzialnosci.objects.get(
                skrot="red."
            ).pk,
        ).distinct()

    def get_original(self, model):
        return self.get(pk=[ContentType.objects.get_for_model(model).pk, model.pk])

    def full_refresh(self):
        """Procedura odswieza opisy bibliograficzne dla wszystkich rekordów."""
        denorm.rebuildall("bpp.Wydawnictwo_Zwarte")
        denorm.rebuildall("bpp.Wydawnictwo_Ciagle")
        denorm.rebuildall("bpp.Patent")
        denorm.rebuildall("bpp.Praca_Doktorska")
        denorm.rebuildall("bpp.Praca_Habilitacyjna")


class _MyTaggableManager(_TaggableManager):
    def __init__(self, through, model, instance, prefetch_cache_name, ordering=None):
        # django-taggit 5.0+ defaults self.ordering to
        # [f"{Tag reverse related_query_name}__pk"], which breaks here because
        # tags_for() below returns a SlowaKluczoweView queryset directly (not a
        # Tag queryset). Order by the through table's own pk instead.
        if ordering is None and instance is not None:
            ordering = ["pk"]
        super().__init__(through, model, instance, prefetch_cache_name, ordering)

    def _build_prefetch_queryset(self, instances):
        instance = instances[0]
        db = self._db or router.db_for_read(type(instance), instance=instance)

        fieldname = "rekord_id"
        fk = self.through._meta.get_field(fieldname)
        query = {
            f"{self.through.tag_relname()}__{fk.name}__in": {
                obj._get_pk_val() for obj in instances
            }
        }
        join_table = self.through._meta.db_table
        source_col = fk.column
        connection = connections[db]
        qn = connection.ops.quote_name
        qs = (
            self.get_queryset(query)
            .using(db)
            .annotate(
                _prefetch_related_val=RawSQL(f"{qn(join_table)}.{qn(source_col)}", [])
            )
        )

        def get_prefetch_val(obj):
            """Convert list to tuple for hashability (PostgreSQL returns arrays as lists)."""
            val = obj._prefetch_related_val
            return tuple(val) if isinstance(val, list) else val

        return (
            qs,
            get_prefetch_val,
            lambda obj: obj._get_pk_val(),
            False,
            self.prefetch_cache_name,
            False,
        )

    def get_prefetch_queryset(self, instances, queryset=None):
        if queryset is not None:
            raise ValueError("Custom queryset can't be used for this lookup.")
        return self._build_prefetch_queryset(instances)

    def get_prefetch_querysets(self, instances, querysets=None):
        # Django 5.0+ prefetch machinery calls this new method directly,
        # bypassing get_prefetch_queryset (singular). Without this override,
        # taggit 6.x's default implementation would try to look up a
        # "content_object" field on SlowaKluczoweView, which does not exist.
        if querysets is not None:
            raise ValueError("Custom querysets can't be used for this lookup.")
        return self._build_prefetch_queryset(instances)


class _SlowaKluczoweRekordu(TaggableManager):
    """``TaggableManager`` łączony przez widok ``SlowaKluczoweView``.

    Taggit dla własnej tabeli łączącej szuka w niej klucza obcego
    ``content_object``; widok nazywa go ``rekord``. Bez tego nadpisania każde
    złączenie po słowach kluczowych (``filter(slowa_kluczowe__name=…)``,
    DjangoQL ``slowa_kluczowe.name ~ "…"``) kończyło się
    ``FieldDoesNotExist``.
    """

    def _get_mm_case_path_info(self, direct=False, filtered_relation=None):
        do_rekordu = self.through._meta.get_field("rekord")
        do_slowa = self.through._meta.get_field(self.m2m_reverse_field_name())
        if direct:
            skad, dokad = do_rekordu, do_slowa
        else:
            skad, dokad = do_slowa, do_rekordu
        return [
            *skad.get_reverse_path_info(filtered_relation=filtered_relation),
            *dokad.get_path_info(filtered_relation=filtered_relation),
        ]

    def m2m_column_name(self):
        return self.through._meta.get_field("rekord").column


class RekordBase(
    ModelPunktowanyBaza,
    ModelZOpisemBibliograficznym,
    ModelZRokiem,
    ModelZWWW,
    ModelZDOI,
    ModelZPBN_UID,
    ModelZeSzczegolami,
    ModelZeSlowamiKluczowymi,
    ModelRecenzowany,
    ModelZeZnakamiWydawniczymi,
    ModelZOpenAccess,
    ModelTypowany,
    ModelZCharakterem,
    ModelZKonferencja,
    ModelZISBN,
    ModelZeStatusem,
    ModelZKwartylami,
    models.Model,
):
    id = TupleField(models.IntegerField(), size=2, primary_key=True)

    tekst_przed_pierwszym_autorem = None
    tekst_po_ostatnim_autorze = None

    tytul_oryginalny = models.TextField()
    tytul = models.TextField()
    search_index = VectorField()

    zrodlo = models.ForeignKey("bpp.Zrodlo", null=True, on_delete=DO_NOTHING)
    wydawnictwo_nadrzedne = models.ForeignKey(
        "bpp.Wydawnictwo_Zwarte", null=True, on_delete=DO_NOTHING
    )
    slowa_kluczowe = _SlowaKluczoweRekordu(
        "Słowa kluczowe",
        through=SlowaKluczoweView,
        blank=True,
        manager=_MyTaggableManager,
    )

    wydawnictwo = models.TextField()

    adnotacje = models.TextField()
    ostatnio_zmieniony = models.DateTimeField()

    tytul_oryginalny_sort = models.TextField()

    # UWAGA eventual consistency: trigger bpp_refresh_cache() odświeża
    # liczba_autorow tylko przy zdarzeniach na wierszu PUBLIKACJI. Edycja
    # tabeli *_autor sama w sobie nie przelicza tej kolumny — aktualizacja
    # przychodzi dopiero, gdy flush denorm (opis_bibliograficzny_cache
    # zależy od *_autor) dotknie wiersza publikacji. Przy opóźnionej
    # kolejce denorm wartość bywa chwilowo nieaktualna.
    liczba_autorow = models.SmallIntegerField()

    liczba_cytowan = models.SmallIntegerField()

    opis_bibliograficzny_cache = models.TextField()
    opis_bibliograficzny_autorzy_cache = ArrayField(models.TextField())
    opis_bibliograficzny_zapisani_autorzy_cache = models.TextField()
    slug = models.TextField()

    wydawca = models.ForeignKey(
        "bpp.Wydawca", on_delete=DO_NOTHING, null=True, blank=True
    )

    strony = None
    nr_zeszytu = None
    tom = None

    jezyk_alt = None
    jezyk_orig = None

    objects = RekordManager()

    # Skróty dla django-dsl

    django_dsl_shortcuts = SkrotyDSLZAliasami(
        {
            "charakter": "charakter_formalny__skrot",
            "typ_kbn": "typ_kbn__skrot",
            # FD#527: nowe nazwy obok dawnych (kolumny w bazie bez zmian).
            "typ_mnisw": "typ_kbn__skrot",
            "punkty_mnisw": "punkty_kbn",
            "typ_odpowiedzialnosci": "autorzy__typ_odpowiedzialnosci__skrot",
            "autor": "autorzy__autor_id",
            "jednostka": "autorzy__jednostka__pk",
            "wydzial": "autorzy__jednostka__wydzial__pk",
        }
    )

    class Meta:
        abstract = True

    def __str__(self):
        return self.tytul_oryginalny

    def get_absolute_url(self):
        return reverse("bpp:browse_rekord", args=(self.pk[0], self.pk[1]))

    @cached_property
    def content_type(self):
        # get_for_id korzysta z procesowego cache ContentTypeManager;
        # gole .get(pk=...) wykonywaloby zapytanie per instancja.
        return ContentType.objects.get_for_id(self.id[0])

    @cached_property
    def describe_content_type(self):
        # FD 669: nazwa typu w języku strony (``verbose_name`` modeli jest
        # po polsku na stałe); nieznany typ → ``verbose_name``.
        model = self.content_type.model_class()
        return NAZWY_TYPOW_REKORDU.get(model._meta.model_name, model._meta.verbose_name)

    @cached_property
    def object_id(self):
        return self.id[1]

    @cached_property
    def original(self):
        return self.content_type.get_object_for_this_type(pk=self.object_id)

    @cached_property
    def js_safe_pk(self):
        return f"{self.pk[0]:d}_{self.pk[1]:d}"

    @cached_property
    def form_post_pk(self):
        return "{" + f"{self.pk[0]:d},{self.pk[1]:d}" + "}"

    def _uczelnia_punktacji(self):
        """Uczelnia oglądającego ustawiona przez widok rekordu (multi-hosted).

        Tabela punktacji na publicznej stronie rekordu ma pokazywać sloty/
        punkty tylko uczelni z requestu. Widok (``PracaViewMixin``) ustawia
        ``rekord._uczelnia_ogladajacego``; gdy atrybutu brak (admin, inne
        konteksty) albo single-install — zwracamy ``None`` (brak zawężenia).
        """
        from bpp.util.uczelnia_scope import tylko_jedna_uczelnia

        uczelnia = getattr(self, "_uczelnia_ogladajacego", None)
        if uczelnia is None:
            return None
        # Strona rekordu pyta o to dwa razy (punktacja autorów i dyscyplin).
        jedna = self.__dict__.get("_tylko_jedna_uczelnia")
        if jedna is None:
            jedna = self.__dict__["_tylko_jedna_uczelnia"] = tylko_jedna_uczelnia()
        if jedna:
            return None
        return uczelnia

    @cached_property
    def ma_punktacje_sloty(self):
        # Jedno zapytanie (UNION ALL + LIMIT 1) zamiast dwóch osobnych EXISTS
        # (optymalizacja z dev). Reużywamy uczelnia-scoped querysetów
        # punktacja_autora/punktacja_dyscypliny, żeby zachować multi-hosted
        # zawężenie do uczelni oglądającego (single-install => brak filtra).
        return (
            self.punktacja_autora.values_list("pk")
            .union(
                self.punktacja_dyscypliny.values_list("pk"),
                all=True,
            )
            .exists()
        )

    @cached_property
    def ma_odpiete_dyscypliny(self):
        from bpp.models.abstract.authors import autorzy_z_prefetchu

        # Strona rekordu ma już wszystkich autorów w pamięci — bez EXISTS.
        wpisy = autorzy_z_prefetchu(self.original)
        if wpisy is not None:
            return any(
                wpis.dyscyplina_naukowa_id is not None and wpis.przypieta is not True
                for wpis in wpisy
            )
        return (
            self.original.autorzy_set.exclude(dyscyplina_naukowa=None)
            .exclude(przypieta=True)
            .exists()
        )

    @cached_property
    def punktacja_dyscypliny(self):
        qs = Cache_Punktacja_Dyscypliny.objects.filter(
            rekord_id=[self.id[0], self.id[1]]
        )
        uczelnia = self._uczelnia_punktacji()
        if uczelnia is not None:
            qs = qs.filter(uczelnia=uczelnia)
        return qs

    @cached_property
    def punktacja_autora(self):
        qs = Cache_Punktacja_Autora.objects.filter(rekord_id=[self.id[0], self.id[1]])
        uczelnia = self._uczelnia_punktacji()
        if uczelnia is not None:
            qs = qs.filter(jednostka__uczelnia=uczelnia)
        return qs

    # Tabele punktów i slotów na stronie rekordu. Szablon sięgał po
    # ``punktacja_autora.select_related`` dwa razy (licznik i pętla), a
    # ``select_related()`` bez argumentów dołącza WSZYSTKIE niepuste FK —
    # także jednostkę z uczelnią (ok. 130 kolumn) — co wydłużało planowanie
    # zapytania. Tu: jedno zapytanie na tabelę, tylko z tym, co wyświetlamy.

    @cached_property
    def punktacja_autora_na_stronie(self):
        return list(self.punktacja_autora.select_related("autor__tytul", "dyscyplina"))

    @cached_property
    def punktacja_dyscypliny_na_stronie(self):
        return list(self.punktacja_dyscypliny.select_related("dyscyplina"))

    @cached_property
    def pierwszy_autor_afiliowany(self):
        """Zwraca pierwszego autora, afiliującego na jednostkę uczelni z tej pracy"""
        return self.autorzy.filter(afiliuje=True).order_by("kolejnosc").first()

    @cached_property
    def pierwsza_jednostka_afiliowana(self):
        """Zwraca pierwszego autora, afiliującego na jednostkę uczelni z tej pracy"""
        res = self.pierwszy_autor_afiliowany()
        if res is not None:
            return self.pierwszy_autor_afiliowany().jednostka


class Rekord(RekordBase):
    class Meta:
        managed = False
        ordering = ["tytul_oryginalny_sort"]
        db_table = "bpp_rekord_mat"

    @cached_property
    def autorzy_set(self):
        return self.autorzy


class RekordView(RekordBase):
    class Meta:
        managed = False
        db_table = "bpp_rekord"
