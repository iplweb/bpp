from dal import autocomplete
from django import forms
from django.contrib import admin
from django.contrib.admin.utils import unquote
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from reversion_compare.admin import CompareVersionAdmin

from bpp.admin.helpers.djangoql import BppDjangoQLSearchMixin
from bpp.admin.helpers.dynamic_columns import BppDynamicColumnsMixin
from ewaluacja_liczba_n.models import IloscUdzialowDlaAutoraZaRok
from pbn_api.models import Scientist

from ..models import (  # Publikacja_Habilitacyjna
    Autor,
    Autor_Absencja,
    Autor_Dyscyplina,
    Autor_Jednostka,
    Dyscyplina_Naukowa,
    Identyfikator_Autora,
    Jednostka,
    WybranaPublikacjaAutora,
)
from ..util.constrainty_inline import (
    ConstraintyInlineFormMixin,
    ConstraintyInlineFormSetMixin,
)
from ..util.edytor_biogramu import (
    PODPOWIEDZ_EDYTORA_BIOGRAMU,
    BiogramAdminField,
    BiogramFormMixin,
    TytulBiogramuInput,
)
from ..util.kadrowanie import ZdjecieAutoraField, ZdjecieAutoraFormMixin
from ..wersjonowanie import przelicz_aktualna_jednostke
from .actions import (
    pobierz_odpowiedniki_autorow_z_pbn_w_tle,
    pokaz_autorow_wszedzie,
    ukryj_autorow_wszedzie,
    ustaw_pokazuj_false,
    ustaw_pokazuj_true,
)
from .core import BaseBppAdminMixin
from .filters import (
    AutorZmarlFilter,
    JednostkaFilter,
    MaEmailFilter,
    MaSystemKadrowyIDFilter,
    MaWWWFilter,
    OrcidObecnyFilter,
    PBN_UID_IDObecnyFilter,
    PBNIDObecnyFilter,
    WydzialAutoraFilter,
)
from .helpers import WspolneListyWyboruFormSetMixin
from .helpers.autocomplete_zbiorczo import (
    AutocompleteZbiorczoFormSetMixin,
    ModelSelect2Zbiorczo,
)
from .helpers.fieldsets import ADNOTACJE_FIELDSET, ZapiszZAdnotacjaMixin
from .helpers.funkcja_kierownika import (
    BlokadaWlasnegoKierownikaFormSetMixin,
    ustaw_uzytkownika,
)
from .helpers.mixins import BppSoftDeleteAdminMixin
from .helpers.okresy_pracy import OkresyPracyFormSetMixin
from .helpers.site_filtered import SiteFilteredAdminMixin
from .helpers.wersje import HistoriaWersjiMixin
from .helpers.widgets import CHARMAP_SINGLE_LINE
from .helpers.wyszukiwanie import (
    WyszukiwaniePomijaPolaLiczboweMixin,
    WyszukiwanieTrygramoweMixin,
)
from .helpers.zdjecie import ZdjecieAutoraAdminInput
from .przypisz_do_jednostki import przypisz_do_jednostki
from .xlsx_export import resources
from .xlsx_export.mixins import EksportDanychMixin

# Proste tabele

# Autor_Dyscyplina


class IloscUdzialowDlaAutoraZaRokInline(admin.TabularInline):
    model = IloscUdzialowDlaAutoraZaRok
    extra = 1
    fields = [
        "rok",
        "dyscyplina_naukowa",
        "ilosc_udzialow",
        "ilosc_udzialow_monografie",
    ]
    readonly_fields = fields

    def has_delete_permission(self, request, obj=...):
        return False

    def has_add_permission(self, request, obj):
        return False

    def has_change_permission(self, request, obj=...):
        return False


