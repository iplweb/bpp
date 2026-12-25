"""Simple autocomplete views for various models."""

from braces.views import GroupRequiredMixin, LoginRequiredMixin
from dal import autocomplete
from django import http
from django.contrib.auth.mixins import UserPassesTestMixin
from django.contrib.postgres.search import TrigramSimilarity
from django.db.models.query_utils import Q
from queryset_sequence import QuerySetSequence
from taggit.models import Tag

from bpp.const import GR_WPROWADZANIE_DANYCH, PBN_UID_LEN
from bpp.kto_zmienil import redaktorzy
from bpp.models import (
    Dyscyplina_Naukowa,
    Kierunek_Studiow,
    Status_Korekty,
    Wydawca,
    Zewnetrzna_Baza_Danych,
)
from bpp.models.cache import Rekord
from bpp.models.konferencja import Konferencja
from bpp.models.nagroda import OrganPrzyznajacyNagrody
from bpp.models.seria_wydawnicza import Seria_Wydawnicza
from bpp.models.zrodlo import Rodzaj_Zrodla, Zrodlo
from bpp.permissions import moze_wprowadzac_dane
from pbn_api.models import Publisher

from .base import (
    NazwaMixin,
    NazwaTrigramMixin,
    utworz_lub_istniejacy,
)
from .mixins import SanitizedAutocompleteMixin


class _OrderedSlicedQuerySetSequence(QuerySetSequence):
    """QuerySetSequence wykrywający uporządkowanie przez sub-querysety.

    Oryginalna klasa raportuje `ordered=True` tylko gdy na samej
    sekwencji zawołano `.order_by()`. To nie obejmuje przypadku,
    w którym każdy sub-queryset jest już posortowany (a między nimi
    obowiązuje deterministyczna kolejność priorytetowa) — a takiego
    układu nie można wyrazić przez `.order_by()` na sekwencji, gdy
    sub-querysety są sliced (Django 4+: „Cannot reorder a query
    once a slice has been taken").

    Raportujemy ordered=True wtedy i tylko wtedy, gdy każdy
    sub-queryset jest rzeczywiście uporządkowany (albo gdy
    .order_by() zostało wywołane na sekwencji) — żaden fake.
    Dzięki temu paginator (django-autocomplete-light) nie emituje
    UnorderedObjectListWarning dla uzasadnionych przypadków.
    """

    @property
    def ordered(self):
        if bool(self._order_by):
            return True
        return all(qs.ordered for qs in self._querysets)


class PublicTaggitTagAutocomplete(
    SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView
):
    """Public autocomplete for taggit Tags."""

    create_field = None

    def get_queryset(self):
        qs = Tag.objects.all()
        if self.q:
            qs = qs.filter(name__icontains=self.q)
        return qs


class LataAutocomplete(SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView):
    """Autocomplete for years (lata) from Rekord cache.

    Zawężony do uczelni oglądającego (jak ``LataView`` w R3a) — picker lat na
    domenie jednej uczelni nie podpowiada lat z rekordów innych uczelni.
    """

    def get_queryset(self):
        from bpp.util.uczelnia_scope import scope_rekord_do_uczelni
        from raport_slotow.uczelnia_helper import uczelnia_dla_odczytu

        qs = (
            scope_rekord_do_uczelni(
                Rekord.objects.all(), uczelnia_dla_odczytu(self.request)
            )
            .values_list("rok", flat=True)
            .distinct()
            .order_by("-rok")
        )
        if self.q:
            qs = qs.filter(rok=self.q)
        return qs

    def get_result_value(self, result):
        return result

    def get_result_label(self, result):
        return str(result)


class KierunekStudiowAutocomplete(
    SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView
):
    """Autocomplete for study directions."""

    qset = Kierunek_Studiow.objects.all().select_related("wydzial")

    def get_queryset(self):
        qs = self.qset
        if self.q:
            qs = qs.filter(Q(nazwa__icontains=self.q) | Q(skrot__icontains=self.q))
        return qs.order_by("nazwa")


class KonferencjaAutocomplete(
    SanitizedAutocompleteMixin,
    NazwaMixin,
    LoginRequiredMixin,
    autocomplete.Select2QuerySetView,
):
    """Autocomplete for conferences with create capability."""

    create_field = "nazwa"
    qset = Konferencja.objects.all()

    def get_result_label(self, result):
        return f"{Konferencja.TK_SYMBOLE[result.typ_konferencji]} {str(result)}"

    def create_object(self, text):
        return self.get_queryset().create(nazwa=text.strip())


class PublicKonferencjaAutocomplete(
    SanitizedAutocompleteMixin, NazwaMixin, autocomplete.Select2QuerySetView
):
    """Public autocomplete for conferences (no create)."""

    qset = Konferencja.objects.all()


