from django import forms
from django.contrib import admin, messages
from django.contrib.admin.sites import AlreadyRegistered
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import Group
from django.db.models import Count, F, Func, IntegerField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils.html import format_html
from multiseek.models import SearchForm

from bpp.admin.helpers.sortable import BppSortableAdminMixin
from bpp.admin.helpers.wersja_angielska import WersjaAngielskaAdminMixin
from bpp.models import (
    PBNTokenUzytkownika,
    Rodzaj_Prawa_Patentowego,
    Typ_Identyfikatora_Autora,
    Zewnetrzna_Baza_Danych,
)

# Proste tabele
from bpp.models.openaccess import (
    Czas_Udostepnienia_OpenAccess,
    Licencja_OpenAccess,
    Tryb_OpenAccess_Wydawnictwo_Ciagle,
    Tryb_OpenAccess_Wydawnictwo_Zwarte,
    Wersja_Tekstu_OpenAccess,
)

from ..models import (
    BppUser,
    Funkcja_Autora,
    Grupa_Pracownicza,
    Jezyk,
    Rodzaj_Zrodla,
    Rzeczownik,
    StanowiskoDydaktyczne,
    Status_Korekty,
    StopienSluzbowy,
    Typ_KBN,
    Typ_Odpowiedzialnosci,
    Tytul,
    Wymiar_Etatu,
    Zrodlo_Informacji,
)
from ..models.nagroda import OrganPrzyznajacyNagrody
from ..models.system import Charakter_PBN
from .autor import AutorAdmin  # noqa
from .autor_dyscyplina import Autor_DyscyplinaAdmin  # noqa
from .bppmultiseekvisibility import BppMulitiseekVisibilityAdmin  # noqa
from .charakter_formalny import Charakter_FormalnyAdmin  # noqa
from .core import (
    BaseBppAdminMixin,
    PreventDeletionAdmin,
    RestrictDeletionToAdministracjaGroupAdmin,
    RestrictDeletionToAdministracjaGroupMixin,
)
from .dyscyplina_naukowa import Dyscyplina_NaukowaAdmin  # noqa
from .inline_z_paczek import BppArticleAdmin, BppTagAdmin  # noqa
from .jednostka import JednostkaAdmin  # NOQA
from .jezyk_kody import (
    PUBLIKACJE_Z_JEZYKIEM,
    pola_jezyka,
    uzupelnij_kody_crossref,
)
from .kierunek_studiow import Kierunek_StudiowAdmin  # noqa
from .konferencja import KonferencjaAdmin  # noqa
from .nieuzywane import UkryjNieuzywaneMixin
from .patent import Patent_Admin  # noqa
from .praca_doktorska import Praca_DoktorskaAdmin  # noqa
from .praca_habilitacyjna import Praca_HabilitacyjnaAdmin  # noqa
from .profil_autora import ProfilAutoraAdmin  # noqa
from .projekt import Instytucja_FinansujacaAdmin, ProjektAdmin  # noqa
from .rodzaj_jednostki import RodzajJednostkiAdmin  # noqa
from .seria_wydawnicza import Seria_WydawniczaAdmin  # noqa
from .stary_slug import StarySlugAdmin  # noqa
from .szablondlaopisubibliograficznego import SzablonDlaOpisuBibliograficznego  # noqa
from .tlumaczenie import TlumaczenieAdmin  # noqa
from .uczelnia import UczelniaAdmin  # NOQA
from .wersja_przeliczenia import Wersja_PrzeliczeniaAdmin  # noqa
from .wydawca import WydawcaAdmin  # noqa
from .wydawnictwo_ciagle import Wydawnictwo_CiagleAdmin  # noqa
from .wydawnictwo_ciagle_autor import Wydawnictwo_Ciagle_Autor_Admin  # noqa
from .wydawnictwo_zwarte import (  # noqa
    Wydawnictwo_ZwarteAdmin,
    Wydawnictwo_ZwarteAdmin_Baza,
)
from .wydawnictwo_zwarte_autor import Wydawnictwo_Zwarte_Autor_Admin  # noqa


class KodCrossRefFilter(admin.SimpleListFilter):
    """Czy język da się dopasować do publikacji pobieranej z CrossRef —
    czyli czy ma „Skrót CrossRef” albo DWULITEROWY „Kod języka wg BCP 47”
    (CrossRef podaje kody dwuliterowe; sam kod trzyliterowy nie wystarcza).
    """

    title = "dwuliterowy kod dla CrossRef"
    parameter_name = "kod_crossref"

    _JEST = (Q(skrot_crossref__isnull=False) & ~Q(skrot_crossref="")) | Q(
        kod_bcp47__regex=r"^[A-Za-z]{2}(-|$)"
    )

    def lookups(self, request, model_admin):
        return [("tak", "jest"), ("nie", "brak")]

    def queryset(self, request, queryset):
        if self.value() == "tak":
            return queryset.filter(self._JEST)
        if self.value() == "nie":
            return queryset.exclude(self._JEST)
        return queryset


