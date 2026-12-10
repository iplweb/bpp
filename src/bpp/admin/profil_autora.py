"""Tabela „Profile autorów” — edycja treści podstron autorów.

Osobna lista w module redagowania (model proxy ``ProfilAutora``): kto ma
zdjęcie i biogram, a kto nie, oraz krótki formularz z samą treścią podstrony.
Lista i formularz operują na obiektach ``Autor`` (nie proxy), dzięki czemu
sygnały, wersje reversion i wpisy ``LogEntry`` są te same co przy edycji
autora — historia jest jedna.
"""

import reversion
from django import forms
from django.contrib import admin
from django.contrib.admin.utils import unquote
from django.db.models import Count, Q
from django.http import HttpResponseRedirect
from django.template.defaultfilters import truncatechars
from django.urls import reverse
from django.utils.html import format_html, strip_tags

from bpp.models import Autor, ProfilAutora
from bpp.wersjonowanie import zapewnij_wersje_poczatkowa

from ..util.edytor_biogramu import (
    PODPOWIEDZ_EDYTORA_BIOGRAMU,
    BiogramAdminField,
    BiogramFormMixin,
    TytulBiogramuInput,
)
from ..util.identyfikatory import IdentyfikatoryProfiliFormMixin
from ..util.kadrowanie import ZdjecieAutoraField, ZdjecieAutoraFormMixin
from .autor import Identyfikator_AutoraInline, WybranaPublikacjaAutoraInline
from .core import BaseBppAdminMixin
from .filters import JednostkaFilter
from .helpers.site_filtered import SiteFilteredAdminMixin
from .helpers.zdjecie import ZdjecieAutoraAdminInput


class UzupelnioneFilter(admin.SimpleListFilter):
    """Pole tekstowe/plik: uzupełnione, gdy nie NULL i nie pusty napis."""

    def lookups(self, request, model_admin):
        return [("tak", "uzupełnione"), ("nie", "puste")]

    def queryset(self, request, queryset):
        puste = Q(**{self.parameter_name: ""}) | Q(
            **{f"{self.parameter_name}__isnull": True}
        )
        if self.value() == "tak":
            return queryset.exclude(puste)
        if self.value() == "nie":
            return queryset.filter(puste)
        return queryset


class BiogramFilter(UzupelnioneFilter):
    title = "Biogram"
    parameter_name = "biogram"


class ZdjecieFilter(UzupelnioneFilter):
    title = "Zdjęcie"
    parameter_name = "zdjecie"


class ProfilAutoraForm(
    ZdjecieAutoraFormMixin,
    BiogramFormMixin,
    IdentyfikatoryProfiliFormMixin,
    forms.ModelForm,
):
    biogram = BiogramAdminField(
        help_text="Notka biograficzna pokazywana na podstronie autora. "
        + PODPOWIEDZ_EDYTORA_BIOGRAMU,
    )

    class Meta:
        model = ProfilAutora
        fields = [
            "zdjecie",
            "biogram_tytul",
            "biogram",
            "telefon",
            "www",
            "wos_researcherid",
            "scopus_author_id",
            "google_scholar_id",
            "url_profilu_uczelni",
        ]
        field_classes = {"zdjecie": ZdjecieAutoraField}
        widgets = {
            "zdjecie": ZdjecieAutoraAdminInput,
            "biogram_tytul": TytulBiogramuInput(attrs={"class": "vTextField"}),
        }