class WydawcaAutocomplete(
    SanitizedAutocompleteMixin,
    NazwaTrigramMixin,
    LoginRequiredMixin,
    autocomplete.Select2QuerySetView,
):
    """Autocomplete for publishers with trigram matching."""

    create_field = "nazwa"
    qset = Wydawca.objects.all()

    def create_object(self, text):
        return utworz_lub_istniejacy(
            Wydawca,
            text.strip(),
            # Unikaty „nazwa” i „slug” (slug liczony z nazwy) — baza zgłasza
            # ten, który sprawdzi pierwszy.
            ("bpp_wydawca_nazwa_key", "bpp_wydawca_slug_966f7806_uniq"),
        )


class PublicWydawcaAutocomplete(
    SanitizedAutocompleteMixin, NazwaTrigramMixin, autocomplete.Select2QuerySetView
):
    """Publiczny autocomplete wydawców (pole „Wydawca” w multiseeku).

    Bez logowania i bez tworzenia rekordów. Tylko wydawcy „główni” — alias
    i tak jest rozwijany przez ``WydawcaQueryObject`` do wydawcy z aliasami."""

    qset = Wydawca.objects.filter(alias_dla=None)


class RedaktorzyAutocomplete(
    SanitizedAutocompleteMixin,
    UserPassesTestMixin,
    autocomplete.Select2QuerySetView,
):
    """Osoby z historii zmian prac (pola „Utworzone przez” i „Ostatnio
    zmienione przez” w wyszukiwaniu precyzyjnym) — tylko dla redakcji."""

    raise_exception = True

    def test_func(self):
        return moze_wprowadzac_dane(self.request.user)

    def get_queryset(self):
        return redaktorzy(self.q or "")


class PublisherAutocomplete(
    SanitizedAutocompleteMixin,
    NazwaTrigramMixin,
    LoginRequiredMixin,
    autocomplete.Select2QuerySetView,
):
    """Autocomplete for PBN Publishers with trigram matching."""

    def get_queryset(self):
        qset = Publisher.objects.all()

        if not self.q or len(self.q) == PBN_UID_LEN:
            return qset.filter(mongoId=self.q)

        bazowe_zapytanie = (
            qset.annotate(similarity=TrigramSimilarity("publisherName", self.q))
            .filter(similarity__gte=self.MIN_TRIGRAM_MATCH)
            .order_by("-similarity")
        )

        z_identyfikatorami = bazowe_zapytanie.exclude(mniswId=None)[:10]
        bez_identyfikatorow = bazowe_zapytanie.filter(mniswId=None)[:10]

        return QuerySetSequence(z_identyfikatorami, bez_identyfikatorow)

    def get_result_label(self, result):
        return str(result)


class Seria_WydawniczaAutocomplete(
    SanitizedAutocompleteMixin,
    NazwaMixin,
    LoginRequiredMixin,
    autocomplete.Select2QuerySetView,
):
    """Autocomplete for publication series."""

    create_field = "nazwa"
    qset = Seria_Wydawnicza.objects.all()

    def create_object(self, text):
        return utworz_lub_istniejacy(
            Seria_Wydawnicza, text.strip(), ("bpp_seria_wydawnicza_nazwa_key",)
        )


class OrganPrzyznajacyNagrodyAutocomplete(
    SanitizedAutocompleteMixin, NazwaMixin, autocomplete.Select2QuerySetView
):
    """Autocomplete for award-granting organizations."""

    qset = OrganPrzyznajacyNagrody.objects.all()


class PublicStatusKorektyAutocomplete(
    SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView
):
    """Public autocomplete for correction status."""

    def get_queryset(self):
        if self.q:
            return Status_Korekty.objects.filter(nazwa__icontains=self.q)
        return Status_Korekty.objects.all()


class PublicZrodloAutocomplete(
    SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView
):
    """Public autocomplete for sources (zrodla)."""

    # Additional filter fields for subclasses to extend
    extra_filter_fields = ()

    def _get_base_queryset(self):
        """Return the base queryset. Override in subclasses for customization."""
        return Zrodlo.objects.all()

    def _build_token_filter(self, token):
        """Build Q filter for a single search token."""
        qobj = (
            Q(nazwa__icontains=token)
            | Q(poprzednia_nazwa__icontains=token)
            | Q(nazwa_alternatywna__icontains=token)
            | Q(skrot__istartswith=token)
            | Q(skrot_nazwy_alternatywnej__istartswith=token)
        )
        # Add extra filter fields from subclass
        for field in self.extra_filter_fields:
            qobj |= Q(**{f"{field}__icontains": token})
        return qobj

    def get_queryset(self):
        qs = self._get_base_queryset().order_by("nazwa", "pk")
        if self.q:
            for token in [x.strip() for x in self.q.split(" ") if x.strip()]:
                qs = qs.filter(self._build_token_filter(token))
        return qs