class Autor_DyscyplinaInlineForm(forms.ModelForm):
    dyscyplina_naukowa = forms.ModelChoiceField(
        queryset=Dyscyplina_Naukowa.objects.all(),
        widget=ModelSelect2Zbiorczo(url="bpp:dyscyplina-autocomplete"),
    )

    subdyscyplina_naukowa = forms.ModelChoiceField(
        queryset=Dyscyplina_Naukowa.objects.all(),
        widget=ModelSelect2Zbiorczo(url="bpp:dyscyplina-autocomplete"),
        required=False,
    )

    class Meta:
        model = Autor_Dyscyplina
        fields = [
            "rok",
            "autor",
            "rodzaj_autora",
            "wymiar_etatu",
            "dyscyplina_naukowa",
            "procent_dyscypliny",
            "subdyscyplina_naukowa",
            "procent_subdyscypliny",
            "zatrudnienie_od",
            "zatrudnienie_do",
        ]

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        if kw.get("instance"):
            self.fields["rok"].disabled = True


class Autor_DyscyplinaInlineFormSet(
    AutocompleteZbiorczoFormSetMixin,
    WspolneListyWyboruFormSetMixin,
    BaseInlineFormSet,
):
    # Wiersz na każdy rok: dyscyplina i subdyscyplina jednym zapytaniem na
    # formset, lista rodzajów autora wspólna dla wierszy.
    pola_autocomplete_zbiorczo = ("dyscyplina_naukowa", "subdyscyplina_naukowa")
    pola_ze_wspolna_lista = ("rodzaj_autora",)


class Autor_DyscyplinaInline(admin.TabularInline):
    model = Autor_Dyscyplina
    form = Autor_DyscyplinaInlineForm
    formset = Autor_DyscyplinaInlineFormSet
    extra = 1
    fields = (
        "rok",
        "rodzaj_autora",
        "wymiar_etatu",
        "dyscyplina_naukowa",
        "procent_dyscypliny",
        "subdyscyplina_naukowa",
        "procent_subdyscypliny",
    )

    def get_queryset(self, request):
        # Nagłówek wiersza (``Autor_Dyscyplina.__str__``) czyta dyscyplinę
        # i subdyscyplinę — JOIN zamiast odczytów w każdym wierszu.
        return (
            super()
            .get_queryset(request)
            .select_related("dyscyplina_naukowa", "subdyscyplina_naukowa")
        )


class Autor_AbsencjaInline(admin.TabularInline):
    model = Autor_Absencja
    extra = 1
    fields = ("rok", "ile_dni")


# Autor_Jednostka


class Autor_JednostkaInlineForm(ConstraintyInlineFormMixin, forms.ModelForm):
    # Etykiety wybranych pozycji (``__str__``) czytają tytuł autora i uczelnię
    # jednostki — dołączamy je JOIN-em, zamiast czytać osobno w każdym
    # wierszu.
    autor = forms.ModelChoiceField(
        queryset=Autor.objects.select_related("tytul"),
        widget=ModelSelect2Zbiorczo(url="bpp:autor-autocomplete"),
    )

    jednostka = forms.ModelChoiceField(
        queryset=Jednostka.objects.select_related("uczelnia"),
        widget=ModelSelect2Zbiorczo(url="bpp:jednostka-autocomplete"),
    )

    class Meta:
        model = Autor_Jednostka
        fields = [
            "autor",
            "jednostka",
            "rozpoczal_prace",
            "zakonczyl_prace",
            "funkcja",
            "stanowisko",
            "podstawowe_miejsce_pracy",
            "grupa_pracownicza",
            "wymiar_etatu",
            "telefon",
        ]


