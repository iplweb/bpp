import json
import time

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import (
    ImproperlyConfigured,
    PermissionDenied,
    ValidationError,
)
from django.http import Http404, HttpResponseNotAllowed, HttpResponseRedirect
from django.urls import path, reverse
from django.utils.html import format_html, format_html_join
from reversion_compare.admin import CompareVersionAdmin

from ai_search.admin_inlines import UstawieniaAIInline
from dspace_api.admin_inlines import Mapowanie_Pola_DSpaceInline
from ewaluacja_liczba_n.models import LiczbaNDlaUczelni
from pbn_api.exceptions import PraceSerwisoweException
from polon_api.admin_inlines import PolonInstytucjaInline

from ..liczniki_strony_glownej import LICZNIKI_CHOICES
from ..linki_zewnetrzne import waliduj_kolejnosc
from ..models import MOTYW_WLASNY, MotywWlasny, Uczelnia, Ukryj_Status_Korekty
from ..profil_autora import waliduj_uklad
from ..util.logo_pasek import WARIANTY, waliduj_kadr_dla_pliku
from ..util.ssrf import waliduj_url_integracji

# Uczelnia
from .core import BaseBppAdminMixin, RestrictDeletionToAdministracjaGroupMixin
from .helpers.constance_field_mixin import ConstanceUczelniaFieldsMixin
from .helpers.fieldsets import ADNOTACJE_FIELDSET
from .helpers.mixins import BppSoftDeleteAdminMixin, ZapiszZAdnotacjaMixin
from .helpers.ror_field import czysc_ror
from .helpers.site_filtered import SiteFilteredAdminMixin
from .helpers.wersja_angielska import WersjaAngielskaAdminMixin
from .helpers.wersje import HistoriaWersjiMixin
from .widgets.grafika_w_tle import GrafikaWTleWidget
from .widgets.kadr_logo import KadrLogoWidget
from .widgets.kolejnosc_identyfikatorow import (
    KolejnoscIdentyfikatorowWidget,
    kolejnosc_do_zapisu,
)
from .widgets.kolejnosc_linkow import KolejnoscLinkowWidget
from .widgets.podglad_znaczka import SelectZPodglademZnaczka
from .widgets.uklad_profilu import EdytorUkladuWidget


class LiczbaNDlaUczelniInline(admin.TabularInline):
    model = LiczbaNDlaUczelni
    extra = 0

    def has_add_permission(self, request, obj):
        return False

    def has_delete_permission(self, request, obj=...):
        return False

    def has_change_permission(self, request, obj=...):
        return False

    class Meta:
        fields = ["dyscyplina_naukowa", "liczba_n"]


def inline_liczby_n_dla_okresu(okres):
    """Inline liczb N uczelni z jednego okresu ewaluacji — osobna grupa na
    okres."""

    class LiczbaNDlaOkresuInline(LiczbaNDlaUczelniInline):
        verbose_name_plural = f"Liczby N dla uczelni — okres ewaluacji {okres}"
        exclude = ["okres"]

        def get_queryset(self, request):
            return super().get_queryset(request).filter(okres=okres)

    return LiczbaNDlaOkresuInline


class Ukryj_Status_KorektyInline(admin.StackedInline):
    model = Ukryj_Status_Korekty
    fields = [
        "status_korekty",
        "multiwyszukiwarka",
        "podglad",
        "raporty",
        "rankingi",
        "sloty",
        "api",
        "cerif",
    ]
    extra = 0


#: Klasy grappelli zwijające grupę. Formularz uczelni porządkują zakładki,
#: więc grupy w nich są zawsze rozwinięte — zwinięta sekcja w zakładce to
#: tylko dodatkowe kliknięcie (i łatwo jej nie zauważyć).
KLASY_ZWIJANIA = frozenset(
    ("grp-collapse", "grp-open", "grp-closed", "grp-never-open-automatically")
)


def bez_zwijania(klasy):
    """Klasy grupy bez tych, które robią z niej zwijaną sekcję."""
    return tuple(
        k for klasa in klasy or () for k in klasa.split() if k not in KLASY_ZWIJANIA
    )


#: Pola, których zmiana uzasadnia próbne połączenie z PBN przy zapisie.
POLA_POLACZENIA_PBN = (
    "pbn_integracja",
    "pbn_api_root",
    "pbn_app_name",
    "pbn_app_token",
    "pbn_api_user_id",
)


#: Pola, których zmiana oznacza nowe połączenie z DSpace — wtedy przy
#: zapisie logujemy się i pobieramy rejestr pól metadanych.
POLA_POLACZENIA_DSPACE = (
    "dspace_api_endpoint",
    "dspace_api_username",
    "dspace_api_password",
    "dspace_adres_ip",
)


#: Fieldsety z konfiguracją integracji (adresy API, poświadczenia) —
#: widoczne i edytowalne wyłącznie dla superużytkownika.
FIELDSETY_INTEGRACJI = (
    "PBN API",
    "Scopus",
    "Clarivate Analytics API",
    "ORCID",
    "Repozytorium DSpace (eksport i linki)",
)

#: Sekrety integracji — w formularzu write-only (wartość nie jest
#: renderowana; puste pole przy zapisie zachowuje dotychczasową wartość).
POLA_SEKRETOW = (
    "pbn_app_token",
    "clarivate_password",
    "orcid_client_secret",
    "dspace_api_password",
)