@admin.register(ProfilAutora)
class ProfilAutoraAdmin(SiteFilteredAdminMixin, BaseBppAdminMixin, admin.ModelAdmin):
    form = ProfilAutoraForm
    inlines = [Identyfikator_AutoraInline, WybranaPublikacjaAutoraInline]
    ordering = ["sort"]
    list_display = [
        "miniatura",
        "autor",
        "aktualna_jednostka",
        "skrot_biogramu",
        "profile_zewnetrzne",
        "liczba_wyroznionych",
        "ostatnio_zmieniony",
        "strona",
    ]
    list_display_links = ["miniatura", "autor"]
    list_select_related = [
        "tytul",
        "aktualna_jednostka",
        "aktualna_jednostka__wydzial",
        "aktualna_jednostka__uczelnia",
    ]
    list_filter = [
        BiogramFilter,
        ZdjecieFilter,
        JednostkaFilter,
        "pokazuj_strone_autora",
    ]
    search_fields = ["nazwisko", "imiona", "poprzednie_nazwiska", "orcid", "biogram"]
    readonly_fields = ["autor", "aktualna_jednostka", "ostatnio_zmieniony"]
    fieldsets = (
        (None, {"fields": ("autor", "aktualna_jednostka", "ostatnio_zmieniony")}),
        ("Zdjęcie", {"fields": ("zdjecie",)}),
        ("Biogram", {"fields": ("biogram_tytul", "biogram")}),
        ("Kontakt", {"fields": ("telefon",)}),
        (
            "Profile w serwisach zewnętrznych",
            {
                "description": "Możesz wkleić cały adres profilu — identyfikator "
                "zostanie z niego wyciągnięty automatycznie.",
                "fields": (
                    "www",
                    "wos_researcherid",
                    "scopus_author_id",
                    "google_scholar_id",
                    "url_profilu_uczelni",
                ),
            },
        ),
    )

    # --- zakres i uprawnienia: jak przy edycji autora ----------------------

    def get_queryset(self, request):
        # ``Autor``, nie proxy (docstring modułu); bez kosza. Zakres uczelni
        # bierzemy z admina autora, żeby oba widoki nie mogły się rozjechać.
        qs = (
            Autor.objects.annotate(
                _liczba_wyroznionych=Count("wybrane_publikacje", distinct=True)
            )
            .prefetch_related("identyfikatory__typ")
            .order_by(*self.get_ordering(request))
        )
        uczelnia = getattr(request, "_uczelnia", None)
        if uczelnia and not request.user.is_superuser:
            qs = self._admin_autora.filter_queryset_for_uczelnia(qs, uczelnia)
        return qs

    @property
    def _admin_autora(self):
        return self.admin_site.get_model_admin(Autor)

    def has_view_permission(self, request, obj=None):
        return self._admin_autora.has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._admin_autora.has_change_permission(request, obj)

    def has_module_permission(self, request):
        return self._admin_autora.has_module_permission(request)

    def has_add_permission(self, request, obj=None):
        return False  # autora dodaje się w „Autorzy”

    def has_delete_permission(self, request, obj=None):
        return False  # kosz jest w „Autorzy”

    # --- historia: wspólna z autorem ---------------------------------------

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        if request.method != "POST":
            return super().changeform_view(request, object_id, form_url, extra_context)
        obj = self.get_object(request, unquote(object_id)) if object_id else None
        if obj is None or not self.has_change_permission(request, obj):
            # Django odpowie 403 albo komunikatem o braku rekordu.
            return super().changeform_view(request, object_id, form_url, extra_context)
        zapewnij_wersje_poczatkowa(obj)
        with reversion.create_revision():
            reversion.set_user(request.user)
            return super().changeform_view(request, object_id, form_url, extra_context)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Zmiana samej listy wyróżnionych prac też ma dać wersję autora.
        reversion.add_to_revision(form.instance)

    def log_change(self, request, obj, message):
        wpis = super().log_change(request, obj, message)
        if reversion.is_active():
            reversion.set_comment(wpis.get_change_message())
        return wpis

    def history_view(self, request, object_id, extra_context=None):
        return HttpResponseRedirect(
            reverse("admin:bpp_autor_history", args=(object_id,))
        )

    def view_on_site(self, obj):
        return obj.get_absolute_url()

    # --- kolumny -----------------------------------------------------------

    @admin.display(description="Zdjęcie")
    def miniatura(self, obj):
        if not obj.zdjecie:
            return "—"
        # Kwadrat albo portret 3:4 — wysokość wg zdjęcia.
        return format_html(
            '<img src="{}" alt="" width="48" loading="lazy" '
            'style="height: auto; max-height: 64px; object-fit: cover; '
            'border-radius: 4px">',
            obj.zdjecie.url,
        )

    @admin.display(description="Autor", ordering="sort")
    def autor(self, obj):
        return str(obj)

    @admin.display(description="Biogram", ordering="biogram")
    def skrot_biogramu(self, obj):
        # Znacznik zamykający blok zamieniamy na odstęp — inaczej sąsiednie
        # akapity zlewają się w jedno słowo.
        tekst = strip_tags(obj.biogram_html.replace("</", " </"))
        return truncatechars(" ".join(tekst.split()), 120) or "—"

    @admin.display(description="Profile zewnętrzne")
    def profile_zewnetrzne(self, obj):
        nazwy = [
            nazwa
            for nazwa, wartosc in (
                ("ORCID", obj.orcid),
                ("WoS", obj.wos_researcherid),
                ("Scopus", obj.scopus_author_id),
                ("Google Scholar", obj.google_scholar_id),
                ("uczelnia", obj.url_profilu_uczelni),
                ("WWW", obj.www),
            )
            if wartosc
        ]
        nazwy += [str(i.typ) for i in obj.identyfikatory.all()]
        return ", ".join(nazwy) or "—"

    @admin.display(description="Wyróżnione prace", ordering="_liczba_wyroznionych")
    def liczba_wyroznionych(self, obj):
        return obj._liczba_wyroznionych or "—"

    @admin.display(description="Strona")
    def strona(self, obj):
        if not obj.pokazuj_strone_autora:
            return "ukryta"
        return format_html(
            '<a href="{}" target="_blank">zobacz ↗</a>', obj.get_absolute_url()
        )