class Autor_JednostkaInlineFormSet(
    BlokadaWlasnegoKierownikaFormSetMixin,
    OkresyPracyFormSetMixin,
    AutocompleteZbiorczoFormSetMixin,
    WspolneListyWyboruFormSetMixin,
    BaseInlineFormSet,
):
    """Pilnuje przyjaznie (na poziomie formularza, zanim cokolwiek trafi do
    bazy), zeby autor mial najwyzej jedno podstawowe miejsce pracy.

    Liczymy stan KONCOWY — tylko wiersze niezaznaczone do usuniecia. Dzieki
    temu legalne przelaczenie domyslnego miejsca (odznacz A, zaznacz B) daje
    dokladnie jeden True i przechodzi. Twardym backstopem (i obrona przed
    rownoleglymi zapisami) pozostaje DEFERRED constraint trigger w bazie."""

    def clean(self):
        super().clean()
        if any(self.errors):
            # Nie nadbudowuj komunikatu nad bledami pojedynczych formularzy.
            return

        ile_podstawowych = 0
        for form in self.forms:
            cleaned_data = getattr(form, "cleaned_data", None)
            if not cleaned_data or cleaned_data.get("DELETE"):
                continue
            if cleaned_data.get("podstawowe_miejsce_pracy") is True:
                ile_podstawowych += 1

        if ile_podstawowych > 1:
            raise ValidationError(
                "Autor może mieć tylko jedno podstawowe miejsce pracy, a "
                f"zaznaczono je dla {ile_podstawowych} powiązań. Ustaw 'Tak' "
                "tylko przy jednym powiązaniu (przy pozostałych 'Nie' lub puste)."
            )

    # Słowniki — ta sama lista w każdym wierszu zatrudnienia.
    pola_ze_wspolna_lista = (
        "funkcja",
        "stanowisko",
        "grupa_pracownicza",
        "wymiar_etatu",
    )

    # Wybrana jednostka (i autor, gdy pole nie jest kluczem formsetu):
    # jedno zapytanie na formset zamiast jednego na wiersz zatrudnienia.
    pola_autocomplete_zbiorczo = ("autor", "jednostka")


class Autor_JednostkaInline(admin.TabularInline):
    model = Autor_Jednostka
    form = Autor_JednostkaInlineForm
    formset = Autor_JednostkaInlineFormSet
    extra = 1

    def get_formset(self, request, obj=None, **kwargs):
        # Blokada funkcji „kierownik” we własnych zatrudnieniach potrzebuje
        # użytkownika (helpers/funkcja_kierownika.py).
        return ustaw_uzytkownika(super().get_formset(request, obj, **kwargs), request)

    def get_queryset(self, request):
        # FD#390: ten inline jest współdzielony przez AutorAdmin i
        # JednostkaAdmin. Poszerzony scope AutorAdmin (kiedykolwiek_zwiazani)
        # udostępnia stronę edycji WSPÓLNEGO autora personelowi innej uczelni;
        # bez zawężenia mógłby on skasować/zakończyć wpisy zatrudnienia CUDZEJ
        # uczelni (trigger przeliczyłby wtedy aktualna_jednostka i wyrzucił
        # autora z aktywnej kadry tamtej uczelni). Nie-superuser widzi i edytuje
        # tylko wpisy bieżącej uczelni. W JednostkaAdmin to no-op — jednostka
        # rodzica i tak należy do jego uczelni. Superuser — bez zawężenia.
        # ``select_related``: nagłówek wiersza (``Autor_Jednostka.__str__``)
        # czyta autora z tytułem, jednostkę i funkcję — bez JOIN-ów to
        # osobne odczyty w każdym wierszu.
        qs = (
            super()
            .get_queryset(request)
            .select_related("autor__tytul", "jednostka", "funkcja")
        )
        if request.user.is_superuser:
            return qs
        uczelnia = getattr(request, "_uczelnia", None)
        if uczelnia:
            return qs.filter(jednostka__uczelnia=uczelnia)
        return qs


# Autorzy