class UczelniaAdminForm(forms.ModelForm):
    # `theme_name` to na poziomie modelu zwykły CharField (bez `choices`),
    # więc deklarujemy je tu jako ChoiceField, a listę motywów pobieramy z
    # settings.BPP_THEMES — jedynego źródła prawdy. Dzięki temu dorzucenie
    # motywu w settings od razu pojawia się w dropdownie, bez migracji.
    theme_name = forms.ChoiceField(label="Motyw kolorystyczny")

    class Meta:
        model = Uczelnia
        # Tylko pola, które tu nadpisujemy — admin i tak regeneruje pełną
        # listę pól z fieldsets przez modelform_factory, ten Meta.fields jest
        # wtedy przesłaniany. Wystarcza do samodzielnego instancjonowania formy.
        fields = [
            "theme_name",
            "uklad_profilu_autora",
            "kolejnosc_linkow_zewnetrznych",
            "kolejnosc_identyfikatorow_autora",
        ]
        widgets = {
            "uklad_profilu_autora": EdytorUkladuWidget,
            "kolejnosc_linkow_zewnetrznych": KolejnoscLinkowWidget,
            "kolejnosc_identyfikatorow_autora": KolejnoscIdentyfikatorowWidget,
            # Pod listą obrazek wybranego wyglądu znaczka (zrzut widżetu).
            "altmetric_typ_znaczka": SelectZPodglademZnaczka("altmetric"),
            "plumx_wyglad": SelectZPodglademZnaczka("plumx"),
            # FD#706: lista uczelni jest krótka — checkboxy zamiast listy
            # wielokrotnego wyboru z Ctrl+klik.
            "indeks_autorow_uczelnie": forms.CheckboxSelectMultiple,
            "indeks_autorow_obce_uczelnie": forms.CheckboxSelectMultiple,
            # FD#746: kadr logo na pasku menu z edytorem i podglądem.
            "logo_kadr": KadrLogoWidget,
            "logo_ciemne_kadr": KadrLogoWidget("ciemne"),
            # FD#746: podgląd grafiki w tle na makiecie strony.
            "tlo_obraz": GrafikaWTleWidget,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for pole in ("logo_kadr", "logo_ciemne_kadr", "tlo_obraz"):
            if pole in self.fields:
                # Osobna kopia widgetu na formularz — adresy plików tej uczelni.
                self.fields[pole].widget.uczelnia = self.instance
        motywy = list(settings.BPP_THEMES)
        self.fields["theme_name"].help_text = format_html(
            'Własne kolory, czcionkę i styl przycisków ustawisz w <a href="{}">'
            "konfiguratorze wyglądu</a> (z podglądem stron).",
            reverse("bpp:konfigurator_wygladu"),
        )
        # Motyw z konfiguratora wyglądu — do wyboru, gdy uczelnia go zapisała.
        if (
            self.instance.pk
            and MotywWlasny.objects.filter(uczelnia=self.instance)
            .exclude(css="")
            .exists()
        ):
            motywy.append((MOTYW_WLASNY, "Własny (z konfiguratora wyglądu)"))
        self.fields["theme_name"].choices = motywy

        # FD#635: ArrayField domyślnie daje pole tekstowe z przecinkami —
        # checkboxy są czytelniejsze, a lista liczników jest krótka.
        if "liczniki_strony_glownej" in self.fields:
            pole_modelu = Uczelnia._meta.get_field("liczniki_strony_glownej")
            self.fields["liczniki_strony_glownej"] = forms.MultipleChoiceField(
                label=pole_modelu.verbose_name.capitalize(),
                help_text=pole_modelu.help_text,
                choices=LICZNIKI_CHOICES,
                widget=forms.CheckboxSelectMultiple,
                required=False,
            )

        # Multi-hosted: ``site`` jest na poziomie DB NOT NULL (migracja 0417),
        # ale to admin musi je wskazać JAWNIE — to Site wiąże uczelnię z
        # domeną (host → Site → Uczelnia), nie ma „uczelni domyślnej". Damy
        # komunikat dziedzinowy zamiast generycznego „To pole jest wymagane.".
        if "site" in self.fields:
            self.fields["site"].required = True
            self.fields["site"].error_messages["required"] = (
                "Wskaż stronę (domenę / obiekt Site) dla tej uczelni. W trybie "
                "multi-hosted to powiązanie z domeną wiąże uczelnię z jej "
                "adresem — nie istnieje „uczelnia domyślna”."
            )

        for pole in POLA_SEKRETOW:
            if pole in self.fields:
                self.fields[pole].widget = forms.PasswordInput(
                    render_value=False, attrs={"autocomplete": "new-password"}
                )
                self.fields[pole].required = False
                # Pusty submit = „bez zmian" — nie raportuj zmiany w historii.
                self.fields[pole].has_changed = lambda initial, data: bool(data)
                if self.instance.pk and getattr(self.instance, pole):
                    self.fields[pole].help_text = (
                        "Wartość jest zapisana i nie jest wyświetlana. "
                        "Pozostaw puste, aby jej nie zmieniać."
                    )

    def _zachowaj_sekret(self, pole):
        wartosc = self.cleaned_data.get(pole)
        if not wartosc and self.instance.pk:
            return getattr(self.instance, pole)
        return wartosc

    def clean_pbn_app_token(self):
        return self._zachowaj_sekret("pbn_app_token")

    def clean_clarivate_password(self):
        return self._zachowaj_sekret("clarivate_password")

    def clean_orcid_client_secret(self):
        return self._zachowaj_sekret("orcid_client_secret")

    def clean_dspace_api_password(self):
        return self._zachowaj_sekret("dspace_api_password")

    def _waliduj_adres(self, pole):
        wartosc = self.cleaned_data.get(pole)
        if wartosc and pole in self.changed_data:
            waliduj_url_integracji(wartosc)
        return wartosc

    def clean_pbn_api_root(self):
        return self._waliduj_adres("pbn_api_root")

    def clean_dspace_api_endpoint(self):
        return self._waliduj_adres("dspace_api_endpoint")

    def clean_uklad_profilu_autora(self):
        """Sanityzuj zserializowaną wartość edytora do poprawnej listy.

        Widget posta JSON-string (lub listę gdy JS nie wystartował);
        ``waliduj_uklad`` zrzuca nieznane/zduplikowane klucze i koryguje
        widoczność/limit. Puste = ``None`` (``rozwiaz_uklad`` to toleruje).
        """
        wartosc = self.cleaned_data.get("uklad_profilu_autora")
        if not wartosc:
            return None
        if isinstance(wartosc, str):
            try:
                wartosc = json.loads(wartosc)
            except (ValueError, TypeError):
                return None
        return waliduj_uklad(wartosc)

    def clean_kolejnosc_linkow_zewnetrznych(self):
        """FD#707: sanityzuj zserializowaną kolejność linków zewnętrznych.

        Nieznane i zduplikowane klucze odpadają; pusto = ``None`` (kolejność
        domyślna)."""
        wartosc = self.cleaned_data.get("kolejnosc_linkow_zewnetrznych")
        if isinstance(wartosc, str):
            try:
                wartosc = json.loads(wartosc)
            except (ValueError, TypeError):
                return None
        return waliduj_kolejnosc(wartosc) or None

    def clean_kolejnosc_identyfikatorow_autora(self):
        """FD#708: kolejność i widoczność typów identyfikatorów; ustawienie
        równe słownikowi (ta sama kolejność, wszystko widoczne) = ``None``
        (uczelnia idzie za słownikiem)."""
        return kolejnosc_do_zapisu(
            self.cleaned_data.get("kolejnosc_identyfikatorow_autora")
        )

    def clean_ror_id(self):
        return czysc_ror(self.cleaned_data.get("ror_id"))

    def _zrodlo_logo_paska(self, wariant):
        """Plik logo na pasek po zapisie: nowy albo zapisany (``logo_svg``,
        a bez niego ``logo_www``; ``logo_ciemne``). ``False`` = „Wyczyść”."""
        for pole in WARIANTY[wariant].zrodla:
            if pole not in self.cleaned_data:
                plik = getattr(self.instance, pole)
            else:
                plik = self.cleaned_data[pole]
            if plik:
                return plik
        return None

    def clean(self):
        cleaned_data = super().clean()
        for wariant, w in WARIANTY.items():
            kadr = cleaned_data.get(w.kadr)
            if kadr and w.kadr not in self.errors:
                try:
                    waliduj_kadr_dla_pliku(self._zrodlo_logo_paska(wariant), kadr)
                except ValidationError as e:
                    self.add_error(w.kadr, e)
        return cleaned_data


class UczelniaAdmin(
    WersjaAngielskaAdminMixin,
    SiteFilteredAdminMixin,
    ConstanceUczelniaFieldsMixin,
    RestrictDeletionToAdministracjaGroupMixin,
    ZapiszZAdnotacjaMixin,
    BaseBppAdminMixin,
    BppSoftDeleteAdminMixin,
    HistoriaWersjiMixin,
    CompareVersionAdmin,
):
    form = UczelniaAdminForm
    list_display = ["nazwa", "nazwa_dopelniacz_field", "skrot", "pbn_uid"]

    def get_queryset(self, request):
        qs = super(SiteFilteredAdminMixin, self).get_queryset(request)
        if request.user.is_superuser:
            return qs
        uczelnia = getattr(request, "_uczelnia", None)
        if uczelnia:
            return qs.filter(pk=uczelnia.pk)
        return qs

    autocomplete_fields = ["pbn_uid", "obca_jednostka"]

    class Media:
        # Kolorowanie składni DjangoQL w tabelce reguł kolekcji DSpace.
        css = {
            "all": (
                "djangoql/css/highlight.css",
                "dspace_api/reguly_kolekcji.css",
            )
        }
        js = ("djangoql/js/highlight.js", "dspace_api/podswietl_zapytania.js")

    readonly_fields = ZapiszZAdnotacjaMixin.readonly_fields + (
        "rejestr_pol_dspace_stan",
        "reguly_kolekcji_dspace_lista",
        "odpowiedniki_dspace_link",
    )
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "nazwa",
                    "nazwa_dopelniacz_field",
                    "skrot",
                    "site",
                    "theme_name",
                    "pbn_uid",
                    "pbn_id",
                    "favicon_ico",
                    "tytul_strony_glownej",
                    "komunikat_strony_glownej",
                    "obca_jednostka",
                )
            },
        ),
        (
            "Opcje edycji",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "zakladki_w_formularzach_edycji",
                    "domyslnie_afiliuje",
                    "nowy_autor_z_formularza_pokazuj",
                    "pokazuj_ukryty_jezyk_po_uzyciu",
                ),
            },
        ),
        (
            "PBN API",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "pbn_integracja",
                    "pbn_aktualizuj_na_biezaco",
                    "pbn_api_root",
                    "pbn_app_name",
                    "pbn_app_token",
                    "pbn_api_user",
                    "pbn_kasuj_dyscypliny_selektywnie",
                    "pbn_api_nie_wysylaj_prac_bez_pk",
                    "pbn_api_afiliacja_zawsze_na_uczelnie",
                    "pbn_wysylaj_bez_oswiadczen",
                    "pbn_wysylaj_bez_identyfikatora_autora",
                ),
            },
        ),
        (
            "REST API (/api/v1/)",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "api_v1_wlaczone",
                    "api_v1_tylko_zalogowani",
                    "api_v1_dane_bibliograficzne",
                    "api_v1_wyszukiwanie",
                    "api_v1_kafelki",
                    "api_v1_narzedzia_redaktorskie",
                    "api_v1_redakcja",
                ),
            },
        ),
        # Osobny fieldset, mimo że MCP czyta dane przez REST API. Wrzucony do
        # sekcji „REST API" sugerowałby, że `mcp_wlaczone` jest jednym
        # z przełączników API — a to niezależny wyłącznik: gasi /mcp, nie
        # ruszając /api/v1/ ani jego integracji.
        (
            "Serwer MCP dla asystentów AI (/mcp)",
            {
                "classes": ("grp-collapse grp-open",),
                "description": (
                    "Warunek konieczny: serwis musi mieć prawidłowy certyfikat "
                    "SSL z kompletnym łańcuchem (certyfikat serwera + pośredni). "
                    "Przeglądarka uzupełni brakujący certyfikat pośredni sama, "
                    "asystenci AI — nie, i połączenie się nie uda."
                ),
                "fields": ("mcp_wlaczone",),
            },
        ),
        # DWA osobne fieldsety, mimo że oba dotyczą OAI-PMH. To NIE jest
        # jeden przełącznik z dodatkami: `oai_pmh_aktywny` bramkuje wyłącznie
        # /oai/ (feed oai_dc dla Primo), a `eksport_cerif_wlaczony` wyłącznie
        # /cerif-oai/. Wrzucone do wspólnej sekcji sugerowałyby redaktorowi,
        # że odznaczenie pierwszego wyłącza też drugi — a tak nie jest.
        (
            "OAI-PMH dla Primo (/oai/)",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "oai_pmh_aktywny",
                    "oai_identyfikator_repozytorium",
                ),
            },
        ),
        (
            "Eksport CERIF / OpenAIRE (/cerif-oai/)",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "eksport_cerif_wlaczony",
                    "eksport_cerif_osoby",
                    "eksport_cerif_kwoty",
                    "ror_id",
                ),
            },
        ),
        (
            "Logo i nawigacja",
            {
                "classes": ("grp-collapse grp-open",),
                "description": "Logo na pasku menu (gdy włączone w konfiguratorze "
                "wyglądu) to „Logo wektorowe (SVG)”, a bez niego „Logo na stronę "
                "WWW”. Niżej wybierzesz jego kadr i wygląd — z podglądem. Osobne "
                "logo na ciemny pasek ma takie same ustawienia. Grafika w tle "
                "pokazuje się, gdy w konfiguratorze wyglądu włączono „Grafika "
                "w tle stron”.",
                "fields": (
                    "logo_www",
                    "logo_svg",
                    "logo_usun_biale_tlo",
                    "logo_ramka",
                    "logo_na_ciemnym_pasku",
                    "logo_kadr",
                    "logo_ciemne",
                    "logo_ciemne_usun_biale_tlo",
                    "logo_ciemne_ramka",
                    "logo_ciemne_kadr",
                    "tlo_obraz",
                    "przyspieszaj_nawigacje",
                ),
            },
        ),
        (
            "Strona główna",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "pokazuj_jednostki_na_pierwszej_stronie",
                    "pokazuj_wydzialy_na_pierwszej_stronie",
                    "kafel_wydzialy_zamiast_jednostek",
                    "liczniki_strony_glownej",
                ),
            },
        ),
        (
            "Jednostki i wydziały",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "uzywaj_wydzialow",
                    "ilosc_jednostek_na_strone",
                    "pokazuj_tylko_jednostki_nadrzedne",
                    "sortuj_jednostki_alfabetycznie",
                ),
            },
        ),
        (
            "Strona rekordu",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "pokazuj_punktacje_wewnetrzna",
                    "pokazuj_index_copernicus",
                    "pokazuj_punktacja_snip",
                    "pokazuj_altmetric",
                    "altmetric_typ_znaczka",
                    "pokazuj_dimensions",
                    "pokazuj_plumx",
                    "plumx_wyglad",
                    "pokazuj_scite",
                    "zwijaj_dlugie_listy_autorow",
                    "pokazuj_status_korekty",
                    "pokazuj_praca_recenzowana",
                    "pokazuj_tabele_slotow_na_stronie_rekordu",
                    "kolejnosc_linkow_zewnetrznych",
                    "etykieta_linku_repozytorium",
                    "podpis_linku_repozytorium",
                ),
            },
        ),
        (
            "Autorzy i przeglądanie danych",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "indeks_autorow_uczelnie",
                    "indeks_autorow_obce_uczelnie",
                    "pokazuj_autorow_bez_jednostki_w_przegladaniu_danych",
                    "indeks_autorow_ukryj_bylych_pracownikow",
                    "pokazuj_autorow_bez_prac_w_przegladaniu_danych",
                    "pokazuj_skrot_uczelni_przy_autorach",
                    "pokazuj_zrodla_bez_prac_w_przegladaniu_danych",
                    "pokazuj_telefony",
                    "pokazuj_siec_powiazan",
                ),
            },
        ),
        (
            "Rankingi i raporty slotów",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "pokazuj_ranking_autorow",
                    "ranking_autorow_rozbij_domyslnie",
                    "ranking_autorow_bez_kol_naukowych",
                    "pokazuj_liczbe_cytowan_w_rankingu",
                    "pokazuj_raport_slotow_autor",
                    "pokazuj_raport_slotow_zerowy",
                    "pokazuj_raport_slotow_uczelnia",
                ),
            },
        ),
        (
            "Wyszukiwanie i formularze",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "wyszukiwanie_rekordy_na_strone_anonim",
                    "wyszukiwanie_rekordy_na_strone_zalogowany",
                    "metoda_do_roku_formularze",
                ),
            },
        ),
        (
            "Konta powiązane z autorami",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": ("wymagaj_potwierdzenia_powiazania_z_autorem",),
            },
        ),
        (
            "Profil autora (podstrona)",
            {
                "classes": ("grp-collapse grp-open",),
                "description": (
                    "Układ podstrony autora (globalny dla uczelni): ciąg pasów "
                    "na całą szerokość albo par sekcji obok siebie. Przeciągnij "
                    "kafelki, aby zmienić kolejność; dla każdej sekcji wybierz "
                    "szerokość (pół / cała) — dwie kolejne „pół” stają obok "
                    "siebie. Odznacz, by ukryć; dla list ustaw limit pozycji."
                ),
                "fields": (
                    "uklad_profilu_autora",
                    "kolejnosc_identyfikatorow_autora",
                    "pokazuj_historie_zatrudnienia_na_stronie_autora",
                    "pokazuj_metryki_na_stronie_autora",
                    "pokazuj_raport_autora_za_4_lata",
                    "pokazuj_liczbe_cytowan_na_stronie_autora",
                ),
            },
        ),
        (
            "Wydruki",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "wydruk_logo",
                    "wydruk_logo_szerokosc",
                    "wydruk_parametry_zapytania",
                    "drukuj_oswiadczenia",
                    "drukuj_alternatywne_oswiadczenia",
                    "wydruk_margines_gora",
                    "wydruk_margines_dol",
                    "wydruk_margines_lewo",
                    "wydruk_margines_prawo",
                    "wydruk_wyszukiwania_czcionka",
                    "wydruk_wyszukiwania_orientacja",
                ),
            },
        ),
        (
            "Podpowiadanie dyscyplin",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "podpowiadaj_dyscypliny",
                    "dopisuj_dyscypliny_w_imporcie_prac",
                    "dopisuj_dyscypliny_w_zgloszeniach",
                ),
            },
        ),
        (
            "Zgłaszanie publikacji",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "pokazuj_formularz_zglaszania_publikacji",
                    "pytaj_o_zgode_na_publikacje_pelnego_tekstu",
                    "wymagaj_logowania_zglos_publikacje",
                    "pokazuj_formularz_zglaszania_osiagniec_artystycznych",
                    "wymagaj_oplatach_artykul",
                    "wymagaj_oplatach_monografia",
                    "wymagaj_oplatach_rozdzial",
                    "wymagaj_oplatach_inne",
                ),
            },
        ),
        (
            "Ewaluacja",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": ("przydzielaj_1_slot_gdy_udzial_mniejszy",),
            },
        ),
        (
            "Struktura uczelni",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "skrot_wydzialu_w_nazwie_jednostki",
                    "pokazuj_oswiadczenie_ken",
                ),
            },
        ),
        (
            "Integracje Google",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "google_analytics_property_id",
                    "google_verification_code",
                ),
            },
        ),
        (
            "Statystyki odwiedzin",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": ("licz_odslony",),
            },
        ),
        ADNOTACJE_FIELDSET,
        (
            "Scopus",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": ("import_scopus_wlaczony",),
            },
        ),
        (
            "Clarivate Analytics API",
            {
                "classes": ("grp-collapse grp-open",),
                "description": (
                    "Po wpisaniu danych BPP pobiera z Web of Science liczbę "
                    "cytowań (przyciskiem w rekordzie i sam, co kilka dni). "
                    "Upewnij się, że umowa instytucji z Clarivate pozwala te "
                    "wartości pobierać, przechowywać i publikować."
                ),
                "fields": ("clarivate_username", "clarivate_password"),
            },
        ),
        (
            "ORCID",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "orcid_client_id",
                    "orcid_client_secret",
                    "orcid_sandbox",
                    "orcid_tylko_dla_pracownikow",
                ),
            },
        ),
        (
            "Repozytorium DSpace (eksport i linki)",
            {
                "classes": ("grp-collapse grp-open",),
                "description": (
                    "Adres API, login i hasło służą eksportowi prac do "
                    "repozytorium DSpace; adres API wyznacza też linki do "
                    "repozytorium na stronach prac. Adres potrzebny do samego "
                    "wyszukiwania odpowiedników (bez loginu i hasła) można też "
                    'wpisać w formularzu <a href="/admin/dspace_api/'
                    'dopasowanie_dspace/add/">Wyszukiwanie odpowiedników w '
                    "DSpace</a> (menu Dane systemowe)."
                ),
                "fields": (
                    "dspace_aktywny",
                    "dspace_api_endpoint",
                    "dspace_api_username",
                    "dspace_api_password",
                    "dspace_domyslny_jezyk_dc",
                    "dspace_authority_autorow",
                    "dspace_uzywa_handle",
                    "dspace_adres_ip",
                    "dspace_link_przez_hdl",
                    "rejestr_pol_dspace_stan",
                    "odpowiedniki_dspace_link",
                ),
            },
        ),
        (
            "Reguły kolekcji DSpace",
            {
                "classes": ("grp-collapse grp-open",),
                "description": (
                    "Kolekcje dodatkowe, w których rekord jest widoczny "
                    "w DSpace obok kolekcji głównej (z mapowania charakteru "
                    "formalnego). Reguły edytuje się na osobnych stronach."
                ),
                "fields": ("reguly_kolekcji_dspace_lista",),
            },
        ),
        (
            "Deklaracja dostępności",
            {
                "classes": ("grp-collapse grp-open",),
                "fields": (
                    "pokazuj_deklaracje_dostepnosci",
                    "deklaracja_dostepnosci_url",
                    "deklaracja_dostepnosci_tekst",
                ),
            },
        ),
    )

    inlines = [
        Ukryj_Status_KorektyInline,
        LiczbaNDlaUczelniInline,
        Mapowanie_Pola_DSpaceInline,
        PolonInstytucjaInline,
        UstawieniaAIInline,
    ]

    # Zakładki formularza (django-grappelli, ``grp_tabs``): tytuły fieldsetów
    # i klasy inline'ów. Zakładka bez sekcji widocznych dla użytkownika
    # (np. integracje — tylko superużytkownik) znika sama.
    grp_tabs = (
        ("Ogólne", (None, "Struktura uczelni", "Deklaracja dostępności")),
        (
            "Wygląd",
            (
                "Logo i nawigacja",
                "Strona główna",
                "Jednostki i wydziały",
                "Autorzy i przeglądanie danych",
                "Rankingi i raporty slotów",
                "Wyszukiwanie i formularze",
                Ukryj_Status_KorektyInline,
            ),
        ),
        # Strona pracy: kolejność linków zewnętrznych, nazwa linku do
        # repozytorium uczelni (FD#707) i opcje wyświetlania rekordu.
        ("Rekord", ("Strona rekordu",)),
        (
            "Profil",
            ("Profil autora (podstrona)", "Konta powiązane z autorami"),
        ),
        ("Druk", ("Wydruki",)),
        (
            "Redakcja",
            ("Opcje edycji", "Podpowiadanie dyscyplin", "Zgłaszanie publikacji"),
        ),
        # Liczby N: dla każdego okresu osobna podklasa inline'u.
        ("Ewaluacja", ("Ewaluacja", LiczbaNDlaUczelniInline)),
        ("PBN", ("PBN API",)),
        # Para z instytucją w API POL-on 2 (zmiana = usunięcie pary).
        ("POL-on", (PolonInstytucjaInline,)),
        # Wyszukiwanie AI (tylko superużytkownik) i dostęp asystentów AI do
        # danych — uczelnia, która nie chce AI, ma oba wyłączniki obok siebie.
        ("AI", (UstawieniaAIInline, "Serwer MCP dla asystentów AI (/mcp)")),
        # Konfiguracja DSpace z mapowaniem pól — osobna zakładka, bo
        # tabela mapowania jest duża i ginęła między innymi integracjami.
        (
            "DSpace",
            (
                "Repozytorium DSpace (eksport i linki)",
                "Reguły kolekcji DSpace",
                Mapowanie_Pola_DSpaceInline,
            ),
        ),
        (
            "Udostępnianie danych",
            (
                "REST API (/api/v1/)",
                "OAI-PMH dla Primo (/oai/)",
                "Eksport CERIF / OpenAIRE (/cerif-oai/)",
            ),
        ),
        (
            "Integracje",
            (
                "Scopus",
                "Clarivate Analytics API",
                "ORCID",
                "Integracje Google",
                "Statystyki odwiedzin",
            ),
        ),
        ("Adnotacje", ("Adnotacje",)),
    )

    def get_inlines(self, request, obj):
        """Liczby N uczelni — osobna grupa na każdy okres ewaluacji, który
        ma dane (od najnowszego)."""
        inlines = [i for i in super().get_inlines(request, obj)]
        if not request.user.is_superuser:
            # Mapowanie pól DSpace to konfiguracja integracji — jak sekcja
            # „Repozytorium DSpace”, tylko dla superużytkownika.
            inlines = [
                i
                for i in inlines
                if i
                not in (
                    Mapowanie_Pola_DSpaceInline,
                    PolonInstytucjaInline,
                    UstawieniaAIInline,
                )
            ]
        if obj is None or LiczbaNDlaUczelniInline not in inlines:
            return inlines
        from ewaluacja_common.models import OkresEwaluacji

        okresy = OkresEwaluacji.objects.filter(
            pk__in=LiczbaNDlaUczelni.objects.filter(uczelnia=obj).values("okres")
        ).order_by("-rok_od")
        idx = inlines.index(LiczbaNDlaUczelniInline)
        inlines[idx : idx + 1] = [inline_liczby_n_dla_okresu(okres) for okres in okresy]
        return inlines

    def get_fieldsets(self, request, obj=None):
        fieldsets = [
            (nazwa, {**opcje, "classes": bez_zwijania(opcje.get("classes"))})
            for nazwa, opcje in super().get_fieldsets(request, obj)
        ]
        if request.user.is_superuser:
            return fieldsets
        # Konfiguracja integracji tylko dla superużytkownika. Admin buduje
        # pola formularza z fieldsetów, więc usunięte pola nie są też
        # nadpisywane przy zapisie.
        return [fs for fs in fieldsets if fs[0] not in FIELDSETY_INTEGRACJI]

    def get_inline_instances(self, request, obj=None):
        instancje = super().get_inline_instances(request, obj)
        for inline in instancje:
            inline.classes = bez_zwijania(getattr(inline, "classes", None))
        return instancje

    def _pola_integracji(self):
        return [
            pole
            for nazwa, opcje in self.fieldsets
            if nazwa in FIELDSETY_INTEGRACJI
            for pole in opcje["fields"]
            if pole not in self.readonly_fields
        ]

    @admin.display(description="Rejestr pól DSpace")
    def rejestr_pol_dspace_stan(self, obj):
        """Kiedy pobrano listę pól z rejestru metadanych DSpace i przycisk
        „Autoryzuj ponownie”, który loguje się do DSpace i pobiera ją na
        nowo."""
        from dspace_api.models import Rejestr_Pol_DSpace
        from dspace_api.rejestr import adres_api, kiedy, liczba_pol

        if obj is None or obj.pk is None:
            return "Zapisz uczelnię, żeby połączyć się z DSpace."
        if not adres_api(obj):
            return "Podaj adres API DSpace i zapisz formularz."
        rejestr = Rejestr_Pol_DSpace.objects.filter(uczelnia=obj).first()
        if rejestr is None:
            stan = "Rejestru pól jeszcze nie pobrano."
        elif rejestr.adres_api != adres_api(obj):
            stan = (
                f"Rejestr pobrano {kiedy(rejestr)} z innego adresu API "
                f"({rejestr.adres_api}) — nie jest używany."
            )
        else:
            stan = f"Pobrano {kiedy(rejestr)}, {liczba_pol(len(rejestr.pola))}."
        return format_html(
            '<p>{}</p><p><input type="submit" class="grp-button" '
            'value="Autoryzuj ponownie" name="_autoryzuj_dspace" '
            'formmethod="post" formnovalidate formaction="{}"></p>'
            '<p class="grp-help">Loguje się do DSpace zapisanymi danymi '
            "(adres, login, hasło) i pobiera na nowo listę pól z rejestru "
            "metadanych — z niej korzystają podpowiedzi i sprawdzanie pól "
            "w mapowaniu niżej. Użyj po dodaniu pola w DSpace. Niezapisane "
            "zmiany w formularzu przepadną.</p>",
            stan,
            reverse("admin:bpp_uczelnia_autoryzuj_dspace", args=[obj.pk]),
        )

    @admin.display(description="Reguły")
    def reguly_kolekcji_dspace_lista(self, obj):
        """Lista reguł kolekcji DSpace tej uczelni z przyciskami „Przejdź”
        do edycji reguły oraz do listy wszystkich reguł."""
        from dspace_api.admin import kolekcja_html
        from dspace_api.models import Regula_Kolekcji_DSpace

        if obj is None or obj.pk is None:
            return "Zapisz uczelnię, żeby dodawać reguły kolekcji DSpace."
        reguly = Regula_Kolekcji_DSpace.objects.filter(uczelnia=obj).order_by(
            "kolejnosc", "nazwa"
        )
        wiersze = format_html_join(
            "",
            '<tr><td>{}</td><td><code class="dql-zapytanie">{}</code></td><td>{}</td>'
            '<td>{}</td><td><a class="grp-button" href="{}">Przejdź</a></td></tr>',
            (
                (
                    r.nazwa,
                    r.zapytanie,
                    kolekcja_html(r),
                    "tak" if r.aktywna else "nie",
                    reverse(
                        "admin:dspace_api_regula_kolekcji_dspace_change",
                        args=[r.pk],
                    ),
                )
                for r in reguly
            ),
        )
        lista = reverse("admin:dspace_api_regula_kolekcji_dspace_changelist")
        dodaj = reverse("admin:dspace_api_regula_kolekcji_dspace_add")
        if reguly:
            tabela = format_html(
                '<table class="grp-table"><thead><tr><th>Nazwa</th><th>Warunek</th>'
                "<th>Kolekcja docelowa</th><th>Aktywna</th><th></th></tr></thead>"
                "<tbody>{}</tbody>"
                "</table>",
                wiersze,
            )
        else:
            tabela = format_html(
                "<p>{}</p>", "Brak reguł — rekord trafia tylko do kolekcji głównej."
            )
        return format_html(
            '{}<p class="dspace-reguly-przyciski">'
            '<a class="grp-button" href="{}?uczelnia__id__exact={}">'
            "Przejdź do reguł kolekcji</a> "
            '<a class="grp-button" href="{}?uczelnia={}">Dodaj regułę</a></p>',
            tabela,
            lista,
            obj.pk,
            dodaj,
            obj.pk,
        )

    @admin.display(description="Linki do prac w repozytorium")
    def odpowiedniki_dspace_link(self, obj):
        """Przycisk do wyszukiwania odpowiedników prac w repozytorium uczelni
        (formularz „Wyszukiwanie odpowiedników w DSpace” z wybraną uczelnią).

        Sekcja DSpace jest tylko dla superużytkownika (``get_fieldsets``),
        a ten ma prawo ``dspace_api.add_dopasowanie_dspace``, więc metoda
        (bez dostępu do requestu) nie sprawdza uprawnień osobno."""
        from dspace_api.rejestr import adres_api

        if obj is None or obj.pk is None:
            return "Zapisz uczelnię, żeby wyszukać linki do prac w repozytorium."
        if not adres_api(obj):
            return (
                "Żeby wyszukać linki do prac w repozytorium, najpierw podaj "
                "adres API DSpace i zapisz formularz."
            )
        return format_html(
            '<p><a class="grp-button" href="{}?uczelnia={}">Znajdź linki do '
            "prac w repozytorium</a></p>"
            '<p class="grp-help">Przeszukuje repozytorium uczelni (najpierw '
            "po DOI, potem po tytule i roku) i proponuje linki dla prac, które "
            "jeszcze ich nie mają. Linki trafiają do prac dopiero po "
            "zatwierdzeniu propozycji.</p>",
            reverse("admin:dspace_api_dopasowanie_dspace_add"),
            obj.pk,
        )

    def get_urls(self):
        return [
            path(
                "<path:object_id>/autoryzuj-dspace/",
                self.admin_site.admin_view(self.autoryzuj_dspace_view),
                name="bpp_uczelnia_autoryzuj_dspace",
            ),
        ] + super().get_urls()

    def autoryzuj_dspace_view(self, request, object_id):
        """Przycisk „Autoryzuj ponownie”: zaloguj się do DSpace danymi
        uczelni, pobierz rejestr pól i wróć do zakładki DSpace."""
        from dspace_api.rejestr import adres_api, odswiez_z_komunikatem

        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not request.user.is_superuser:
            raise PermissionDenied
        obj = self.get_object(request, object_id)
        if obj is None:
            raise Http404
        if not adres_api(obj):
            messages.error(request, "Uczelnia nie ma zapisanego adresu API DSpace.")
        else:
            odswiez_z_komunikatem(request, obj)
        return HttpResponseRedirect(
            reverse("admin:bpp_uczelnia_change", args=[obj.pk]) + "#tab-dspace"
        )

    # Przywracanie wersji z historii (django-reversion) odtwarza wszystkie
    # pola, łącznie z konfiguracją integracji — tylko dla superużytkownika.
    def revision_view(self, request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return super().revision_view(request, *args, **kwargs)

    def recover_view(self, request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return super().recover_view(request, *args, **kwargs)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # FD#706: formularz dodawania nie może zaznaczyć uczelni, która
        # jeszcze nie istnieje, a ``save_m2m`` kasuje wpis dodany przez
        # sygnał ``post_save`` — bez tego indeks autorów nowej uczelni
        # byłby pusty.
        if not change and not form.instance.indeks_autorow_uczelnie.exists():
            form.instance.indeks_autorow_uczelnie.add(form.instance)

    @staticmethod
    def _polaczenie_dspace(obj):
        """Adres, login, hasło i adres IP DSpace (``None`` dla brakującej
        uczelni). Puste wartości jako ``""`` — pusty adres IP to ``None``
        w bazie, a ``""`` z formularza."""
        if obj is None:
            return None
        return tuple(getattr(obj, pole) or "" for pole in POLA_POLACZENIA_DSPACE)

    # FD#746: znak dla konfiguratora wyglądu w innej karcie, że dane uczelni
    # (logo, grafika w tle, ikona) się zmieniły. Ciasteczko czyta i kasuje
    # bpp/js/dane-uczelni-zapisane.js na następnej stronie admina i wysyła
    # komunikat przez BroadcastChannel. Bez danych — sam znacznik czasu.
    CIASTECZKO_ZAPISU = "bpp_dane_uczelni_zapisane"

    def _oznacz_zapis(self, request, odpowiedz):
        odpowiedz.set_cookie(
            self.CIASTECZKO_ZAPISU,
            str(int(time.time())),
            max_age=120,
            samesite="Lax",
            secure=request.is_secure(),
        )
        return odpowiedz

    def response_change(self, request, obj):
        return self._oznacz_zapis(request, super().response_change(request, obj))

    def response_add(self, request, obj, post_url_continue=None):
        return self._oznacz_zapis(
            request, super().response_add(request, obj, post_url_continue)
        )

    def save_model(self, request, obj, form, change):
        if obj.site_id is None and not change:
            from django.contrib.sites.shortcuts import get_current_site

            obj.site = get_current_site(request)

        if change and not request.user.is_superuser:
            # Konfiguracja integracji zawsze taka, jak w bazie przed zapisem.
            zapisana = type(obj).objects.get(pk=obj.pk)
            for pole in self._pola_integracji():
                attname = obj._meta.get_field(pole).attname
                setattr(obj, attname, getattr(zapisana, attname))

        przed = None
        if change:
            przed = (
                type(obj)
                .objects.filter(pk=obj.pk)
                .values_list(*POLA_POLACZENIA_PBN)
                .first()
            )
        przed_dspace = self._polaczenie_dspace(
            type(obj).objects.filter(pk=obj.pk).first() if change else None
        )

        ret = super().save_model(request, obj, form, change)

        # Nowe dane połączenia z DSpace → zaloguj się i pobierz rejestr pól
        # (jedyne zapytanie do DSpace przy zapisie formularza; zwykły zapis
        # korzysta z listy zapisanej w bazie).
        if (
            request.user.is_superuser
            and (obj.dspace_api_endpoint or "").strip()
            and self._polaczenie_dspace(obj) != przed_dspace
        ):
            from dspace_api.rejestr import odswiez_z_komunikatem

            odswiez_z_komunikatem(request, obj)

        # Próbne zapytanie do PBN (sieć, kilka sekund) tylko wtedy, gdy
        # zmieniła się konfiguracja połączenia — nie przy każdym zapisie
        # formularza, np. po zmianie wyglądu strony.
        po = tuple(getattr(obj, pole) for pole in POLA_POLACZENIA_PBN)
        if (
            obj.pbn_integracja
            and request.user.is_superuser
            and (przed is None or tuple(przed) != po)
        ):
            try:
                client = obj.pbn_client()
            except ImproperlyConfigured as e:
                messages.warning(
                    request,
                    f"Integracja z PBN jest włączona, ale konfiguracja jest niekompletna: {e}. "
                    f"Uzupełnij brakujące dane (nazwa aplikacji i token) lub wyłącz "
                    f"integrację z PBN w sekcji „PBN API”.",
                )
                return ret

            # Wykonaj próbne pobranie rekordu z PBNu
            try:
                client.get_languages()
            except PraceSerwisoweException:
                messages.warning(
                    request,
                    "Nie można zweryfikować konfiguracji dla połączenia z PBN, gdyż po stronie PBN "
                    "trwają prace serwisowe. Prosimy spróbować później.",
                )
            except Exception as e:
                messages.warning(
                    request,
                    f"To nie błąd - to ostrzeżenie. Nie można pobrać przykładowych rekordów "
                    f"przez PBN API celem weryfikacji konfiguracji połączenia z PBNem. "
                    f"Kod błędu podczas próbnego pobrania danych z PBN: {e}. "
                    f"Jeżeli bład nie dotyczy problemów z siecią lub z autoryzacją PBN, skontaktuj się "
                    f"proszę z administratorem, gdyż konfiguracja PBN może być niekompletna. ",
                )
            return ret


admin.site.register(Uczelnia, UczelniaAdmin)
