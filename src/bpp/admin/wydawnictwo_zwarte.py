from dal import autocomplete
from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.utils.html import format_html
from mptt.forms import TreeNodeChoiceField
from reversion_compare.admin import CompareVersionAdmin
from taggit.forms import TextareaTagWidget

from bpp.admin import helpers
from bpp.admin.filters import (
    BezJakichkolwiekDyscyplinFilter,
    CalkowitaLiczbaAutorowFilter,
    DOIUstawioneFilter,
    JestWydawnictwemNadrzednymDlaFilter,
    LiczbaZnakowFilter,
    MaKonferencjeFilter,
    MaWydawnictwoNadrzedneFilter,
    OstatnioZmienionePrzezFilter,
    PBN_UID_IDObecnyFilter,
    PBNStatusFilter,
    PublikacjaBiezacejUczelniFilter,
    UtworzonePrzezFilter,
)
from bpp.admin.helpers import fieldsets
from bpp.admin.helpers.djangoql import BppDjangoQLSearchMixin
from bpp.admin.helpers.dynamic_columns import BppDynamicColumnsMixin
from bpp.admin.helpers.openaccess import OpenAccessDataUdostepnieniaFormMixin
from bpp.admin.helpers.pbn_api.uprawnienia import WysylkaDoPBNAdminMixin
from bpp.admin.helpers.widgets import COMMA_DECIMAL_FIELD_OVERRIDE
from bpp.admin.helpers.wyszukiwanie import (
    WyszukiwanieBezDistinctMixin,
    WyszukiwaniePomijaPolaLiczboweMixin,
    WyszukiwanieTrygramoweMixin,
)
from bpp.models import (
    Charakter_Formalny,
    Wydawca,
    Wydawnictwo_Zwarte,
    Wydawnictwo_Zwarte_Autor,
    Wydawnictwo_Zwarte_Streszczenie,
    Wydawnictwo_Zwarte_Tytul,
    Wydawnictwo_Zwarte_Zewnetrzna_Baza_Danych,
)
from bpp.models.konferencja import Konferencja
from bpp.models.seria_wydawnicza import Seria_Wydawnicza
from crossref_bpp.mixins import StaryCrossrefNaImporterMixin
from dspace_api.actions import wyslij_do_dspace, wyslij_do_dspace_w_tle
from dspace_api.admin_mixins import DSpaceLinkAdminMixin
from import_common.normalization import normalize_isbn
from importer_publikacji.wzbogacanie.admin import WzbogacanieRekorduAdminMixin
from pbn_api.models import Publication

from .actions import (
    pobierz_odpowiedniki_z_pbn_w_tle,
    ustaw_po_korekcie,
    ustaw_przed_korekta,
    ustaw_w_trakcie_korekty,
    wyslij_do_pbn,
    wyslij_do_pbn_w_tle,
)
from .core import BaseBppAdminMixin, KolumnyZeSkrotamiMixin, generuj_inline_dla_autorow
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
from .helpers.mixins import (
    BlokujRekordPrzedZapisemMixin,
    BppSoftDeleteAdminMixin,
    OdroczPunktyDyscyplinMixin,
    OptionalPBNSaveMixin,
    RestrictDeletionWhenPBNUIDSetMixin,
)
from .helpers.ukryte_slowniki import (
    FormularzZUkrytymiSlownikami,
    ZachowajUkrytaPozycjeSlownikaMixin,
)
from .helpers.wersje import HistoriaWersjiMixin
from .nagroda import NagrodaInline

# Proste tabele
from .wydawnictwo_ciagle import CleanDOIWWWPublicWWWMixin
from .xlsx_export import resources
from .xlsx_export.mixins import EksportDanychZFormatowanieMixin, ExportActionsMixin
from .zglos_publikacje_helpers import UzupelniajWstepneDanePoNumerzeZgloszeniaMixin


class Wydawnictwo_Zwarte_TytulInline(admin.StackedInline):
    model = Wydawnictwo_Zwarte_Tytul
    form = FormularzZUkrytymiSlownikami
    extra = 0
    fields = ["jezyk", "kod_jezyka_pbn", "tytul"]


class Wydawnictwo_Zwarte_StreszczenieInline(admin.StackedInline):
    model = Wydawnictwo_Zwarte_Streszczenie
    form = FormularzZUkrytymiSlownikami
    extra = 0
    fields = ["jezyk_streszczenia", "streszczenie"]


