from dal import autocomplete
from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from reversion_compare.admin import CompareVersionAdmin

from bpp.admin.core import DynamicAdminFilterMixin
from bpp.admin.filters import PBN_UID_IDObecnyFilter
from bpp.admin.helpers.djangoql import BppDjangoQLSearchMixin
from bpp.admin.helpers.mixins import BppSoftDeleteAdminMixin
from bpp.const import PBN_UID_LEN
from bpp.kopiowanie_poziomow_wydawcow import zaplanuj_kopiowanie, zastosuj_kopiowanie
from bpp.models import Wydawca
from bpp.models.wydawca import Poziom_Wydawcy
from bpp.permissions import moze_wprowadzac_dane
from pbn_api.models import Publisher

from .helpers.wersje import HistoriaWersjiMixin


class Poziom_WydawcyInlineForm(forms.ModelForm):
    class Meta:
        model = Poziom_Wydawcy
        fields = ["rok", "wydawca", "poziom"]

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        if kw.get("instance"):
            self.fields["rok"].disabled = True

    def clean(self):
        if (
            "wydawca" in self.cleaned_data
            and self.cleaned_data["wydawca"].alias_dla_id is not None
        ):
            raise ValidationError("Nie można przypisywac poziomu wydawcy dla aliasów")
        return self.cleaned_data


class Poziom_WydawcyInline(admin.TabularInline):
    model = Poziom_Wydawcy
    form = Poziom_WydawcyInlineForm
    extra = 1


class MaAliasListFilter(admin.SimpleListFilter):
    title = "ma alias"
    parameter_name = "ma_alias"

    def lookups(self, request, model_admin):
        return [
            ("0", "nie"),
            ("1", "tak"),
        ]

    def queryset(self, request, queryset):
        if self.value() == "0":
            return queryset.filter(alias_dla=None)
        elif self.value() == "1":
            return queryset.exclude(alias_dla=None)


class MaPoziomyWydawcyFilter(admin.SimpleListFilter):
    title = "ma poziomy wydawcy"
    parameter_name = "ma_poziomy"

    def lookups(self, request, model_admin):
        return [
            ("0", "nie ma"),
            ("1", "ma poziomy"),
        ]

    def queryset(self, request, queryset):
        if self.value() == "0":
            return queryset.filter(lista_poziomow__isnull=True)
        elif self.value() == "1":
            return queryset.exclude(lista_poziomow__isnull=True)


class WydawcaForm(forms.ModelForm):
    pbn_uid = forms.ModelChoiceField(
        required=False,
        queryset=Publisher.objects.all(),
        widget=autocomplete.ModelSelect2(
            url="bpp:publisher-pbn-autocomplete",
            attrs={"class": "bpp-autocomplete-wide"},
        ),
    )

    alias_dla = forms.ModelChoiceField(
        required=False,
        queryset=Wydawca.objects.all(),
        widget=autocomplete.ModelSelect2(
            url="bpp:wydawca-autocomplete",
            attrs={"class": "bpp-autocomplete-wide"},
        ),
    )


class KopiujPoziomyForm(forms.Form):
    """Formularz „📋 Kopiuj na kolejny rok” (FD#718)."""

    rok_zrodlowy = forms.IntegerField(
        label="Rok źródłowy", min_value=1900, max_value=2200
    )
    rok_docelowy = forms.IntegerField(
        label="Rok docelowy", min_value=1900, max_value=2200
    )

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        biezacy = timezone.localdate().year
        self.fields["rok_zrodlowy"].initial = biezacy
        self.fields["rok_docelowy"].initial = biezacy + 1

    def clean(self):
        cd = super().clean()
        if cd.get("rok_zrodlowy") is not None and cd.get("rok_zrodlowy") == cd.get(
            "rok_docelowy"
        ):
            raise ValidationError("Rok docelowy musi być inny niż rok źródłowy.")
        return cd