class AutorForm(
    ZdjecieAutoraFormMixin,
    BiogramFormMixin,
    forms.ModelForm,
):
    biogram = BiogramAdminField(
        help_text="Notka biograficzna pokazywana na podstronie autora. "
        + PODPOWIEDZ_EDYTORA_BIOGRAMU,
    )

    pbn_uid = forms.ModelChoiceField(
        label="Odpowiednik w PBN",
        required=False,
        queryset=Scientist.objects.all(),
        widget=autocomplete.ModelSelect2(
            url="bpp:scientist-autocomplete",
            attrs={"class": "bpp-autocomplete-wide"},
        ),
    )

    class Meta:
        model = Autor
        fields = [
            "pbn_id",
            "imiona",
            "nazwisko",
            "tytul",
            "stopien_sluzbowy",
            "pseudonim",
            "aktualna_funkcja",
            "pokazuj_na_stronie_jednostki",
            "pokazuj_w_rankingu",
            "pokazuj_w_wyszukiwaniu",
            "pokazuj_w_indeksie",
            "pokazuj_w_api",
            "pokazuj_strone_autora",
            "email",
            "www",
            "telefon",
            "plec",
            "urodzony",
            "zmarl",
            "zdjecie",
            "biogram_tytul",
            "biogram",
            "poprzednie_nazwiska",
            "pokazuj_poprzednie_nazwiska",
            "orcid",
            "orcid_w_pbn",
            "expertus_id",
            "system_kadrowy_id",
            "polon_id",
            "pbn_uid",
            "adnotacje",
        ]
        field_classes = {"zdjecie": ZdjecieAutoraField}
        widgets = {
            "imiona": CHARMAP_SINGLE_LINE,
            "nazwisko": CHARMAP_SINGLE_LINE,
            "zdjecie": ZdjecieAutoraAdminInput,
            "biogram_tytul": TytulBiogramuInput(attrs={"class": "vTextField"}),
        }


#: Modele publikacji (źródła ``Rekord``), które można wskazać jako wybraną
#: publikację autora.
MODELE_WYBRANYCH_PUBLIKACJI = [
    "wydawnictwo_ciagle",
    "wydawnictwo_zwarte",
    "praca_doktorska",
    "praca_habilitacyjna",
    "patent",
]


class WybranaPublikacjaAutoraFormSet(BaseInlineFormSet):
    """Każdy wiersz musi wskazywać pracę z dorobku edytowanego autora
    (ta sama reguła co w self-service pickerze)."""

    def clean(self):
        super().clean()
        from bpp.models import Rekord

        for form in self.forms:
            if not hasattr(form, "cleaned_data") or not form.cleaned_data:
                continue
            if self.can_delete and self._should_delete_form(form):
                continue
            ct = form.cleaned_data.get("content_type")
            object_id = form.cleaned_data.get("object_id")
            if ct is None or object_id is None:
                continue
            nalezy = (
                self.instance.pk is not None
                and Rekord.objects.prace_autora(self.instance)
                .filter(pk=[ct.pk, object_id])
                .exists()
            )
            if not nalezy:
                form.add_error(
                    "object_id",
                    "Wskazana publikacja nie należy do dorobku tego autora.",
                )


