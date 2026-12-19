"""Publication-related autocomplete views."""

from braces.views import GroupRequiredMixin
from dal import autocomplete

from bpp.const import CHARAKTER_OGOLNY_KSIAZKA, GR_WPROWADZANIE_DANYCH
from bpp.models.wydawnictwo_ciagle import Wydawnictwo_Ciagle
from bpp.models.wydawnictwo_zwarte import Wydawnictwo_Zwarte
from bpp.util.isbn import filtruj_tytul_lub_isbn
from bpp.util.ukryte_statusy import wyklucz_ukryte_statusy

from .mixins import SanitizedAutocompleteMixin


class Wydawnictwo_NadrzedneAutocomplete(
    SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView
):
    """Autocomplete for parent publications (books only).

    Rozumie zarówno tytuł, jak i ISBN — ten drugi niezależnie od tego, czy
    użytkownik wpisał go z myślnikami i czy z myślnikami zapisano go w bazie.
    """

    def get_queryset(self):
        qs = Wydawnictwo_Zwarte.objects.filter(
            charakter_formalny__charakter_ogolny=CHARAKTER_OGOLNY_KSIAZKA
        ).order_by("tytul_oryginalny", "pk")
        qs = wyklucz_ukryte_statusy(qs, getattr(self, "request", None))

        if self.q:
            qs = filtruj_tytul_lub_isbn(
                qs, self.q, "tytul_oryginalny", "isbn", "e_isbn"
            )
        return qs


class Wydawnictwo_CiagleAdminAutocomplete(
    GroupRequiredMixin, SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView
):
    """Admin autocomplete for continuous publications.

    Podpowiedzi „adminowe” — tylko dla grupy „wprowadzanie danych”
    (i superużytkownika); rekordy o ukrytych statusach odfiltrowane tak,
    jak na stronie rekordu.
    """

    group_required = GR_WPROWADZANIE_DANYCH

    def get_queryset(self):
        qs = Wydawnictwo_Ciagle.objects.all().order_by("tytul_oryginalny", "pk")
        qs = wyklucz_ukryte_statusy(qs, getattr(self, "request", None))
        if self.q:
            qs = qs.filter(tytul_oryginalny__icontains=self.q)
        return qs


class Wydawnictwo_ZwarteAdminAutocomplete(
    GroupRequiredMixin, SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView
):
    """Admin autocomplete for monographic publications.

    Podpowiedzi „adminowe” — tylko dla grupy „wprowadzanie danych”
    (i superużytkownika); rekordy o ukrytych statusach odfiltrowane tak,
    jak na stronie rekordu.
    """

    group_required = GR_WPROWADZANIE_DANYCH

    def get_queryset(self):
        qs = Wydawnictwo_Zwarte.objects.all().order_by("tytul_oryginalny", "pk")
        qs = wyklucz_ukryte_statusy(qs, getattr(self, "request", None))
        if self.q:
            qs = qs.filter(tytul_oryginalny__icontains=self.q)
        return qs


class PublicWydawnictwo_NadrzedneAutocomplete(Wydawnictwo_NadrzedneAutocomplete):
    """Public autocomplete for parent publications.

    Only returns publications that are already parent publications for some records.
    """

    create_field = None

    def get_queryset(self):
        """
        :test: :py:class:`bpp.tests.test_autocomplete`
        """

        # Publiczna wyszukiwarka dla wydawnictw nadrzędnych powinna wyszukiwać wyłącznie rekordy,
        # które są już wydawnictwami nadrzędnymi dla jakichś rekordów:

        request = getattr(self, "request", None)
        # Liczą się tylko rozdziały widoczne dla oglądającego — inaczej
        # podpowiedź zdradzałaby, że książka ma rozdział o ukrytym statusie.
        rozdzialy = wyklucz_ukryte_statusy(
            Wydawnictwo_Zwarte.objects.exclude(wydawnictwo_nadrzedne_id=None), request
        )
        qs = Wydawnictwo_Zwarte.objects.filter(
            pk__in=rozdzialy.values_list("wydawnictwo_nadrzedne_id").distinct()
        ).order_by("tytul_oryginalny", "pk")
        qs = wyklucz_ukryte_statusy(qs, request)

        if self.q:
            qs = filtruj_tytul_lub_isbn(
                qs, self.q, "tytul_oryginalny", "isbn", "e_isbn"
            )
        return qs