@admin.register(Wydawca)
class WydawcaAdmin(
    DynamicAdminFilterMixin,
    BppDjangoQLSearchMixin,
    BppSoftDeleteAdminMixin,
    # Historia zmian (FD#587): tuż przed terminalną klasą admina.
    HistoriaWersjiMixin,
    CompareVersionAdmin,
):
    djangoql_completion_enabled_by_default = False
    djangoql_completion = True

    form = WydawcaForm

    search_fields = [
        "nazwa",
        "alias_dla__nazwa",
        "pbn_uid__mongoId",
        "alias_dla__pbn_uid__mongoId",
    ]
    autocomplete_fields = [
        "alias_dla",
    ]

    list_display = [
        "nazwa",
        "alias_dla",
        "ile_aliasow",
        "poziomy_wydawcy",
        "pbn_uid_id",
    ]
    list_filter = [MaAliasListFilter, MaPoziomyWydawcyFilter, PBN_UID_IDObecnyFilter]
    inlines = [
        Poziom_WydawcyInline,
    ]

    MIN_TRIGRAM_MATCH = 0.1

    def get_urls(self):
        return [
            path(
                "kopiuj-poziomy/",
                self.admin_site.admin_view(self.kopiuj_poziomy_view),
                name="bpp_wydawca_kopiuj_poziomy",
            ),
            *super().get_urls(),
        ]

    def changelist_view(self, request, extra_context=None):
        extra_context = {
            **(extra_context or {}),
            "moze_kopiowac_poziomy": moze_wprowadzac_dane(request.user),
        }
        return super().changelist_view(request, extra_context=extra_context)

    def kopiuj_poziomy_view(self, request):
        """Formularz → podgląd → „Zastosuj”: kopiowanie poziomów wydawców
        z roku na rok (FD#718). Istniejących wpisów nie nadpisuje."""
        if not moze_wprowadzac_dane(request.user):
            raise PermissionDenied

        plan = None
        if request.method == "POST":
            form = KopiujPoziomyForm(request.POST)
            if form.is_valid():
                plan = zaplanuj_kopiowanie(
                    form.cleaned_data["rok_zrodlowy"],
                    form.cleaned_data["rok_docelowy"],
                )
                # Zapis tylko dla lat, dla których pokazano podgląd — gdy
                # ktoś zmienił rok po podglądzie, najpierw nowy podgląd.
                podglad_dla = f"{plan.rok_zrodlowy}-{plan.rok_docelowy}"
                if (
                    "zastosuj" in request.POST
                    and request.POST.get("podglad_dla") == podglad_dla
                ):
                    return self._zastosuj_kopiowanie_poziomow(request, plan)
        else:
            form = KopiujPoziomyForm()

        context = {
            **self.admin_site.each_context(request),
            "title": "Kopiuj poziomy wydawców na kolejny rok",
            "opts": self.model._meta,
            "form": form,
            "plan": plan,
        }
        return TemplateResponse(
            request, "admin/bpp/wydawca/kopiuj_poziomy.html", context
        )

    def _zastosuj_kopiowanie_poziomow(self, request, plan):
        # Plan liczymy ponownie przy zapisie (nie ufamy podglądowi sprzed
        # chwili), więc komunikat podaje to, co faktycznie zapisano.
        try:
            utworzone = zastosuj_kopiowanie(plan)
        except IntegrityError:
            # Ktoś w tej samej chwili skopiował te same lata (drugi redaktor,
            # podwójne kliknięcie) — transakcja wycofana, nic nie zapisano.
            self.message_user(
                request,
                "Nie zapisano zmian: w międzyczasie ktoś dodał poziomy na rok "
                f"{plan.rok_docelowy}. Otwórz kopiowanie ponownie i sprawdź "
                "podgląd.",
                messages.ERROR,
            )
            return redirect(reverse("admin:bpp_wydawca_kopiuj_poziomy"))
        komunikat = (
            f"Skopiowano poziomy wydawców z roku {plan.rok_zrodlowy} "
            f"na rok {plan.rok_docelowy}: utworzono {utworzone}, "
            f"pominięto {plan.identyczne} (taki sam poziom już był)"
        )
        if plan.rozbieznosci:
            komunikat += (
                f", pominięto {len(plan.rozbieznosci)} rozbieżnych "
                f"(w roku {plan.rok_docelowy} wpisany jest inny poziom — "
                f"nie został zmieniony)"
            )
        komunikat += "."
        self.message_user(request, komunikat, messages.SUCCESS)
        return redirect(reverse("admin:bpp_wydawca_changelist"))

    def ile_aliasow(self, obj):
        if obj.ile_aliasow:
            return obj.ile_aliasow
        return

    def poziomy_wydawcy(self, obj):
        if obj.lista_poziomow:
            return "określone"

    def get_search_results(self, request, queryset, search_term):
        if self.search_mode_toggle_enabled() and self.djangoql_search_enabled(request):
            return BppDjangoQLSearchMixin.get_search_results(
                self, request, queryset, search_term
            )

        if not search_term or (
            len(search_term) == PBN_UID_LEN and search_term.find(" ") == -1
        ):
            return super().get_search_results(request, queryset, search_term)

        return super().get_search_results(request, queryset, search_term)
        # queryset = (
        #     queryset.annotate(similarity=TrigramSimilarity("nazwa", search_term))
        #     .filter(similarity__gte=self.MIN_TRIGRAM_MATCH)
        #     .order_by("-similarity")
        # )
        # return queryset, False