class Wydawnictwo_ZwarteAdmin_Baza(
    WysylkaDoPBNAdminMixin,
    OdroczPunktyDyscyplinMixin,
    BlokujRekordPrzedZapisemMixin,
    BaseBppAdminMixin,
    # Historia zmian (FD#587): tuż przed terminalną klasą admina.
    HistoriaWersjiMixin,
    CompareVersionAdmin,
):
    formfield_overrides = {
        **helpers.widgets.NIZSZE_TEXTFIELD_Z_MAPA_ZNAKOW,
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

    list_display_always = [
        "tytul_oryginalny",
    ]

    list_display_default = [
        "wydawnictwo",
        "doi",
        "wydawnictwo_nadrzedne_col",
        "rok",
        "typ_kbn__skrot",
        "charakter_formalny__skrot",
        "ostatnio_zmieniony",
    ]

    list_display_allowed = "__all__"

    search_fields = [
        "tytul",
        "tytul_oryginalny",
        "szczegoly",
        "uwagi",
        "informacje",
        "slowa_kluczowe__name",
        "rok",
        "isbn",
        "id",
        "wydawca__nazwa",
        "wydawca_opis",
        "redakcja",
        "adnotacje",
        "liczba_znakow_wydawniczych",
        "wydawnictwo_nadrzedne__tytul_oryginalny",
        "konferencja__nazwa",
        "doi",
        "pbn_uid__pk",
    ]

    list_filter = [
        "status_korekty",
        "recenzowana",
        "typ_kbn",
        "charakter_formalny",
        "informacja_z",
        "jezyk",
        LiczbaZnakowFilter,
        "rok",
        JestWydawnictwemNadrzednymDlaFilter,
        MaWydawnictwoNadrzedneFilter,
        MaKonferencjeFilter,
        DOIUstawioneFilter,
        "weryfikacja_punktacji",
        "nie_eksportuj_przez_api",
        OstatnioZmienionePrzezFilter,
        UtworzonePrzezFilter,
        PBN_UID_IDObecnyFilter,
        PBNStatusFilter,
        BezJakichkolwiekDyscyplinFilter,
        PublikacjaBiezacejUczelniFilter,
    ]

    # Usunąć przed wcomitowaniem

    # fieldsets = (
    #     ('Wydawnictwo zwarte', {
    #         'fields':
    #             DWA_TYTULY
    #             + MODEL_ZE_SZCZEGOLAMI
    #             + ('miejsce_i_rok', 'wydawnictwo',)
    #             + MODEL_Z_ISBN
    #             + MODEL_Z_ROKIEM
    #     }),
    #     EKSTRA_INFORMACJE_WYDAWNICTWO_ZWARTE_FIELDSET,
    #     MODEL_TYPOWANY_FIELDSET,
    #     MODEL_PUNKTOWANY_FIELDSET,
    #     POZOSTALE_MODELE_FIELDSET,
    #     ADNOTACJE_Z_DATAMI_ORAZ_PBN_FIELDSET)

    def wydawnictwo_nadrzedne_col(self, obj):
        try:
            return obj.wydawnictwo_nadrzedne.tytul_oryginalny
        except Wydawnictwo_Zwarte.DoesNotExist:
            return ""
        except AttributeError:
            return ""

    wydawnictwo_nadrzedne_col.short_description = "Wydawnictwo nadrzędne"
    wydawnictwo_nadrzedne_col.admin_order_field = (
        "wydawnictwo_nadrzedne__tytul_oryginalny"
    )


class Wydawnictwo_ZwarteForm(
    ZachowajUkrytaPozycjeSlownikaMixin,
    OpenAccessDataUdostepnieniaFormMixin,
    helpers.mixins.Wycinaj_W_z_InformacjiMixin,
    CleanDOIWWWPublicWWWMixin,
    forms.ModelForm,
):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._warnings = []

    def _sprawdz_isbn_z_nadrzednym(
        self, rekord_isbn, rekord_e_isbn, nadrzedne_isbn_list, nazwa_nadrzednego
    ):
        """
        Sprawdza zgodność ISBN rekordu z ISBN wydawnictwa nadrzędnego.

        Args:
            rekord_isbn: ISBN rekordu
            rekord_e_isbn: E-ISBN rekordu
            nadrzedne_isbn_list: lista ISBN-ów nadrzędnych do sprawdzenia
            nazwa_nadrzednego: nazwa wydawnictwa nadrzędnego (dla komunikatów)

        Returns:
            tuple: (is_valid: bool, warning_message: str|None)
                - is_valid: True jeśli walidacja przeszła, False jeśli błąd
                - warning_message: None lub komunikat ostrzeżenia
        """
        # Normalizuj ISBN rekordu
        norm_isbn = normalize_isbn(rekord_isbn)
        norm_e_isbn = normalize_isbn(rekord_e_isbn)

        # Normalizuj ISBN nadrzędnych
        norm_nadrzedne = [normalize_isbn(isbn) for isbn in nadrzedne_isbn_list if isbn]

        # Przypadek 1: rekord nie ma żadnego ISBN - pozwól bez ostrzeżenia
        if not norm_isbn and not norm_e_isbn:
            return (True, None)

        # Przypadek 2: nadrzędne nie ma żadnego ISBN - pozwól z ostrzeżeniem
        if not any(norm_nadrzedne):
            return (
                True,
                f"Wydawnictwo nadrzędne '{nazwa_nadrzednego}' nie ma uzupełnionego pola ISBN",
            )

        # Przypadek 3: sprawdź zgodność - jeśli którykolwiek ISBN rekordu pasuje do któregokolwiek ISBN nadrzędnego
        rekord_isbns = [i for i in [norm_isbn, norm_e_isbn] if i]
        if any(
            r_isbn == n_isbn
            for r_isbn in rekord_isbns
            for n_isbn in norm_nadrzedne
            if n_isbn
        ):
            return (True, None)

        # Przypadek 4: niezgodność - nie pozwól na zapis
        isbn_display = rekord_isbn or rekord_e_isbn
        nadrzedne_isbn_display = ", ".join(
            [isbn for isbn in nadrzedne_isbn_list if isbn]
        )
        return (
            False,
            f"ISBN rekordu ({isbn_display}) nie zgadza się z ISBN wydawnictwa nadrzędnego ({nadrzedne_isbn_display})",
        )

    wydawnictwo_nadrzedne = forms.ModelChoiceField(
        required=False,
        queryset=Wydawnictwo_Zwarte.objects.all(),
        label="Wydawnictwo nadrzędne",
        widget=autocomplete.ModelSelect2(
            url="bpp:wydawnictwo-nadrzedne-autocomplete",
            attrs={"class": "bpp-autocomplete-wide"},
        ),
    )

    wydawnictwo_nadrzedne_w_pbn = forms.ModelChoiceField(
        required=False,
        queryset=Publication.objects.all(),
        label="Wydawnictwo nadrzędne w PBN",
        help_text="""Jeżeli ten rekord to rozdział, a redakcja książki nie jest z obecnej instytucji, możesz uzupełnić
    to pole, aby móc wysłać 'swój' rozdział do PBNu i jednocześnie nie musieć dodawać do bazy BPP 'cudzej' książki.
    Innymi słowy, jeżeli 'okładki' dla Twojego rozdziału znajdują się w PBN i nie chcesz ich dodawać do BPP,
    to skorzystaj z tego pola. Jeżeli jednak wypełnisz to pole, to musisz pozostawić oryginalne
    'Wydawnictwo nadrzędne' puste. """,
        widget=autocomplete.ModelSelect2(
            url="bpp:wydawnictwo-nadrzedne-w-pbn-autocomplete",
            attrs={"class": "bpp-autocomplete-wide"},
        ),
    )

    wydawca = forms.ModelChoiceField(
        required=False,
        queryset=Wydawca.objects.all(),
        help_text="Przy rozdziale (gdy wskazano wydawnictwo nadrzędne) wydawca "
        "jest dziedziczony po wydawnictwie nadrzędnym, o ile pozostawisz to pole "
        "puste. Możesz wpisać innego wydawcę ręcznie.",
        widget=autocomplete.ModelSelect2(
            url="bpp:wydawca-autocomplete", attrs={"class": "bpp-autocomplete-wide"}
        ),
    )

    konferencja = forms.ModelChoiceField(
        required=False,
        queryset=Konferencja.objects.all(),
        widget=autocomplete.ModelSelect2(
            url="bpp:konferencja-autocomplete", attrs={"class": "bpp-autocomplete-wide"}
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

    seria_wydawnicza = forms.ModelChoiceField(
        required=False,
        queryset=Seria_Wydawnicza.objects.all(),
        widget=autocomplete.ModelSelect2(
            url="bpp:seria-wydawnicza-autocomplete",
            attrs={"class": "bpp-autocomplete-wide"},
        ),
    )

    charakter_formalny = TreeNodeChoiceField(
        required=True, queryset=Charakter_Formalny.objects.all()
    )

    status_korekty = helpers.mixins.DomyslnyStatusKorektyMixin.status_korekty

    def clean(self):
        cleaned_data = super().clean()

        isbn = cleaned_data.get("isbn")
        e_isbn = cleaned_data.get("e_isbn")
        wydawnictwo_nadrzedne = cleaned_data.get("wydawnictwo_nadrzedne")
        wydawnictwo_nadrzedne_w_pbn = cleaned_data.get("wydawnictwo_nadrzedne_w_pbn")

        # Walidacja ISBN dla wydawnictwo_nadrzedne
        if wydawnictwo_nadrzedne:
            nadrzedne_isbns = [wydawnictwo_nadrzedne.isbn, wydawnictwo_nadrzedne.e_isbn]
            is_valid, message = self._sprawdz_isbn_z_nadrzednym(
                isbn, e_isbn, nadrzedne_isbns, wydawnictwo_nadrzedne.tytul_oryginalny
            )

            if not is_valid:
                raise ValidationError({"isbn": message, "e_isbn": message})

            if message:
                self._warnings.append(message)

        # Walidacja ISBN dla wydawnictwo_nadrzedne_w_pbn
        if wydawnictwo_nadrzedne_w_pbn:
            nadrzedne_isbns = [wydawnictwo_nadrzedne_w_pbn.isbn]
            is_valid, message = self._sprawdz_isbn_z_nadrzednym(
                isbn, e_isbn, nadrzedne_isbns, str(wydawnictwo_nadrzedne_w_pbn)
            )

            if not is_valid:
                raise ValidationError({"isbn": message, "e_isbn": message})

            if message:
                self._warnings.append(message)

        self._dziedzicz_wydawce_po_nadrzednym(cleaned_data, wydawnictwo_nadrzedne)

        return cleaned_data

    def _dziedzicz_wydawce_po_nadrzednym(self, cleaned_data, wydawnictwo_nadrzedne):
        """Dziedziczenie wydawcy po wydawnictwie nadrzędnym (rozdziale).

        Freshdesk #385. Jeżeli rekord ma wskazane wydawnictwo nadrzędne
        (czyli jest rozdziałem), a operator nie podał własnego wydawcy —
        podstaw wydawcę z wydawnictwa nadrzędnego. Jawnie wpisany wydawca
        NIE jest nadpisywany. Mutuje ``cleaned_data`` w miejscu.
        """
        if not wydawnictwo_nadrzedne:
            return
        if cleaned_data.get("wydawca"):
            return
        if wydawnictwo_nadrzedne.wydawca_id is None:
            return

        cleaned_data["wydawca"] = wydawnictwo_nadrzedne.wydawca
        self._warnings.append(
            "Wydawca został odziedziczony po wydawnictwie nadrzędnym "
            f"'{wydawnictwo_nadrzedne.tytul_oryginalny}': "
            f"{wydawnictwo_nadrzedne.wydawca}."
        )

    class Meta:
        model = Wydawnictwo_Zwarte
        fields = [
            "tekst_przed_pierwszym_autorem",
            "tekst_po_ostatnim_autorze",
            "liczba_znakow_wydawniczych",
            "adnotacje",
            "pbn_id",
            "issn",
            "e_issn",
            "isbn",
            "e_isbn",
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
            "slowa_kluczowe_eng",
            "informacje",
            "szczegoly",
            "uwagi",
            "strony",
            "tom",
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
            "seria_wydawnicza",
            "numer_w_serii",
            "konferencja",
            "openaccess_wersja_tekstu",
            "openaccess_licencja",
            "openaccess_czas_publikacji",
            "openaccess_ilosc_miesiecy",
            "liczba_cytowan",
            "numer_odbitki",
            "nie_eksportuj_przez_api",
            "miejsce_i_rok",
            "wydawca",
            "wydawca_opis",
            "oznaczenie_wydania",
            "redakcja",
            "openaccess_tryb_dostepu",
            "wydawnictwo_nadrzedne",
            "wydawnictwo_nadrzedne_w_pbn",
            "calkowita_liczba_autorow",
            "calkowita_liczba_redaktorow",
            "slowa_kluczowe",
        ]
        widgets = {
            "strony": forms.TextInput(attrs={"class": "bpp-input-narrow"}),
            "tom": forms.TextInput(attrs={"class": "bpp-input-narrow"}),
            "slowa_kluczowe": TextareaTagWidget(attrs={"rows": 2}),
        }

    class Media:
        # Freshdesk #385: podświetlenie wymaganego pola "wydawca" przy
        # rozdziale (rekord z wydawnictwem nadrzędnym). Warstwa wyłącznie
        # wizualna — dziedziczenie wydawcy realizuje serwer w clean().
        js = ["/static/bpp/js/wydawnictwo_zwarte_wydawca.js"]
        css = {"all": ["/static/bpp/css/wydawnictwo_zwarte_wydawca.css"]}


class Wydawnictwo_Zwarte_Zewnetrzna_Baza_DanychForm(forms.ModelForm):
    class Meta:
        fields = ["baza", "info"]


class Wydawnictwo_Zwarte_Zewnetrzna_Baza_DanychInline(admin.StackedInline):
    model = Wydawnictwo_Zwarte_Zewnetrzna_Baza_Danych
    extra = 0
    form = Wydawnictwo_Zwarte_Zewnetrzna_Baza_DanychForm


Wydawnictwo_Zwarte_AutorInline = generuj_inline_dla_autorow(Wydawnictwo_Zwarte_Autor)


class Wydawnictwo_ZwarteAdmin(
    z.ZakladkiFormularzaMixin,
    # Pierwszy: stare adresy „Pobierz z CrossRef” → importer publikacji.
    StaryCrossrefNaImporterMixin,
    WzbogacanieRekorduAdminMixin,
    DSpaceLinkAdminMixin,
    ConstanceScoringFieldsMixin,
    BppDjangoQLSearchMixin,
    # Po DjangoQL: obejmuje zwykłe wyszukiwanie (patrz docstring mixinu).
    WyszukiwanieBezDistinctMixin,
    WyszukiwaniePomijaPolaLiczboweMixin,
    WyszukiwanieTrygramoweMixin,
    KolumnyZeSkrotamiMixin,
    helpers.mixins.AdnotacjeZDatamiOrazPBNMixin,
    OptionalPBNSaveMixin,
    EksportDanychZFormatowanieMixin,
    ExportActionsMixin,
    UzupelniajWstepneDanePoNumerzeZgloszeniaMixin,
    BppDynamicColumnsMixin,
    RestrictDeletionWhenPBNUIDSetMixin,
    # OSTATNI przed baza terminalna — patrz docstring BppSoftDeleteAdminMixin.
    BppSoftDeleteAdminMixin,
    Wydawnictwo_ZwarteAdmin_Baza,
):
    change_list_template = "admin/bpp/wydawnictwo_zwarte/change_list.html"
    import_export_change_list_template = "admin/bpp/wydawnictwo_zwarte/change_list.html"

    form = Wydawnictwo_ZwarteForm
    djangoql_completion_enabled_by_default = False
    djangoql_completion = True
    search_fields = Wydawnictwo_ZwarteAdmin_Baza.search_fields
    resource_classes = [resources.Wydawnictwo_ZwarteResource]
    bibtex_resource_class = resources.Wydawnictwo_ZwarteBibTeXResource

    inlines = (
        Wydawnictwo_Zwarte_AutorInline,
        NagrodaInline,
        Wydawnictwo_Zwarte_Zewnetrzna_Baza_DanychInline,
        Grant_RekorduInline,
        Element_RepozytoriumInline,
        Element_RepozytoriumKoszInline,
        Wydawnictwo_Zwarte_TytulInline,
        Wydawnictwo_Zwarte_StreszczenieInline,
    )
    # Zakładki formularza (``grp_tabs``, django-grappelli) — patrz
    # ``helpers/zakladki.py``; użytkownik może je wyłączyć w profilu.
    grp_tabs = (
        (z.ZAKLADKA_OPIS, ("Wydawnictwo zwarte", z.SERIA, z.TYP, z.POZOSTALE)),
        (z.ZAKLADKA_AUTORZY, (Wydawnictwo_Zwarte_AutorInline, z.PRZED_PO_AUTORACH)),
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
                Wydawnictwo_Zwarte_Zewnetrzna_Baza_DanychInline,
            ),
        ),
        (
            z.ZAKLADKA_TYTULY,
            (Wydawnictwo_Zwarte_TytulInline, Wydawnictwo_Zwarte_StreszczenieInline),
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

    list_filter = Wydawnictwo_ZwarteAdmin_Baza.list_filter + [
        CalkowitaLiczbaAutorowFilter,
        "openaccess_tryb_dostepu",
        "openaccess_wersja_tekstu",
        "openaccess_licencja",
        "openaccess_czas_publikacji",
    ]

    list_select_related = {
        "__always__": ["typ_kbn", "charakter_formalny"],
        "wydawnictwo_nadrzedne": ["wydawnictwo_nadrzedne"],
        "wydawnictwo_nadrzedne_col": ["wydawnictwo_nadrzedne"],
        "wydawca": ["wydawca"],
        # Kolumna ``wydawnictwo`` (DOMYŚLNIE widoczna) to property modelu
        # ``get_wydawnictwo``, które sięga po ``self.wydawca.nazwa``. Bez
        # tego wpisu JOIN na wydawcę wchodził tylko przy jawnie włączonej
        # kolumnie ``wydawca`` — czyli praktycznie nigdy.
        "wydawnictwo": ["wydawca"],
    }

    autocomplete_fields = [
        "pbn_uid",
    ]

    fieldsets = (
        (
            "Wydawnictwo zwarte",
            {
                "fields": fieldsets.DWA_TYTULY
                + fieldsets.MODEL_ZE_SZCZEGOLAMI
                + (
                    "wydawnictwo_nadrzedne",
                    "wydawnictwo_nadrzedne_w_pbn",
                    "konferencja",
                    "calkowita_liczba_autorow",
                    "calkowita_liczba_redaktorow",
                    "oznaczenie_wydania",
                    "miejsce_i_rok",
                    "wydawca",
                    "wydawca_opis",
                )
                + fieldsets.MODEL_Z_ISBN
                + fieldsets.MODEL_Z_ROKIEM
            },
        ),
        fieldsets.SERIA_WYDAWNICZA_FIELDSET,
        fieldsets.IDENTYFIKATORY_WYDAWNICTWO_FIELDSET,
        fieldsets.ADRESY_WWW_FIELDSET,
        fieldsets.OPENACCESS_FIELDSET,
        fieldsets.MODEL_TYPOWANY_FIELDSET,
        fieldsets.MODEL_PUNKTOWANY_Z_LICZBA_CYTOWAN_FIELDSET,
        fieldsets.POZOSTALE_MODELE_WYDAWNICTWO_ZWARTE_FIELDSET,
        fieldsets.ADNOTACJE_Z_DATAMI_ORAZ_PBN_FIELDSET,
        fieldsets.MODEL_OPCJONALNIE_NIE_EKSPORTOWANY_DO_API_FIELDSET,
        fieldsets.MODEL_Z_POLAMI_EWALUACJI_PBN_FIELDSET,
        fieldsets.PRACA_WYBITNA_FIELDSET,
        fieldsets.PRZED_PO_LISCIE_AUTOROW_FIELDSET,
        fieldsets.MODEL_Z_OPLATA_ZA_PUBLIKACJE_FIELDSET,
    )

    def save_model(self, request, obj, form, change):
        poszukaj_duplikatu_pola_www_i_ewentualnie_zmien(request, obj)

        # Wyświetl ostrzeżenia z walidacji ISBN
        if hasattr(form, "_warnings") and form._warnings:
            for warning in form._warnings:
                messages.warning(request, warning)

        super().save_model(request, obj, form, change)
        if (
            obj.rok >= 2017
            and obj.rok <= 2020
            and obj.charakter_formalny.charakter_sloty is None
        ):
            messages.warning(
                request,
                format_html(
                    'Punkty dla dyscyplin dla "{}" nie będą liczone, gdyż jest '
                    "to ani książka, ani rozdział",
                    helpers.link_do_obiektu(obj),
                ),
            )
        else:
            helpers.pbn_api.gui.sprobuj_policzyc_sloty(request, obj)

        sprawdz_duplikaty_www_doi(request, obj)

    def lookup_allowed(self, lookup, value, request=None):
        if lookup in (
            "autorzy_set__dyscyplina_naukowa__isnull",
            "autorzy_set__data_oswiadczenia__isnull",
            "autorzy_set__autor__id__exact",
        ):
            return True
        return super().lookup_allowed(lookup, value, request)


admin.site.register(Wydawnictwo_Zwarte, Wydawnictwo_ZwarteAdmin)