def _liczba_publikacji_w_jezyku():
    """Wyrażenie: ile publikacji wskazuje na język którymkolwiek polem
    („Język”, „Język alternatywny”, „Język oryginalny”). Publikacja liczy się
    raz, nawet gdy wskazuje na ten sam język kilkoma polami. Rekordy w koszu
    też są liczone — po przywróceniu nadal trzymają język."""
    suma = Value(0)
    for model in PUBLIKACJE_Z_JEZYKIEM:
        pola = pola_jezyka(model)
        if not pola:
            continue
        warunek = Q()
        for pole in pola:
            warunek |= Q(**{pole: OuterRef("pk")})
        podzapytanie = (
            model._base_manager.order_by()
            .filter(warunek)
            .annotate(_ile=Func(F("pk"), function="COUNT"))
            .values("_ile")
        )
        suma = suma + Coalesce(
            Subquery(podzapytanie, output_field=IntegerField()), Value(0)
        )
    return suma


class JezykAdmin(
    WersjaAngielskaAdminMixin,
    UkryjNieuzywaneMixin,
    RestrictDeletionToAdministracjaGroupAdmin,
):
    list_display = [
        "nazwa",
        "skrot",
        "pbn_uid",
        "skrot_crossref",
        "kod_bcp47",
        "widoczny",
        "liczba_publikacji",
    ]
    list_filter = ["widoczny", KodCrossRefFilter]
    search_fields = ["nazwa", "skrot", "pbn_uid__pk", "skrot_crossref", "kod_bcp47"]
    akcje_bez_zaznaczania = (
        *UkryjNieuzywaneMixin.akcje_bez_zaznaczania,
        uzupelnij_kody_crossref,
    )

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(_liczba_publikacji=_liczba_publikacji_w_jezyku())
        )

    @admin.display(description="Liczba publikacji", ordering="_liczba_publikacji")
    def liczba_publikacji(self, obj):
        return obj._liczba_publikacji


class Funkcja_AutoraAdmin(
    WersjaAngielskaAdminMixin, RestrictDeletionToAdministracjaGroupAdmin
):
    list_display = ["nazwa", "skrot", "pokazuj_za_nazwiskiem"]


admin.site.register(Jezyk, JezykAdmin)
admin.site.register(Funkcja_Autora, Funkcja_AutoraAdmin)
admin.site.register(Rodzaj_Zrodla, PreventDeletionAdmin)
admin.site.register(Status_Korekty, PreventDeletionAdmin)
admin.site.register(Zrodlo_Informacji, PreventDeletionAdmin)


class Rodzaj_Prawa_PatentowegoAdmin(PreventDeletionAdmin):
    # Model dziedziczy ModelZNazwa -- nie ma pola ``skrot``.
    list_display = ["nazwa", "coar_type"]
    search_fields = ["nazwa", "coar_type"]


admin.site.register(Rodzaj_Prawa_Patentowego, Rodzaj_Prawa_PatentowegoAdmin)

admin.site.register(OrganPrzyznajacyNagrody, PreventDeletionAdmin)

admin.site.register(Grupa_Pracownicza, PreventDeletionAdmin)
admin.site.register(Wymiar_Etatu, PreventDeletionAdmin)


@admin.register(Zewnetrzna_Baza_Danych)
class Zewnetrzna_Baza_DanychAdmin(
    RestrictDeletionToAdministracjaGroupMixin, BaseBppAdminMixin, admin.ModelAdmin
):
    list_display = ["nazwa", "skrot"]


