from dal import autocomplete
from django import forms
from django.contrib import admin
from django.forms.utils import flatatt
from django.utils.html import format_html
from mptt.forms import TreeNodeChoiceField
from reversion_compare.admin import CompareVersionAdmin
from taggit.forms import TextareaTagWidget

from bpp.admin.filters import (
    BezJakichkolwiekDyscyplinFilter,
    DOIUstawioneFilter,
    LiczbaZnakowFilter,
    MaKonferencjeFilter,
    OstatnioZmienionePrzezFilter,
    PBN_UID_IDObecnyFilter,
    PBNStatusFilter,
    PublikacjaBiezacejUczelniFilter,
    UtworzonePrzezFilter,
    ZrodloUsunieteWPBNFilter,
)
from bpp.admin.helpers.djangoql import BppDjangoQLSearchMixin
from bpp.admin.helpers.dynamic_columns import BppDynamicColumnsMixin
from bpp.admin.helpers.fieldsets import (
    ADNOTACJE_Z_DATAMI_ORAZ_PBN_FIELDSET,
    ADRESY_WWW_FIELDSET,
    DWA_TYTULY,
    IDENTYFIKATORY_WYDAWNICTWO_FIELDSET,
    MODEL_PUNKTOWANY_WYDAWNICTWO_CIAGLE_FIELDSET,
    MODEL_TYPOWANY_FIELDSET,
    MODEL_Z_ROKIEM,
    MODEL_ZE_SZCZEGOLAMI,
    OPENACCESS_FIELDSET,
    POZOSTALE_MODELE_WYDAWNICTWO_CIAGLE_FIELDSET,
    PRACA_WYBITNA_FIELDSET,
    PRZED_PO_LISCIE_AUTOROW_FIELDSET,
    AdnotacjeZDatamiOrazPBNMixin,
)
from bpp.admin.helpers.mixins import (
    BlokujRekordPrzedZapisemMixin,
    DomyslnyStatusKorektyMixin,
    OdroczPunktyDyscyplinMixin,
)
from bpp.admin.helpers.openaccess import OpenAccessDataUdostepnieniaFormMixin
from bpp.admin.helpers.pbn_api.gui import sprobuj_policzyc_sloty
from bpp.admin.helpers.pbn_api.uprawnienia import WysylkaDoPBNAdminMixin
from bpp.admin.helpers.widgets import (
    COMMA_DECIMAL_FIELD_OVERRIDE,
    NIZSZE_TEXTFIELD_Z_MAPA_ZNAKOW,
)
from bpp.admin.helpers.wyszukiwanie import (
    WyszukiwanieBezDistinctMixin,
    WyszukiwaniePomijaPolaLiczboweMixin,
    WyszukiwanieTrygramoweMixin,
)
from bpp.admin.nagroda import NagrodaInline
from bpp.models import (  # Publikacja_Habilitacyjna
    Charakter_Formalny,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Streszczenie,
    Wydawnictwo_Ciagle_Tytul,
    Wydawnictwo_Ciagle_Zewnetrzna_Baza_Danych,
    Zrodlo,
    nie_zawiera_adresu_doi_org,
    nie_zawiera_http_https,
)

# Proste tabele
from bpp.models.konferencja import Konferencja
from bpp.models.wydawnictwo_ciagle import Wydawnictwo_Ciagle_Autor
from crossref_bpp.mixins import StaryCrossrefNaImporterMixin
from dspace_api.actions import wyslij_do_dspace, wyslij_do_dspace_w_tle
from dspace_api.admin_mixins import DSpaceLinkAdminMixin
from importer_publikacji.wzbogacanie.admin import WzbogacanieRekorduAdminMixin
from pbn_api.models import Publication

from . import BaseBppAdminMixin
from .actions import (
    pobierz_odpowiedniki_z_pbn_w_tle,
    ustaw_po_korekcie,
    ustaw_przed_korekta,
    ustaw_w_trakcie_korekty,
    wyslij_do_pbn,
    wyslij_do_pbn_w_tle,
)
from .core import KolumnyZeSkrotamiMixin, generuj_inline_dla_autorow