class ZrodloAutocomplete(GroupRequiredMixin, PublicZrodloAutocomplete):
    """Staff autocomplete for sources with create capability and PBN indicators."""

    create_field = "nazwa"
    group_required = GR_WPROWADZANIE_DANYCH
    extra_filter_fields = ("issn", "e_issn")

    def _get_base_queryset(self):
        return Zrodlo.objects.all().select_related("pbn_uid")

    def get_queryset(self):
        qs = self._get_base_queryset().order_by("nazwa", "pk")
        if self.q:
            for token in [x.strip() for x in self.q.split(" ") if x.strip()]:
                qs = qs.filter(self._build_token_filter(token))

            # Prioritize sources with PBN identifiers (both pbn_uid and mniswId)
            qs_with_full_pbn = qs.filter(
                pbn_uid__isnull=False, pbn_uid__mniswId__isnull=False
            )[:10]
            qs_with_pbn_no_mnisw = qs.filter(
                pbn_uid__isnull=False, pbn_uid__mniswId__isnull=True
            )[:10]
            qs_without_pbn = qs.filter(pbn_uid__isnull=True)[:10]

            # Use QuerySetSequence to chain querysets with priority.
            # Bazowy qs ma już .order_by("nazwa", "pk") z
            # _get_base_queryset, więc każde filtrowane `[:10]` zachowuje
            # porządek; kolejność między trzema gałęziami PBN jest
            # priorytetowa (celowo, nie alfabetyczna).
            # _OrderedSlicedQuerySetSequence — sygnalizuje paginatorowi
            # że sekwencja jest ordered (nie da się wołać .order_by()
            # na sliced sub-querysetach w Django 4+).
            res = _OrderedSlicedQuerySetSequence(
                qs_with_full_pbn, qs_with_pbn_no_mnisw, qs_without_pbn
            )
            res.model = Zrodlo  # django-autocomplete-light needs this
            return res

        return qs

    def get_result_label(self, result):
        parts = [str(result.nazwa)]

        # Add ISSN/E-ISSN if available
        issn_parts = []
        if result.issn:
            issn_parts.append(f"ISSN: {result.issn}")
        if result.e_issn:
            issn_parts.append(f"E-ISSN: {result.e_issn}")
        if issn_parts:
            parts.append(f"[{', '.join(issn_parts)}]")

        # Add indicator for sources with MNiSW identifier
        if result.pbn_uid_id:
            parts.append("📚 PBN")
            if hasattr(result, "pbn_uid") and result.pbn_uid:
                if result.pbn_uid.mniswId:
                    # Using Foundation Icon for ministry/government building
                    parts.append("🏛️ MNiSW")

        # Zwykły tekst: widżety tych podpowiedzi nie mają data-html, więc
        # select2 wstawia etykietę jako tekst (bez mark_safe).
        return " ".join(parts)

    def create_object(self, text):
        try:
            rz = Rodzaj_Zrodla.periodyk()
        except Rodzaj_Zrodla.DoesNotExist:
            return http.JsonResponse(
                {
                    "error": "Nie można utworzyć źródła: w słowniku „Rodzaje "
                    "źródeł” brakuje rodzaju „periodyk”."
                }
            )

        # Nazwa źródła nie jest unikalna; kolizja sluga znaczy, że równoległe
        # żądanie właśnie dodało źródło (AutoSlugField nie widział go przed COMMIT).
        return utworz_lub_istniejacy(
            Zrodlo, text.strip(), ("bpp_zrodlo_slug_key",), rodzaj=rz
        )


class ZrodloAutocompleteNoCreate(ZrodloAutocomplete):
    """Autocomplete for sources without create capability.

    Used in functions where we don't want users to accidentally create new sources.
    """

    create_field = None


class Dyscyplina_NaukowaAutocomplete(
    SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView
):
    """Autocomplete for scientific disciplines."""

    def get_queryset(self):
        qs = Dyscyplina_Naukowa.objects.filter(widoczna=True).order_by("kod", "nazwa")
        if self.q:
            qs = qs.filter(Q(nazwa__icontains=self.q) | Q(kod__icontains=self.q))
        return qs


class Zewnetrzna_Baza_DanychAutocomplete(
    SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView
):
    """Autocomplete for external databases."""

    def get_queryset(self):
        qs = Zewnetrzna_Baza_Danych.objects.all()
        if self.q:
            qs = qs.filter(Q(nazwa__icontains=self.q) | Q(skrot__icontains=self.q))
        return qs