class WybranaPublikacjaAutoraInline(admin.TabularInline):
    # Relacja do Autora to zwykły FK `autor`; content_type+object_id wskazują
    # polimorficzną publikację (GenericForeignKey). W Fazie 1 edycja ręczna;
    # przyjazny picker dostarcza self-service edytor z Fazy 2.
    model = WybranaPublikacjaAutora
    formset = WybranaPublikacjaAutoraFormSet
    fk_name = "autor"
    extra = 0
    fields = ["content_type", "object_id", "kolejnosc"]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "content_type":
            from django.contrib.contenttypes.models import ContentType

            kwargs["queryset"] = ContentType.objects.filter(
                app_label="bpp", model__in=MODELE_WYBRANYCH_PUBLIKACJI
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class Identyfikator_AutoraForm(ConstraintyInlineFormMixin, forms.ModelForm):
    pass


class Identyfikator_AutoraFormSet(ConstraintyInlineFormSetMixin, BaseInlineFormSet):
    pass


class Identyfikator_AutoraInline(admin.TabularInline):
    """Identyfikatory w serwisach ze słownika „Typy identyfikatorów autorów”
    (FD#708). Wklejony adres profilu skraca do identyfikatora model."""

    model = Identyfikator_Autora
    form = Identyfikator_AutoraForm
    formset = Identyfikator_AutoraFormSet
    fk_name = "autor"
    extra = 0
    fields = ["typ", "wartosc"]
    verbose_name = "profil w innym serwisie"
    verbose_name_plural = (
        "Profile w innych serwisach (listę serwisów ustawia się w „Typy "
        "identyfikatorów autorów”)"
    )


class AutorAdmin(
    SiteFilteredAdminMixin,
    BppDjangoQLSearchMixin,
    WyszukiwaniePomijaPolaLiczboweMixin,
    WyszukiwanieTrygramoweMixin,
    ZapiszZAdnotacjaMixin,
    EksportDanychMixin,
    BaseBppAdminMixin,
    BppDynamicColumnsMixin,
    # Soft-delete: OSTATNI mixin z własnym ``get_queryset`` (nie woła
    # ``super()``) — patrz docstring BppSoftDeleteAdminMixin. Stoi przed
    # ``HistoriaWersjiMixin``, który zgodnie ze swoim docstringiem musi być
    # tuż przed ``VersionAdmin`` (żaden z nich nie nadpisuje get_queryset).
    BppSoftDeleteAdminMixin,
    HistoriaWersjiMixin,
    CompareVersionAdmin,
):
    uczelnia_field_path = "aktualna_jednostka__uczelnia"

    def save_model(self, request, obj, form, change):
        # ``Autor.save()`` scala przylegające okresy pracy. Tu robimy to
        # dopiero w ``save_related``, na stanie PO zapisie „Powiązań
        # autor-jednostka”: scalanie przed formsetem kasowało wiersz, który
        # formset potem zapisywał (500 albo zgubiony okres; GlitchTip BPP-57).
        obj._odloz_defragmentacje = True
        try:
            super().save_model(request, obj, form, change)
        finally:
            obj._odloz_defragmentacje = False

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Jednostek, w których użytkownik właśnie zmieniał okresy, nie
        # scalamy — np. celowo zamknięty okres i nowy od następnego dnia
        # (inna funkcja) zniknąłby zaraz po zapisie. Resztę jak dotąd.
        edytowane = set()
        for formset in formsets:
            if formset.model is not Autor_Jednostka:
                continue
            for obj in (
                list(formset.new_objects)
                + list(formset.deleted_objects)
                + [obj for obj, _pola in formset.changed_objects]
            ):
                edytowane.add(obj.jednostka_id)
            for f in formset.initial_forms:
                if f.has_changed() and "jednostka" in f.changed_data:
                    edytowane.add(f.initial.get("jednostka"))
        autor = form.instance
        for jednostka in autor.jednostki.exclude(pk__in=edytowane):
            autor.defragmentuj_jednostke(jednostka)

    def filter_queryset_for_uczelnia(self, qs, uczelnia):
        # FD#390: autor jest edytowalny w panelu uczelni, jeśli był z nią
        # związany KIEDYKOLWIEK (obecnie LUB historycznie) — nie tylko gdy
        # jego aktualna_jednostka należy akurat do tej uczelni. W multi-homed
        # jeden autor (wspólna baza) bywa aktualnie „przypisany" do innej
        # uczelni, a historycznie należał też do tej; personel „wprowadzanie
        # danych" tej uczelni musi go móc otworzyć (wcześniej: 404).
        return qs.kiedykolwiek_zwiazani(uczelnia)

    def has_delete_permission(self, request, obj=None):
        # FD#390: EDYCJA wspólnego autora jest dozwolona z każdej uczelni,
        # w której bywał (poszerzony queryset wyżej) — ale USUWANIE zawężamy
        # do własnej uczelni. Skasowanie rekordu autora, którego aktualną
        # jednostką jest INNA uczelnia (jest tam aktywnym pracownikiem),
        # byłoby zniszczeniem cudzych danych przez wspólną bazę. Superuser
        # bez zmian; autor bez aktualnej jednostki (niczyj) — decyduje super().
        if obj is not None and not request.user.is_superuser:
            uczelnia = getattr(request, "_uczelnia", None)
            if (
                uczelnia
                and obj.aktualna_jednostka_id
                and obj.aktualna_jednostka.uczelnia_id != uczelnia.pk
            ):
                return False
        return super().has_delete_permission(request, obj)

    djangoql_completion_enabled_by_default = False
    djangoql_completion = True

    max_allowed_export_items = 5000

    form = AutorForm
    autocomplete_fields = ["pbn_uid"]
    resource_classes = [resources.AutorResource]
    actions = [
        ustaw_pokazuj_true,
        ustaw_pokazuj_false,
        pokaz_autorow_wszedzie,
        ukryj_autorow_wszedzie,
        przypisz_do_jednostki,
        pobierz_odpowiedniki_autorow_z_pbn_w_tle,
    ]

    list_display_always = ["nazwisko", "imiona"]

    list_display_default = [
        "tytul",
        "pseudonim",
        "poprzednie_nazwiska",
        "email",
        "pbn_id",
        "orcid",
        "pbn_uid_id",
    ]

    list_display_allowed = [
        "id",
        "ostatnio_zmieniony",
        "adnotacje",
        "aktualna_jednostka",
        "aktualna_funkcja",
        "pokazuj_na_stronie_jednostki",
        "pokazuj_w_rankingu",
        "pokazuj_w_wyszukiwaniu",
        "pokazuj_w_indeksie",
        "pokazuj_w_api",
        "pokazuj_strone_autora",
        "www",
        "telefon",
        "plec",
        "urodzony",
        "zmarl",
        "pokazuj_poprzednie_nazwiska",
        "orcid_w_pbn",
        "system_kadrowy_id",
    ]

    list_select_related = {
        "tytul": [
            "tytul",
        ],
        "aktualna_jednostka": [
            "aktualna_jednostka",
            "aktualna_jednostka__wydzial",
            # ``Jednostka.__str__`` czyta ``self.uczelnia.uzywaj_wydzialow``,
            # żeby zdecydować, czy dokleić wydział do nazwy — więc bez tego
            # JOIN-a wychodzi jeden SELECT na KAŻDY wiersz changelisty
            # (zmierzone: 50 zapytań po ``bpp_uczelnia`` na stronie 50
            # autorów). Z produkcyjnymi regułami CACHEOPS ``bpp.uczelnia``
            # jest cache'owana, więc licznik zapytań SQL tego NIE pokazuje:
            # koszt zamienia się w 50 round-tripów do Redisa i widać go
            # dopiero na zegarze.
            "aktualna_jednostka__uczelnia",
        ],
        "aktualna_funkcja": ["aktualna_funkcja"],
    }

    fields = None
    inlines = [
        Autor_JednostkaInline,
        Autor_DyscyplinaInline,
        Autor_AbsencjaInline,
        IloscUdzialowDlaAutoraZaRokInline,
        WybranaPublikacjaAutoraInline,
        Identyfikator_AutoraInline,
    ]
    list_filter = [
        JednostkaFilter,
        WydzialAutoraFilter,
        "tytul",
        PBNIDObecnyFilter,
        OrcidObecnyFilter,
        PBN_UID_IDObecnyFilter,
        "plec",
        AutorZmarlFilter,
        "pokazuj_strone_autora",
        "pokazuj_w_wyszukiwaniu",
        "pokazuj_w_indeksie",
        "pokazuj_na_stronie_jednostki",
        "pokazuj_w_rankingu",
        "pokazuj_w_api",
        MaEmailFilter,
        MaWWWFilter,
        MaSystemKadrowyIDFilter,
    ]
    search_fields = [
        "imiona",
        "nazwisko",
        "pseudonim",
        "poprzednie_nazwiska",
        "email",
        "www",
        "telefon",
        "id",
        "pbn_id",
        "system_kadrowy_id",
        "orcid",
        "aktualna_jednostka__nazwa",
    ]
    readonly_fields = ["ostatnio_zmieniony", "aktualna_jednostka"]

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "imiona",
                    "nazwisko",
                    "tytul",
                    "stopien_sluzbowy",
                    "pseudonim",
                    "pokazuj_siec_powiazan",
                    "email",
                    "www",
                    "telefon",
                    "orcid",
                    "orcid_w_pbn",
                    "pbn_id",
                    "pbn_uid",
                    "system_kadrowy_id",
                    "polon_id",
                    "aktualna_jednostka",
                )
            },
        ),
        (
            "Widoczność",
            {
                "description": "Schowanie strony autora wymaga wcześniejszego "
                "wyłączenia pokazywania w wyszukiwaniu i w indeksie.",
                "fields": (
                    "pokazuj_strone_autora",
                    "pokazuj_w_wyszukiwaniu",
                    "pokazuj_w_indeksie",
                    "pokazuj_na_stronie_jednostki",
                    "pokazuj_w_rankingu",
                    "pokazuj_w_api",
                ),
            },
        ),
        (
            "Biografia",
            {
                "classes": ("grp-collapse grp-closed",),
                "fields": (
                    "urodzony",
                    "zmarl",
                    "poprzednie_nazwiska",
                    "pokazuj_poprzednie_nazwiska",
                ),
            },
        ),
        (
            "Profil na podstronie autora",
            {
                "classes": ("grp-collapse grp-closed",),
                "fields": (
                    "zdjecie",
                    "biogram_tytul",
                    "biogram",
                ),
            },
        ),
        ADNOTACJE_FIELDSET,
    )

    def get_changeform_initial_data(self, request):
        """Get initial data for the main form and prepare inline data."""
        initial_data = super().get_changeform_initial_data(request)

        # Store inline initial data in request for later use in get_formset_kwargs
        inline_initial_data = self._prepare_inline_initial_data(request, initial_data)
        if inline_initial_data:
            if not hasattr(request, "_autor_inline_initial_data"):
                request._autor_inline_initial_data = {}
            request._autor_inline_initial_data.update(inline_initial_data)

        return initial_data

    def _prepare_inline_initial_data(self, request, main_initial_data):
        """
        Prepare initial data for inlines based on URL parameters or main form data.

        Handles the Django formset parameter format used by the "Utwórz w BPP" button
        from the scientist admin, such as:
        autor_dyscyplina_set-0-rok=2025
        autor_dyscyplina_set-0-dyscyplina_naukowa=55
        autor_dyscyplina_set-0-procent_dyscypliny=100.0
        autor_jednostka_set-0-jednostka=123

        Returns a dictionary with keys as inline prefixes and values as lists of
        initial data dictionaries for each inline form.
        """
        inline_data = {}

        # Parse Django formset parameters from GET request
        inline_data.update(self._parse_formset_parameters(request.GET))

        # Also support simple parameter format for backwards compatibility
        inline_data.update(self._parse_simple_parameters(request.GET))

        return inline_data

    def _parse_formset_parameters(self, get_params):
        """
        Parse Django formset parameters from GET request.

        Handles parameters like:
        autor_dyscyplina_set-0-rok=2025
        autor_dyscyplina_set-0-dyscyplina_naukowa=55
        autor_dyscyplina_set-0-procent_dyscypliny=100.0
        autor_jednostka_set-0-jednostka=123
        autor_jednostka_set-0-rozpoczal_prace=2024-01-01
        """
        import re
        from collections import defaultdict

        inline_data = defaultdict(list)
        formset_data = defaultdict(lambda: defaultdict(dict))

        # Pattern to match formset parameters: prefix-index-field
        formset_pattern = re.compile(r"^(autor_\w+_set)-(\d+)-(\w+)$")

        for key, value in get_params.items():
            match = formset_pattern.match(key)
            if match:
                prefix, index, field = match.groups()
                index = int(index)

                # Convert values to appropriate types
                converted_value = self._convert_formset_value(field, value)
                if converted_value is not None:
                    formset_data[prefix][index][field] = converted_value

        # Convert to the expected format: list of dictionaries
        for prefix, indexed_data in formset_data.items():
            # Sort by index and create list
            sorted_indices = sorted(indexed_data.keys())
            inline_data[prefix] = [indexed_data[i] for i in sorted_indices]

        return dict(inline_data)

    def _convert_formset_value(self, field_name, value):
        """Convert formset field values to appropriate Python types."""
        if not value:
            return None

        try:
            # Handle numeric fields
            if field_name in [
                "dyscyplina_naukowa",
                "subdyscyplina_naukowa",
                "jednostka",
                "rok",
                "tytul",
            ]:
                return int(value)
            elif field_name in [
                "procent_dyscypliny",
                "procent_subdyscypliny",
                "wymiar_etatu",
            ]:
                return float(value)
            elif field_name in ["rozpoczal_prace", "zakonczyl_prace"]:
                # Handle date fields
                from datetime import datetime

                return datetime.strptime(value, "%Y-%m-%d").date()
            else:
                # Return as string for other fields
                return value
        except (ValueError, TypeError):
            # If conversion fails, return the original value
            return value

    def _parse_simple_parameters(self, get_params):
        """
        Parse simple parameter format for backwards compatibility.

        Handles parameters like:
        jednostka=123
        dyscyplina_naukowa=456&rok=2024
        """
        inline_data = {}

        # Check for jednostka parameter
        jednostka_id = get_params.get("jednostka")
        if jednostka_id:
            try:
                inline_data["autor_jednostka_set"] = [{"jednostka": int(jednostka_id)}]
            except (ValueError, TypeError):
                pass

        # Check for dyscyplina parameter
        dyscyplina_id = get_params.get("dyscyplina_naukowa")
        rok = get_params.get("rok")
        if dyscyplina_id:
            try:
                dyscyplina_data = {"dyscyplina_naukowa": int(dyscyplina_id)}
                if rok:
                    try:
                        dyscyplina_data["rok"] = int(rok)
                    except (ValueError, TypeError):
                        pass
                inline_data["autor_dyscyplina_set"] = [dyscyplina_data]
            except (ValueError, TypeError):
                pass

        return inline_data

    def get_formset_kwargs(self, request, obj, inline, prefix):
        """Override to provide initial data for inlines."""
        kwargs = super().get_formset_kwargs(request, obj, inline, prefix)

        # Only set initial data for new objects (when obj.pk is None)
        if obj.pk is None and hasattr(request, "_autor_inline_initial_data"):
            inline_initial_data = request._autor_inline_initial_data.get(prefix, [])
            if inline_initial_data:
                kwargs["initial"] = inline_initial_data

        return kwargs

    def revision_view(self, request, object_id, version_id, extra_context=None):
        response = super().revision_view(request, object_id, version_id, extra_context)
        if request.method == "POST" and response.status_code == 302:
            # Wersja niesie historyczną aktualną jednostkę — przelicz ją
            # z bieżących wpisów zatrudnienia (te nie są przywracane).
            przelicz_aktualna_jednostke(unquote(object_id))
        return response

    def get_actions(self, request):
        """Override to customize action descriptions."""
        actions = super().get_actions(request)
        if "delete_selected" in actions:
            actions["delete_selected"][0].short_description = "Usuń wybranych autorów"
        return actions


admin.site.register(Autor, AutorAdmin)