# Widget do automatycznego uzupełniania punktacji wydawnictwa ciągłego
from .element_repozytorium import (
    Element_RepozytoriumInline,
    Element_RepozytoriumKoszInline,
)
from .grant import Grant_RekorduInline
from .helpers import (
    poszukaj_duplikatu_pola_www_i_ewentualnie_zmien,
    sprawdz_duplikaty_www_doi,
)
from .helpers import zakladki as z
from .helpers.constance_field_mixin import ConstanceScoringFieldsMixin
from .helpers.fieldsets import (
    MODEL_OPCJONALNIE_NIE_EKSPORTOWANY_DO_API_FIELDSET,
    MODEL_Z_OPLATA_ZA_PUBLIKACJE_FIELDSET,
    MODEL_Z_POLAMI_EWALUACJI_PBN_FIELDSET,
)
from .helpers.mixins import (
    BppSoftDeleteAdminMixin,
    OptionalPBNSaveMixin,
    RestrictDeletionWhenPBNUIDSetMixin,
)
from .helpers.ukryte_slowniki import (
    FormularzZUkrytymiSlownikami,
    ZachowajUkrytaPozycjeSlownikaMixin,
)
from .helpers.wersje import HistoriaWersjiMixin
from .xlsx_export import resources
from .xlsx_export.mixins import EksportDanychZFormatowanieMixin, ExportActionsMixin
from .zglos_publikacje_helpers import UzupelniajWstepneDanePoNumerzeZgloszeniaMixin

#
# Wydaniwcto Ciągłe
#


class Button(forms.Widget):
    """
    A widget that handles a submit button.
    """

    def render(self, name, value, attrs=None, renderer=None):
        final_attrs = self.build_attrs(self.attrs, dict(type="button", name=name))

        return format_html(
            '<input type="button"{} value="{}" />',
            flatatt(final_attrs),
            final_attrs["label"],
        )


class CleanDOIWWWPublicWWWMixin:
    def clean_www(self):
        v = self.cleaned_data.get("www")
        nie_zawiera_adresu_doi_org(v)
        return v

    def clean_public_www(self):
        v = self.cleaned_data.get("public_www")
        nie_zawiera_adresu_doi_org(v)
        return v

    def clean_doi(self):
        v = self.cleaned_data.get("doi")
        nie_zawiera_http_https(v)
        return v


