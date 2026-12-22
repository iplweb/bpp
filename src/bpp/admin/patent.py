from django import forms
from django.contrib import admin
from taggit.forms import TextareaTagWidget

from bpp.admin.helpers.djangoql import BppDjangoQLSearchMixin
from bpp.models.patent import Patent, Patent_Autor
from dspace_api.admin_mixins import DSpaceLinkAdminMixin

from .core import generuj_inline_dla_autorow
from .element_repozytorium import (
    Element_RepozytoriumInline,
    Element_RepozytoriumKoszInline,
)
from .filters import OstatnioZmienionePrzezFilter, UtworzonePrzezFilter
from .grant import Grant_RekorduInline
from .helpers import zakladki as z
from .helpers.constance_field_mixin import ConstanceScoringFieldsMixin
from .helpers.fieldsets import (
    ADNOTACJE_Z_DATAMI_FIELDSET,
    MODEL_OPCJONALNIE_NIE_EKSPORTOWANY_DO_API_FIELDSET,
    MODEL_PUNKTOWANY_FIELDSET,
    MODEL_Z_ROKIEM,
    MODEL_Z_WWW,
    MODEL_ZE_SZCZEGOLAMI,
    POZOSTALE_MODELE_FIELDSET,
    AdnotacjeZDatamiMixin,
)
from .helpers.mixins import (
    BppSoftDeleteAdminMixin,
    DomyslnyStatusKorektyMixin,
    Wycinaj_W_z_InformacjiMixin,
)
from .wydawnictwo_zwarte import Wydawnictwo_ZwarteAdmin_Baza
from .xlsx_export import resources
from .xlsx_export.mixins import EksportDanychZFormatowanieMixin, ExportActionsMixin


class Patent_Form(Wycinaj_W_z_InformacjiMixin, forms.ModelForm):
    status_korekty = DomyslnyStatusKorektyMixin.status_korekty

    class Meta:
        model = Patent
        fields = [
            "tekst_przed_pierwszym_autorem",
            "tekst_po_ostatnim_autorze",
            "adnotacje",
            "pbn_id",
            "informacja_z",
            "status_korekty",
            "rok",
            "www",
            "dostep_dnia",
            "public_www",
            "public_dostep_dnia",
            "recenzowana",
            "impact_factor",
            "punkty_kbn",
            "index_copernicus",
            "punktacja_wewnetrzna",
            "punktacja_snip",
            "weryfikacja_punktacji",
            "slowa_kluczowe_eng",
            "informacje",
            "szczegoly",
            "uwagi",
            "strony",
            "tom",
            "legacy_data",
            "nie_eksportuj_przez_api",
            "tytul_oryginalny",
            "data_zgloszenia",
            "numer_zgloszenia",
            "data_decyzji",
            "data_opublikowania",
            "numer_prawa_wylacznego",
            "rodzaj_prawa",
            "typ_patentu",
            "kraj",
            "pierwszenstwo_nr_zgloszenia",
            "wdrozenie",
            "wydzial",
            "uprawnieni",
            "slowa_kluczowe",
        ]

        widgets = {
            "slowa_kluczowe": TextareaTagWidget(attrs={"rows": 2}),
            "uprawnieni": forms.Textarea(attrs={"rows": 2}),
        }


class PatentResource(resources.Wydawnictwo_ResourceBase):
    class Meta:
        model = Patent
        exclude = resources.WYDAWNICTWO_TYPOWE_EXCLUDES
        export_order = resources.WYDAWNICTWO_TYPOWY_EXPORT_ORDER


Patent_AutorInline = generuj_inline_dla_autorow(Patent_Autor)


class Patent_Admin(
    z.ZakladkiFormularzaMixin,
    DSpaceLinkAdminMixin,
    BppDjangoQLSearchMixin,
    ConstanceScoringFieldsMixin,
    AdnotacjeZDatamiMixin,
    EksportDanychZFormatowanieMixin,
    ExportActionsMixin,
    # OSTATNI przed baza terminalna — patrz docstring BppSoftDeleteAdminMixin.
    BppSoftDeleteAdminMixin,
    Wydawnictwo_ZwarteAdmin_Baza,
):
    djangoql_completion_enabled_by_default = False
    djangoql_completion = True

    class Media:
        # FD#449: wiersze „Kraj” i „Pierwszeństwo z polskiego patentu…”
        # widoczne tylko dla patentu zagranicznego.
        # Warstwa wyłącznie wizualna — regułę egzekwuje Patent.clean().
        js = ["/static/bpp/js/patent-typ-kraj.js"]

    resource_classes = [PatentResource]
    bibtex_resource_class = resources.PatentBibTeXResource

    inlines = (
        Patent_AutorInline,
        Grant_RekorduInline,
        Element_RepozytoriumInline,
        Element_RepozytoriumKoszInline,
    )

    list_display = ["tytul_oryginalny", "ostatnio_zmieniony"]

    search_fields = [
        "tytul_oryginalny",
        "szczegoly",
        "uwagi",
        "informacje",
        "slowa_kluczowe__name",
        "rok",
        "adnotacje",
        "numer_zgloszenia",
        "numer_prawa_wylacznego",
        "uprawnieni",
        "pierwszenstwo_nr_zgloszenia",
        "id",
    ]

    list_filter = [
        "status_korekty",
        "recenzowana",
        "rok",
        "wydzial",
        "rodzaj_prawa",
        "typ_patentu",
        "wdrozenie",
        "weryfikacja_punktacji",
        "nie_eksportuj_przez_api",
        OstatnioZmienionePrzezFilter,
        UtworzonePrzezFilter,
    ]

    form = Patent_Form

    fieldsets = (
        (
            "Patent",
            {
                "fields": ("tytul_oryginalny",)
                + MODEL_ZE_SZCZEGOLAMI
                + (
                    "wydzial",
                    "uprawnieni",
                    "rodzaj_prawa",
                    "typ_patentu",
                    "kraj",
                    "pierwszenstwo_nr_zgloszenia",
                    "data_zgloszenia",
                    "numer_zgloszenia",
                    "data_decyzji",
                    "data_opublikowania",
                    "numer_prawa_wylacznego",
                    "wdrozenie",
                )
                + MODEL_Z_ROKIEM
                + MODEL_Z_WWW
            },
        ),
        MODEL_PUNKTOWANY_FIELDSET,
        POZOSTALE_MODELE_FIELDSET,
        ADNOTACJE_Z_DATAMI_FIELDSET,
        MODEL_OPCJONALNIE_NIE_EKSPORTOWANY_DO_API_FIELDSET,
    )

    # Zakładki formularza (``grp_tabs``, django-grappelli) — patrz
    # ``helpers/zakladki.py``; użytkownik może je wyłączyć w profilu.
    grp_tabs = (
        (z.ZAKLADKA_OPIS, ("Patent", z.POZOSTALE)),
        (z.ZAKLADKA_AUTORZY, (Patent_AutorInline,)),
        (z.ZAKLADKA_PUNKTACJA, (z.PUNKTACJA,)),
        (z.ZAKLADKA_GRANTY_BEZ_NAGROD, (Grant_RekorduInline,)),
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


admin.site.register(Patent, Patent_Admin)