@admin.register(Typ_Identyfikatora_Autora)
class Typ_Identyfikatora_AutoraAdmin(
    RestrictDeletionToAdministracjaGroupMixin,
    BppSortableAdminMixin,
    BaseBppAdminMixin,
    admin.ModelAdmin,
):
    """Słownik identyfikatorów autorów na stronie autora (FD#708) — WoS,
    Scopus, Google Scholar, Most Wiedzy itd. Typu użytego przy którymkolwiek
    autorze nie da się usunąć.

    Wpisy systemowe (ORCID, PBN, system kadrowy, BPP ID) biorą wartość z pól
    autora; tu ustala się tylko ich nazwę i miejsce na liście. Nie da się
    ich usunąć.

    Kolejność ustawiana przeciąganiem wierszy na liście (adminsortable2, pole
    ``kolejnosc`` z Meta.ordering) — dlatego nie ma jej w kolumnach. Uczelnia
    może ją nadpisać u siebie (Uczelnia → zakładka „Profil”)."""

    list_display = ["nazwa", "rodzaj", "szablon_url", "liczba_autorow"]
    search_fields = ["nazwa", "szablon_url"]
    fields = ["nazwa", "szablon_url", "wzorzec", "podpowiedz"]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(_liczba_autorow=Count("identyfikatory_autorow"))
        )

    def get_readonly_fields(self, request, obj=None):
        if obj is not None and obj.jest_systemowy:
            return ["rodzaj", "szablon_url", "wzorzec", "podpowiedz"]
        return super().get_readonly_fields(request, obj)

    def get_fields(self, request, obj=None):
        if obj is not None and obj.jest_systemowy:
            return ["nazwa", "rodzaj"]
        return super().get_fields(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.jest_systemowy:
            return False
        return super().has_delete_permission(request, obj)

    def delete_queryset(self, request, queryset):
        systemowe = queryset.filter(klucz_systemowy__isnull=False)
        if systemowe.exists():
            nazwy = ", ".join(str(t) for t in systemowe)
            self.message_user(
                request,
                f"Wpisów systemowych ({nazwy}) nie da się usunąć — pominięto je.",
                messages.WARNING,
            )
        super().delete_queryset(request, queryset.filter(klucz_systemowy__isnull=True))

    @admin.display(description="Rodzaj")
    def rodzaj(self, obj):
        if obj.jest_systemowy:
            return f"systemowy — {obj.get_klucz_systemowy_display()}"
        return "ze słownika"

    @admin.display(description="Liczba autorów", ordering="_liczba_autorow")
    def liczba_autorow(self, obj):
        if obj.jest_systemowy:
            return "—"
        return obj._liczba_autorow


@admin.register(Rzeczownik)
class RzeczownikAdmin(
    RestrictDeletionToAdministracjaGroupMixin, BaseBppAdminMixin, admin.ModelAdmin
):
    list_display = ["uid", "m"]
    search_fields = ["uid", "m"]
    list_filter = ["uid"]
    readonly_fields = ["uid"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class Charakter_PBNAdmin(
    UkryjNieuzywaneMixin,
    RestrictDeletionToAdministracjaGroupMixin,
    BaseBppAdminMixin,
    admin.ModelAdmin,
):
    list_display = [
        "identyfikator",
        "wlasciwy_dla",
        "opis",
        "charaktery_formalne",
        "typy_kbn",
        "ukryty",
    ]
    list_editable = ["ukryty"]
    list_filter = ["ukryty"]
    readonly_fields = ["identyfikator", "wlasciwy_dla", "opis", "help_text"]

    def charaktery_formalne(self, rec):
        return ", ".join(
            [f"{x.nazwa} ({x.skrot})" for x in rec.charakter_formalny_set.all()]
        )

    @admin.display(description="Typy MNiSW")
    def typy_kbn(self, rec):
        return ", ".join([f"{x.nazwa} ({x.skrot})" for x in rec.typ_kbn_set.all()])


admin.site.register(Charakter_PBN, Charakter_PBNAdmin)


class NazwaISkrotAdmin(
    WersjaAngielskaAdminMixin,
    RestrictDeletionToAdministracjaGroupMixin,
    BaseBppAdminMixin,
    admin.ModelAdmin,
):
    list_display = ["skrot", "nazwa"]
    search_fields = ["skrot", "nazwa"]


class TytulAdmin(NazwaISkrotAdmin):
    # FD 669: przy nazwisku po angielsku są osobne skróty „przed” i „po”;
    # wspólny ``skrot_en`` słowników w tytułach nie jest używany.
    exclude = ("skrot_en",)


admin.site.register(Tytul, TytulAdmin)
admin.site.register(StopienSluzbowy, NazwaISkrotAdmin)
admin.site.register(StanowiskoDydaktyczne, NazwaISkrotAdmin)


class Typ_KBNAdmin(
    WersjaAngielskaAdminMixin,
    UkryjNieuzywaneMixin,
    RestrictDeletionToAdministracjaGroupMixin,
    BaseBppAdminMixin,
    admin.ModelAdmin,
):
    list_display = ["nazwa", "skrot", "artykul_pbn", "charakter_pbn", "ukryty"]
    list_editable = ["ukryty"]
    list_filter = ["ukryty"]


admin.site.register(Typ_KBN, Typ_KBNAdmin)


class Typ_OdpowiedzialnosciAdmin(
    WersjaAngielskaAdminMixin,
    RestrictDeletionToAdministracjaGroupMixin,
    BaseBppAdminMixin,
    admin.ModelAdmin,
):
    list_display = ["nazwa", "skrot", "typ_ogolny"]


class Tryb_OpenAccess_Wydawnictwo_CiagleAdmin(
    WersjaAngielskaAdminMixin,
    RestrictDeletionToAdministracjaGroupMixin,
    BaseBppAdminMixin,
    admin.ModelAdmin,
):
    list_display = ["nazwa", "skrot", "coar_access_right"]


admin.site.register(
    Tryb_OpenAccess_Wydawnictwo_Ciagle, Tryb_OpenAccess_Wydawnictwo_CiagleAdmin
)


class Tryb_OpenAccess_Wydawnictwo_ZwarteAdmin(
    WersjaAngielskaAdminMixin,
    RestrictDeletionToAdministracjaGroupMixin,
    BaseBppAdminMixin,
    admin.ModelAdmin,
):
    list_display = ["nazwa", "skrot", "coar_access_right"]


admin.site.register(
    Tryb_OpenAccess_Wydawnictwo_Zwarte, Tryb_OpenAccess_Wydawnictwo_ZwarteAdmin
)


class Czas_Udostepnienia_OpenAccessAdmin(
    WersjaAngielskaAdminMixin,
    RestrictDeletionToAdministracjaGroupMixin,
    BaseBppAdminMixin,
    admin.ModelAdmin,
):
    list_display = ["nazwa", "skrot"]


admin.site.register(Czas_Udostepnienia_OpenAccess, Czas_Udostepnienia_OpenAccessAdmin)


class Licencja_OpenAccessAdmin(
    WersjaAngielskaAdminMixin,
    RestrictDeletionToAdministracjaGroupMixin,
    BaseBppAdminMixin,
    admin.ModelAdmin,
):
    list_display = ["nazwa", "skrot", "uri"]


admin.site.register(Licencja_OpenAccess, Licencja_OpenAccessAdmin)


class Wersja_Tekstu_OpenAccessAdmin(
    WersjaAngielskaAdminMixin,
    RestrictDeletionToAdministracjaGroupMixin,
    BaseBppAdminMixin,
    admin.ModelAdmin,
):
    list_display = ["nazwa", "skrot"]


admin.site.register(Wersja_Tekstu_OpenAccess, Wersja_Tekstu_OpenAccessAdmin)

admin.site.register(Typ_Odpowiedzialnosci, Typ_OdpowiedzialnosciAdmin)

# Bibliografia


from django.contrib.auth.admin import GroupAdmin, UserAdmin  # noqa

from . import filters  # noqa: E402


class BppUserCreationForm(AdminUserCreationForm):
    class Meta:
        model = BppUser
        fields = "__all__"

    def clean_username(self):
        # Since User.username is unique, this check is redundant,
        # but it sets a nicer error message than the ORM. See #13147.
        username = self.cleaned_data["username"]
        try:
            BppUser._default_manager.get(username=username)
        except BppUser.DoesNotExist:
            return username
        raise forms.ValidationError(
            self.error_messages["duplicate_username"],
            code="duplicate_username",
        )


class BppUserChangeForm(UserChangeForm):
    wylacz_2fa = forms.BooleanField(
        label="Wyłącz logowanie dwuskładnikowe",
        required=False,
        help_text="Logowanie dwuskładnikowe jest włączone. Zaznacz i zapisz, żeby "
        "je wyłączyć, np. gdy użytkownik stracił telefon lub klucz. Do zalogowania "
        "wystarczy mu wtedy samo hasło.",
    )


def _stan_tokenu_pbn(wiersz):
    if wiersz.token:
        return "zapisany"
    if getattr(wiersz.token, "szyfrogram", ""):
        return "zaszyfrowany innym kluczem (nie do odczytu)"
    return "pusty"


class PBNTokenUzytkownikaInline(admin.TabularInline):
    """Podgląd: dla których uczelni konto ma token PBN i od kiedy.

    Tylko do odczytu i bez wartości tokenu (to osobiste poświadczenie
    użytkownika). Token ustawia wyłącznie logowanie do PBN na stronie
    danej uczelni."""

    model = PBNTokenUzytkownika
    verbose_name = "token PBN"
    verbose_name_plural = "Tokeny PBN (osobne dla każdej uczelni)"
    fields = ("uczelnia", "updated", "stan")
    readonly_fields = fields
    extra = 0
    can_delete = False

    @admin.display(description="stan")
    def stan(self, obj):
        return _stan_tokenu_pbn(obj)

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class BppUserAdmin(UserAdmin):
    inlines = [PBNTokenUzytkownikaInline]

    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "is_staff",
        "is_active",
        "is_superuser",
        "autor",
        "lista_grup",
    )

    fieldsets = UserAdmin.fieldsets + (
        (
            "Powiązanie z autorem",
            {"fields": ("autor", "autor_potwierdzony")},
        ),
        (
            "Ustawienia wyświetlania",
            {
                "fields": (
                    "zwijaj_dlugie_listy_autorow",
                    "zakladki_w_formularzach",
                )
            },
        ),
        (
            "PBN API",
            {"fields": ("przedstawiaj_w_pbn_jako",)},
        ),
        (
            "Metryki jednostek",
            {
                "fields": ("jednostki_metryk",),
                "description": "Wgląd w zestawienie „Metryki jednostek” (PDF "
                "z imiennymi ocenami pracowników) wybranych jednostek, bez "
                "innych uprawnień. Kierownik jednostki ma wgląd w swoją "
                "jednostkę automatycznie.",
            },
        ),
        (
            "Dostęp do uczelni",
            {
                "fields": ("accessible_uczelnie",),
                "description": "Superużytkownicy mają automatycznie dostęp "
                "do wszystkich uczelni.",
            },
        ),
    )

    autocomplete_fields = ["autor", "jednostki_metryk"]

    list_filter = (
        *UserAdmin.list_filter,
        filters.KontaStaffBezUczelniFilter,
        "wymagaj_2fa",
    )

    form = BppUserChangeForm
    add_form = BppUserCreationForm

    actions = ["odblokuj_logowanie", "wymagaj_2fa", "nie_wymagaj_2fa", "wylacz_2fa"]

    # change_form_template = 'loginas/change_form.html'

    def get_inlines(self, request, obj):
        # Tokeny PBN tylko pokazujemy: nie przy dodawaniu konta (nowe konto
        # nie ma tokenów) i nie przy zapisie — inline jest tylko do odczytu,
        # więc zapis formularza konta nie potrzebuje (ani nie przyjmuje)
        # danych jego formsetu.
        if obj is None or request.method == "POST":
            return []
        return self.inlines

    @admin.action(
        description="Odblokuj logowanie (usuń blokadę po nieudanych próbach)",
        permissions=["change"],
    )
    def odblokuj_logowanie(self, request, queryset):
        """Zdejmuje blokadę django-axes z zaznaczonych kont.

        Reset idzie przez ``axes.utils.reset()``, a NIE przez bezpośrednie
        kasowanie ``AccessAttempt``: ``reset()`` woła aktualnie skonfigurowany
        handler (``AxesProxyHandler``), więc zadziała także po zmianie
        ``AXES_HANDLER`` na cache'owy. Kasowanie wierszy byłoby wtedy cichym
        no-opem, który melduje sukces, a konto zostaje zablokowane.

        Warianty wielkości liter: axes zapisuje login DOKŁADNIE tak, jak go
        wpisano w formularzu, natomiast ``LDAPBackend`` mapuje dowolną wielkość
        liter na konto przez ``iexact``. Blokada zapisana jako "JAN" nie
        zniknęłaby więc przy resecie konta "jan" — dlatego najpierw zbieramy
        realnie zapisane warianty. Kanoniczny login resetujemy zawsze: przy
        innym handlerze nie ma wierszy do wyliczenia, ale reset i tak trafi we
        właściwy licznik.

        Blokada jest per (login, IP), a wiersze dodatkowo rozbite po
        ``user_agent``, więc jednemu loginowi odpowiada zwykle kilka wierszy.

        Operacja trafia do dziennika admina (``log_change``) i jest to JEDYNY
        jej trwały ślad: ``AccessAttempt`` z definicji znika, a
        ``AccessFailureLog`` w BPP w ogóle nie powstaje, bo
        ``AXES_ENABLE_ACCESS_FAILURE_LOG`` jest domyślnie wyłączone.

        Akcja istnieje, bo modele axes w adminie widzi tylko ktoś z
        uprawnieniami ``axes.*`` — a tych BPP nie nadaje żadnej grupie. Osoba
        zarządzająca użytkownikami odblokowuje więc konto tam, gdzie już
        pracuje, bez wiedzy o istnieniu django-axes.
        """
        from axes.models import AccessAttempt
        from axes.utils import reset

        if not request.user.is_superuser:
            # Konta superużytkowników obsługują wyłącznie superużytkownicy.
            queryset = queryset.filter(is_superuser=False)

        odblokowane_konta = 0
        usuniete_wpisy = 0

        for user in queryset:
            warianty = set(
                AccessAttempt.objects.filter(
                    username__iexact=user.username
                ).values_list("username", flat=True)
            )
            warianty.add(user.username)

            usuniete = sum(reset(username=wariant) for wariant in warianty)
            if not usuniete:
                continue

            odblokowane_konta += 1
            usuniete_wpisy += usuniete
            self.log_change(
                request,
                user,
                f"Odblokowano logowanie (usunięto wpisów blokady: {usuniete}).",
            )

        if odblokowane_konta:
            self.message_user(
                request,
                f"Odblokowano logowanie dla {odblokowane_konta} konta/kont; "
                f"usuniętych wpisów blokady: {usuniete_wpisy}.",
                messages.SUCCESS,
            )
        else:
            self.message_user(
                request,
                "Żadne z zaznaczonych kont nie miało blokady logowania — "
                "nic nie zmieniono. Jeżeli użytkownik nie może się zalogować, "
                "przyczyna jest inna (np. konto nieaktywne lub błędne hasło).",
                messages.WARNING,
            )

    @admin.action(
        description="Wyłącz logowanie dwuskładnikowe (utracony telefon lub klucz)",
        permissions=["change"],
    )
    def wylacz_2fa(self, request, queryset):
        from dwuskladnikowe.logika import wylacz

        ile = 0
        for user in queryset:
            if self._moze_wylaczyc_2fa(request, user) and wylacz(user):
                ile += 1
                self.log_change(request, user, "Wyłączono logowanie dwuskładnikowe.")
        if ile:
            self.message_user(
                request,
                f"Wyłączono logowanie dwuskładnikowe. Liczba kont: {ile}.",
                messages.SUCCESS,
            )
        else:
            self.message_user(
                request,
                "Nic nie zmieniono: zaznaczone konta nie mają włączonego logowania "
                "dwuskładnikowego albo nie możesz go wyłączyć (własne konto zmienia "
                "się na stronie „Mój profil”, konta superużytkowników — tylko "
                "superużytkownik).",
                messages.WARNING,
            )

    @admin.action(
        description="Wymagaj logowania dwuskładnikowego",
        permissions=["change"],
    )
    def wymagaj_2fa(self, request, queryset):
        self._ustaw_wymog_2fa(request, queryset, True)

    @admin.action(
        description="Nie wymagaj logowania dwuskładnikowego",
        permissions=["change"],
    )
    def nie_wymagaj_2fa(self, request, queryset):
        self._ustaw_wymog_2fa(request, queryset, False)

    def _ustaw_wymog_2fa(self, request, queryset, wartosc):
        opis = (
            "Włączono wymóg logowania dwuskładnikowego."
            if wartosc
            else "Zdjęto wymóg logowania dwuskładnikowego."
        )
        ile = 0
        for user in queryset.exclude(wymagaj_2fa=wartosc):
            # Konta superużytkowników zmienia tylko superużytkownik.
            if self.has_change_permission(request, user):
                user.wymagaj_2fa = wartosc
                user.save(update_fields=["wymagaj_2fa"])
                self.log_change(request, user, opis)
                ile += 1
        self.message_user(
            request,
            f"{opis} Liczba zmienionych kont: {ile}.",
            messages.SUCCESS if ile else messages.WARNING,
        )

    def _moze_wylaczyc_2fa(self, request, user):
        # Własne 2FA zmienia się w profilu, po potwierdzeniu drugim składnikiem.
        # Konta superużytkowników obsługują wyłącznie superużytkownicy.
        return (
            self.has_change_permission(request, user)
            and user.pk != request.user.pk
            and (request.user.is_superuser or not user.is_superuser)
        )

    @admin.display(description="logowanie dwuskładnikowe")
    def stan_2fa(self, obj):
        from dwuskladnikowe.logika import ma_drugi_skladnik

        return "włączone" if ma_drugi_skladnik(obj) else "wyłączone"

    def _pole_wylacz_2fa(self, request, obj):
        """Czy w formularzu konta jest pole „wyłącz” (inaczej sam stan)."""
        from dwuskladnikowe.logika import ma_drugi_skladnik

        return self._moze_wylaczyc_2fa(request, obj) and ma_drugi_skladnik(obj)

    def get_fieldsets(self, request, obj=None):
        fieldsets = super().get_fieldsets(request, obj)
        if obj is None:
            return fieldsets
        pole = "wylacz_2fa" if self._pole_wylacz_2fa(request, obj) else "stan_2fa"
        # Pod hasłem, w pierwszej sekcji.
        (nazwa, opcje), *reszta = fieldsets
        return [
            (nazwa, opcje | {"fields": (*opcje["fields"], pole, "wymagaj_2fa")}),
            *reszta,
        ]

    # Pola, które zmienia wyłącznie superużytkownik. Dla pozostałych są tylko
    # do odczytu: nie trafiają do formularza, więc wartość przesłana POST-em
    # jest ignorowana, a dotychczasowa zostaje.
    POLA_TYLKO_DLA_SUPERUZYTKOWNIKA = ("is_staff", "is_superuser", "user_permissions")

    def get_readonly_fields(self, request, obj=None):
        readonly = (*super().get_readonly_fields(request, obj), "stan_2fa")
        if request.user.is_superuser:
            return readonly
        readonly += self.POLA_TYLKO_DLA_SUPERUZYTKOWNIKA
        if self._zakres_szerszy_niz_edytora(request, obj):
            readonly += ("accessible_uczelnie",)
        return readonly

    def _zakres_szerszy_niz_edytora(self, request, obj):
        """Konto ``obj`` ma dostęp do wszystkich uczelni (puste
        ``accessible_uczelnie``), a edytor tylko do części. Edytor nie może
        wtedy zmieniać zakresu uczelni konta — wybór którejkolwiek uczelni
        odebrałby mu dostęp do pozostałych."""
        return (
            obj is not None
            and obj.pk is not None
            and self._uczelnie_edytora(request.user) is not None
            and not obj.accessible_uczelnie.exists()
        )

    @staticmethod
    def _uczelnie_edytora(user):
        """Klucze uczelni, do których ``user`` ma dostęp, albo ``None`` —
        brak ograniczenia. Puste ``accessible_uczelnie`` znaczy dostęp do
        wszystkich uczelni (tak samo jak w ``SiteResolutionMiddleware``)."""
        return list(user.accessible_uczelnie.values_list("pk", flat=True)) or None

    def _ukryte_przed_edytorem(self, request, obj):
        """Grupy i uczelnie konta ``obj``, których edytor sam nie ma — nie
        widzi ich w formularzu, więc zapis musi je zachować. Słownik
        ``{nazwa pola: lista obiektów}``."""
        if request.user.is_superuser or obj is None or obj.pk is None:
            return {}
        ukryte = {
            "groups": list(obj.groups.exclude(pk__in=request.user.groups.values("pk")))
        }
        uczelnie = self._uczelnie_edytora(request.user)
        if uczelnie is not None:
            ukryte["accessible_uczelnie"] = list(
                obj.accessible_uczelnie.exclude(pk__in=uczelnie)
            )
        return ukryte

    def save_model(self, request, obj, form, change):
        # Autor wybrany ręcznie przez administratora kont to powiązanie
        # potwierdzone (chyba że w tym samym zapisie jawnie zmieniono pole).
        if "autor" in form.changed_data and "autor_potwierdzony" not in (
            form.changed_data
        ):
            obj.autor_potwierdzony = obj.autor_id is not None
        super().save_model(request, obj, form, change)
        if form.cleaned_data.get("wylacz_2fa"):
            from dwuskladnikowe.logika import wylacz

            wylacz(obj)
            self.message_user(
                request, "Wyłączono logowanie dwuskładnikowe.", messages.SUCCESS
            )

    def save_related(self, request, form, formsets, change):
        # Stan sprzed zapisu M2M: ``form.save_m2m()`` ustawi grupy i uczelnie
        # wyłącznie na te z formularza, a ten pokazuje tylko grupy/uczelnie
        # edytora. Pozostałe dopisujemy z powrotem.
        ukryte = self._ukryte_przed_edytorem(request, form.instance)
        super().save_related(request, form, formsets, change)
        for pole, obiekty in ukryte.items():
            if obiekty and pole in form.fields:
                getattr(form.instance, pole).add(*obiekty)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if obj is None or not self._pole_wylacz_2fa(request, obj):
            # Pole spoza modelu byłoby przyjmowane z POST-a także wtedy, gdy
            # formularz go nie pokazuje.
            form.base_fields.pop("wylacz_2fa", None)
        if request.user.is_superuser:
            return form
        self._ogranicz_przedstawiaj_w_pbn_jako(form, obj)
        ukryte = self._ukryte_przed_edytorem(request, obj)

        # Nie-superużytkownik nadaje tylko grupy i uczelnie, które sam ma.
        pole = form.base_fields.get("groups")
        if pole is not None:
            pole.queryset = pole.queryset.filter(
                pk__in=request.user.groups.values("pk")
            )
            self._dopisz_ukryte_do_pomocy(pole, ukryte.get("groups"))

        uczelnie = self._uczelnie_edytora(request.user)
        pole = form.base_fields.get("accessible_uczelnie")
        if pole is not None and uczelnie is not None:
            pole.queryset = pole.queryset.filter(pk__in=uczelnie)
            ukryte_uczelnie = ukryte.get("accessible_uczelnie")
            self._dopisz_ukryte_do_pomocy(pole, ukryte_uczelnie)
            # Pusta lista = dostęp do wszystkich uczelni, którego edytor nie
            # ma — nie może więc zostawić konta bez żadnej uczelni.
            pole.required = not ukryte_uczelnie
        return form

    @staticmethod
    def _dopisz_ukryte_do_pomocy(pole, obiekty):
        if not obiekty:
            return
        # Admin wyświetla ``help_text`` jako bezpieczny HTML, a nazwy grup
        # i uczelni wpisują użytkownicy — stąd ``format_html``.
        pole.help_text = format_html(
            "{} Pozostają bez zmian (nie masz ich sam, więc nie możesz ich "
            "nadawać ani odbierać): {}.",
            pole.help_text,
            ", ".join(str(o) for o in obiekty),
        )

    @staticmethod
    def _ogranicz_przedstawiaj_w_pbn_jako(form, obj):
        """Nie-superużytkownik nie może wskazać konta superużytkownika jako
        tożsamości PBN (``przedstawiaj_w_pbn_jako``) — wysyłałby do PBN jego
        tokenem. Bieżąca wartość edytowanego konta zostaje na liście, żeby
        zapis formularza bez zmiany tego pola nie kończył się błędem."""
        pole = form.base_fields.get("przedstawiaj_w_pbn_jako")
        if pole is None:
            return
        dozwolone = Q(is_superuser=False)
        if obj is not None and obj.przedstawiaj_w_pbn_jako_id is not None:
            dozwolone |= Q(pk=obj.przedstawiaj_w_pbn_jako_id)
        pole.queryset = pole.queryset.filter(dozwolone)

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.is_superuser and not request.user.is_superuser:
            return False
        return super().has_change_permission(request, obj)

    def get_deleted_objects(self, objs, request):
        deleted_objects, model_count, perms_needed, protected = (
            super().get_deleted_objects(objs, request)
        )
        if not request.user.is_superuser and any(
            getattr(o, "is_superuser", False) for o in objs
        ):
            # Zbiorcze usuwanie (akcja delete_selected) nie pyta o
            # has_delete_permission per obiekt — blokujemy je tutaj.
            perms_needed = set(perms_needed) | {"superużytkownik"}
        return deleted_objects, model_count, perms_needed, protected

    def has_delete_permission(self, request, obj=None):
        if obj is not None:
            if obj.is_superuser and not request.user.is_superuser:
                return False

            # Nie pozwól na usunięcie obecnego konta
            if obj == request.user:
                return False

            # Sprawdź przy kasowaniu konta 'admin' czy są jeszcze jakieś konta z
            # uprawnieniem admina, jeżeli nie, to nie pozwól na to:
            if not BppUser.objects.exclude(pk=obj.pk).exists():
                return False

        return super().has_delete_permission(request, obj)

    def lista_grup(self, row):
        return ", ".join([x.name for x in row.groups.all()])


try:
    admin.site.register(BppUser, BppUserAdmin)
except AlreadyRegistered:
    # W przypadku użycia django_microsoft_auth, formularz będzie już zarejestrowany (przez microsoft_auth),
    # stąd trzeba go od-rejestrować i nadpisać. Problem polega na tym, że gdy zostawimy formularz
    # microsoft_auth to zginie nam pole "Przedstawiaj w PBN jako"
    admin.site.unregister(BppUser)
    admin.site.register(BppUser, BppUserAdmin)


class BppGroupAdmin(GroupAdmin):
    """Grupy użytkowników są zarządzane przez system (``bpp.system.
    odtworz_grupy`` przy migracji), a role rozpoznawane są po nazwie grupy
    (np. „wprowadzanie danych”). W adminie grupy są więc tylko do podglądu
    — także dla superużytkownika: bez dodawania, usuwania i zmiany nazwy
    czy uprawnień. Przypisywanie grup kontom odbywa się w edycji konta."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


if admin.site.is_registered(Group):
    admin.site.unregister(Group)
admin.site.register(Group, BppGroupAdmin)


class SearchFormAdmin(admin.ModelAdmin):
    list_display = ["name", "owner", "public"]
    fields = ["name", "owner", "public", "data"]
    readonly_fields = ["data"]


SearchForm._meta.verbose_name = "formularz wyszukiwania"
SearchForm._meta.verbose_name_plural = "formularze wyszukiwania"
# Model pochodzi z pakietu multiseek: pole „owner” nie ma tam etykiety, więc
# w panelu wyświetlało się angielskie „Owner”. Nadajemy polskie nazwy kolumn.
for _pole, _etykieta in (
    ("name", "nazwa"),
    ("owner", "właściciel"),
    ("public", "publiczny"),
    ("data", "dane formularza (JSON)"),
):
    SearchForm._meta.get_field(_pole).verbose_name = _etykieta

admin.site.register(SearchForm, SearchFormAdmin)

from .constance_admin import *  # noqa
from .crossref_mapper import Crossref_Mapper_Admin  # noqa
from .oplaty_log import OplatyPublikacjiLogAdmin  # noqa
from .templates import TemplateAdmin  # noqa
from .zrodlo import ZrodloAdmin  # noqa