class Wydawnictwo_CiagleForm(
    ZachowajUkrytaPozycjeSlownikaMixin,
    OpenAccessDataUdostepnieniaFormMixin,
    CleanDOIWWWPublicWWWMixin,
    forms.ModelForm,
):
    zrodlo = forms.ModelChoiceField(
        queryset=Zrodlo.objects.all(),
        widget=autocomplete.ModelSelect2(url="bpp:admin-zrodlo-autocomplete"),
    )

    uzupelnij_punktacje = forms.CharField(
        initial=None,
        max_length=50,
        required=False,
        label="Uzupełnij punktację",
        widget=Button(
            dict(
                id="id_uzupelnij_punktacje",
                label="Uzupełnij punktację",
            )
        ),
    )

    konferencja = forms.ModelChoiceField(
        required=False,
        queryset=Konferencja.objects.all(),
        widget=autocomplete.ModelSelect2(
            url="bpp:konferencja-autocomplete",
            attrs={"class": "bpp-autocomplete-wide"},
        ),
    )

    pbn_uid = forms.ModelChoiceField(
        label="Odpowiednik w PBN",
        required=False,
        queryset=Publication.objects.all(),
        widget=autocomplete.ModelSelect2(
            url="bpp:publication-autocomplete",
            attrs={"class": "bpp-autocomplete-wide"},
        ),
    )

    charakter_formalny = TreeNodeChoiceField(
        required=True, queryset=Charakter_Formalny.objects.all()
    )

    status_korekty = DomyslnyStatusKorektyMixin.status_korekty

    class Meta:
        model = Wydawnictwo_Ciagle
        fields = [
            "tekst_przed_pierwszym_autorem",
            "tekst_po_ostatnim_autorze",
            "liczba_znakow_wydawniczych",
            "adnotacje",
            "pbn_id",
            "issn",
            "e_issn",
            "informacja_z",
            "tytul_oryginalny",
            "tytul",
            "status_korekty",
            "rok",
            "www",
            "dostep_dnia",
            "public_www",
            "public_dostep_dnia",
            "pubmed_id",
            "pmc_id",
            "doi",
            "dane_badawcze",
            "recenzowana",
            "impact_factor",
            "punkty_kbn",
            "index_copernicus",
            "punktacja_wewnetrzna",
            "punktacja_snip",
            "weryfikacja_punktacji",
            "typ_kbn",
            "jezyk",
            "jezyk_alt",
            "jezyk_orig",
            "kwartyl_w_scopus",
            "kwartyl_w_wos",
            "slowa_kluczowe_eng",
            "informacje",
            "szczegoly",
            "uwagi",
            "strony",
            "tom",
            "nr_zeszytu",
            "charakter_formalny",
            "legacy_data",
            "praca_wybitna",
            "uzasadnienie_wybitnosci",
            "pbn_uid",
            "opl_pub_cost_free",
            "opl_pub_research_potential",
            "opl_pub_research_or_development_projects",
            "opl_pub_other",
            "opl_pub_amount",
            "konferencja",
            "openaccess_wersja_tekstu",
            "openaccess_licencja",
            "openaccess_czas_publikacji",
            "openaccess_ilosc_miesiecy",
            "liczba_cytowan",
            "numer_odbitki",
            "nie_eksportuj_przez_api",
            "openaccess_tryb_dostepu",
            "zrodlo",
            "uzupelnij_punktacje",
            "slowa_kluczowe",
        ]

        widgets = {
            "strony": forms.TextInput(attrs={"class": "bpp-input-narrow"}),
            "tom": forms.TextInput(attrs={"class": "bpp-input-narrow"}),
            "nr_zeszytu": forms.TextInput(attrs={"class": "bpp-input-narrow"}),
            "slowa_kluczowe": TextareaTagWidget(attrs={"rows": 2}),
        }


class Wydawnictwo_Ciagle_Zewnetrzna_Baza_DanychForm(forms.ModelForm):
    class Meta:
        fields = ["baza", "info"]


class Wydawnictwo_Ciagle_TytulInline(admin.StackedInline):
    model = Wydawnictwo_Ciagle_Tytul
    form = FormularzZUkrytymiSlownikami
    extra = 0
    fields = ["jezyk", "kod_jezyka_pbn", "tytul"]


class Wydawnictwo_Ciagle_StreszczenieInline(admin.StackedInline):
    model = Wydawnictwo_Ciagle_Streszczenie
    form = FormularzZUkrytymiSlownikami
    extra = 0
    fields = ["jezyk_streszczenia", "streszczenie"]


class Wydawnictwo_Ciagle_Zewnetrzna_Baza_DanychInline(admin.StackedInline):
    model = Wydawnictwo_Ciagle_Zewnetrzna_Baza_Danych
    extra = 0
    form = Wydawnictwo_Ciagle_Zewnetrzna_Baza_DanychForm


Wydawnictwo_Ciagle_AutorInline = generuj_inline_dla_autorow(Wydawnictwo_Ciagle_Autor)


class Wydawnictwo_CiagleAdmin(
    z.ZakladkiFormularzaMixin,
    # Pierwszy: stare adresy „Pobierz z CrossRef” → importer publikacji.
    StaryCrossrefNaImporterMixin,
    WysylkaDoPBNAdminMixin,
    WzbogacanieRekorduAdminMixin,
    OdroczPunktyDyscyplinMixin,
    BlokujRekordPrzedZapisemMixin,
    DSpaceLinkAdminMixin,
    ConstanceScoringFieldsMixin,
    BppDjangoQLSearchMixin,
    # Po DjangoQL: obejmuje zwykłe wyszukiwanie (patrz docstring mixinu).
    WyszukiwanieBezDistinctMixin,
    WyszukiwaniePomijaPolaLiczboweMixin,
    WyszukiwanieTrygramoweMixin,
    OptionalPBNSaveMixin,
    KolumnyZeSkrotamiMixin,
    AdnotacjeZDatamiOrazPBNMixin,
    BaseBppAdminMixin,
    UzupelniajWstepneDanePoNumerzeZgloszeniaMixin,
    EksportDanychZFormatowanieMixin,
    ExportActionsMixin,
    BppDynamicColumnsMixin,
    RestrictDeletionWhenPBNUIDSetMixin,
    # OSTATNI przed ModelAdmin — patrz docstring BppSoftDeleteAdminMixin.
    BppSoftDeleteAdminMixin,
    # Historia zmian (FD#587): tuż przed terminalną klasą admina.
    HistoriaWersjiMixin,
    CompareVersionAdmin,
):
    change_list_template = "admin/bpp/wydawnictwo_ciagle/change_list.html"
    import_export_change_list_template = "admin/bpp/wydawnictwo_ciagle/change_list.html"

    resource_classes = [resources.Wydawnictwo_CiagleResource]
    bibtex_resource_class = resources.Wydawnictwo_CiagleBibTeXResource

    djangoql_completion_enabled_by_default = False
    djangoql_completion = True

    formfield_overrides = {
        **NIZSZE_TEXTFIELD_Z_MAPA_ZNAKOW,
        **COMMA_DECIMAL_FIELD_OVERRIDE,
    }

    actions = [
        ustaw_po_korekcie,
        ustaw_w_trakcie_korekty,
        ustaw_przed_korekta,
        wyslij_do_pbn,
        wyslij_do_pbn_w_tle,
        pobierz_odpowiedniki_z_pbn_w_tle,
        wyslij_do_dspace,
        wyslij_do_dspace_w_tle,
    ]

    form = Wydawnictwo_CiagleForm

    ordering = ("-ostatnio_zmieniony",)

    list_display_always = ["tytul_oryginalny"]

    list_display_default = [
        "zrodlo_col",
        "rok",
        "typ_kbn__skrot",
        "charakter_formalny__skrot",
        "liczba_znakow_wydawniczych",
        "ostatnio_zmieniony",
    ]

    list_display_allowed = "__all__"

    list_select_related = {
        "__always__": ["typ_kbn", "charakter_formalny"],
        "zrodlo_col": ["zrodlo"],
    }

    search_fields = [
        "tytul",
        "tytul_oryginalny",
        "szczegoly",
        "uwagi",
        "informacje",
        "slowa_kluczowe__name",
        "rok",
        "id",
        "issn",
        "e_issn",
        "zrodlo__nazwa",
        "zrodlo__skrot",
        "adnotacje",
        "liczba_znakow_wydawniczych",
        "konferencja__nazwa",
        "doi",
        "pbn_uid__pk",
    ]

    list_filter = [
        "status_korekty",
        "recenzowana",
        "typ_kbn",
        "charakter_formalny",
        "jezyk",
        LiczbaZnakowFilter,
        "rok",
        MaKonferencjeFilter,
        DOIUstawioneFilter,
        "weryfikacja_punktacji",
        "nie_eksportuj_przez_api",
        "openaccess_tryb_dostepu",
        "openaccess_wersja_tekstu",
        "openaccess_licencja",
        "openaccess_czas_publikacji",
        OstatnioZmienionePrzezFilter,
        UtworzonePrzezFilter,
        PBN_UID_IDObecnyFilter,
        PBNStatusFilter,
        ZrodloUsunieteWPBNFilter,
        BezJakichkolwiekDyscyplinFilter,
        PublikacjaBiezacejUczelniFilter,
    ]

    autocomplete_fields = [
        "pbn_uid",
    ]

    fieldsets = (
        (
            "Wydawnictwo ciągłe",
            {
                "fields": DWA_TYTULY
                + (
                    "zrodlo",
                    "konferencja",
                )
                + MODEL_ZE_SZCZEGOLAMI
                + ("nr_zeszytu",)
                + MODEL_Z_ROKIEM
            },
        ),
        IDENTYFIKATORY_WYDAWNICTWO_FIELDSET,
        ADRESY_WWW_FIELDSET,
        OPENACCESS_FIELDSET,
        MODEL_TYPOWANY_FIELDSET,
        MODEL_PUNKTOWANY_WYDAWNICTWO_CIAGLE_FIELDSET,
        POZOSTALE_MODELE_WYDAWNICTWO_CIAGLE_FIELDSET,
        ADNOTACJE_Z_DATAMI_ORAZ_PBN_FIELDSET,
        MODEL_OPCJONALNIE_NIE_EKSPORTOWANY_DO_API_FIELDSET,
        MODEL_Z_POLAMI_EWALUACJI_PBN_FIELDSET,
        PRACA_WYBITNA_FIELDSET,
        PRZED_PO_LISCIE_AUTOROW_FIELDSET,
        MODEL_Z_OPLATA_ZA_PUBLIKACJE_FIELDSET,
    )

    inlines = (
        Wydawnictwo_Ciagle_AutorInline,
        NagrodaInline,
        Wydawnictwo_Ciagle_Zewnetrzna_Baza_DanychInline,
        Grant_RekorduInline,
        Element_RepozytoriumInline,
        Element_RepozytoriumKoszInline,
        Wydawnictwo_Ciagle_TytulInline,
        Wydawnictwo_Ciagle_StreszczenieInline,
    )

    # Zakładki formularza (``grp_tabs``, django-grappelli) — patrz
    # ``helpers/zakladki.py``; użytkownik może je wyłączyć w profilu.
    grp_tabs = (
        (z.ZAKLADKA_OPIS, ("Wydawnictwo ciągłe", z.TYP, z.POZOSTALE)),
        (z.ZAKLADKA_AUTORZY, (Wydawnictwo_Ciagle_AutorInline, z.PRZED_PO_AUTORACH)),
        (
            z.ZAKLADKA_PUNKTACJA,
            (z.PUNKTACJA, z.POLA_PBN, z.PRACA_WYBITNA, z.OPLATA),
        ),
        (
            z.ZAKLADKA_IDENTYFIKATORY,
            (
                z.IDENTYFIKATORY,
                z.ADRESY_WWW,
                z.OPENACCESS,
                Wydawnictwo_Ciagle_Zewnetrzna_Baza_DanychInline,
            ),
        ),
        (
            z.ZAKLADKA_TYTULY,
            (Wydawnictwo_Ciagle_TytulInline, Wydawnictwo_Ciagle_StreszczenieInline),
        ),
        (z.ZAKLADKA_GRANTY, (Grant_RekorduInline, NagrodaInline)),
        (
            z.ZAKLADKA_REPOZYTORIUM,
            (
                z.REPOZYTORIUM_DSPACE,
                Element_RepozytoriumInline,
                Element_RepozytoriumKoszInline,
            ),
        ),
        (z.ZAKLADKA_ADNOTACJE, (z.ADNOTACJE, z.EKSPORT_DO_API)),
    )

    def zrodlo_col(self, obj):
        if obj.zrodlo:
            try:
                return obj.zrodlo.nazwa
            except Zrodlo.DoesNotExist:
                return ""

    zrodlo_col.admin_order_field = "zrodlo__nazwa"
    zrodlo_col.short_description = "Źródło"

    def save_model(self, request, obj, form, change):
        poszukaj_duplikatu_pola_www_i_ewentualnie_zmien(request, obj)
        super().save_model(request, obj, form, change)
        sprobuj_policzyc_sloty(request, obj)
        sprawdz_duplikaty_www_doi(request, obj)

    def lookup_allowed(self, lookup, value, request=None):
        if lookup in (
            "autorzy_set__dyscyplina_naukowa__isnull",
            "autorzy_set__data_oswiadczenia__isnull",
            "autorzy_set__autor__id__exact",
        ):
            return True
        return super().lookup_allowed(lookup, value, request)


admin.site.register(Wydawnictwo_Ciagle, Wydawnictwo_CiagleAdmin)
