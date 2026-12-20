import reversion
from dal import autocomplete
from django import forms
from django.contrib import admin, messages
from django.db.models import Count
from django.utils.html import format_html
from reversion_compare.admin import CompareVersionAdmin

from bpp.admin.helpers.djangoql import BppDjangoQLSearchMixin
from bpp.admin.helpers.wersje import HistoriaWersjiMixin

from .forms import AutorForm, AutorzyFormSet, KolekcjaForm, LinkForm, NagrodaForm
from .forms import Osiagniecie_ArtystyczneForm as _FormularzPolon
from .models import (
    Kraj,
    Osiagniecie_Artystyczne,
    Osiagniecie_Artystyczne_Autor,
    Osiagniecie_Artystyczne_Kolekcja,
    Osiagniecie_Artystyczne_Link,
    Osiagniecie_Artystyczne_Nagroda,
    Rodzaj_Osiagniecia,
    StatusOsiagniecia,
    Typ_Osiagniecia,
    Zasieg_Osiagniecia,
)
from .powiadomienia import powiadom_zglaszajacego

#: Status po zmianie → szablon e-maila do zgłaszającego.
SZABLONY_ZMIANY_STATUSU = {
    StatusOsiagniecia.ZAAKCEPTOWANE: "osiagniecie_artystyczne_zaakceptowane",
    StatusOsiagniecia.ZWROCONE: "osiagniecie_artystyczne_zwrocone",
    StatusOsiagniecia.ODRZUCONE: "osiagniecie_artystyczne_odrzucone",
}


class AdminAutorForm(AutorForm):
    class Meta(AutorForm.Meta):
        fields = ["autor", "kolejnosc", "typ_autora", "dyscyplina", "data_oswiadczenia"]
        widgets = {
            "autor": autocomplete.ModelSelect2(url="bpp:autor-autocomplete"),
        }


class AutorInline(admin.TabularInline):
    model = Osiagniecie_Artystyczne_Autor
    form = AdminAutorForm
    formset = AutorzyFormSet
    extra = 0
    min_num = 1


class NagrodaInline(admin.StackedInline):
    model = Osiagniecie_Artystyczne_Nagroda
    form = NagrodaForm
    extra = 0


class KolekcjaInline(admin.TabularInline):
    model = Osiagniecie_Artystyczne_Kolekcja
    form = KolekcjaForm
    extra = 0


class LinkInline(admin.TabularInline):
    model = Osiagniecie_Artystyczne_Link
    form = LinkForm
    extra = 0


class Osiagniecie_ArtystyczneAdminForm(_FormularzPolon):
    class Meta(_FormularzPolon.Meta):
        fields = [
            *_FormularzPolon.Meta.fields,
            "status",
            "przyczyna_zwrotu",
            "uwagi_zglaszajacego",
        ]

    def clean(self):
        dane = super().clean()
        if (
            dane.get("status")
            in (
                StatusOsiagniecia.ZWROCONE,
                StatusOsiagniecia.ODRZUCONE,
            )
            and not (dane.get("przyczyna_zwrotu") or "").strip()
        ):
            self.add_error(
                "przyczyna_zwrotu",
                "Napisz zgłaszającemu, co poprawić albo dlaczego zgłoszenie "
                "nie zostało przyjęte — ten tekst dostanie e-mailem.",
            )
        return dane


@admin.register(Osiagniecie_Artystyczne)
class Osiagniecie_ArtystyczneAdmin(
    BppDjangoQLSearchMixin, HistoriaWersjiMixin, CompareVersionAdmin
):
    djangoql_completion_enabled_by_default = False
    djangoql_completion = True

    form = Osiagniecie_ArtystyczneAdminForm
    inlines = [AutorInline, NagrodaInline, KolekcjaInline, LinkInline]

    list_display = [
        "tytul",
        "pierwszy_autor",
        "rok_realizacji",
        "rok_upublicznienia",
        "rodzaj",
        "status",
        "widoczne_publicznie",
        "zglosil",
        "ostatnio_zmieniony",
    ]
    list_filter = [
        "status",
        "widoczne_publicznie",
        "dyscyplina",
        "zasieg",
        "rok_realizacji",
        "rok_upublicznienia",
    ]
    search_fields = [
        "tytul",
        "charakterystyka",
        "autorzy_set__autor__nazwisko",
        "nagrody__nazwa_konkursu",
    ]
    readonly_fields = [
        "zglosil",
        "utworzono",
        "ostatnio_zmieniony",
        "link_do_strony",
        "polon_id",
        "polon_wersja",
    ]
    actions = ["zaakceptuj", "pokaz_publicznie", "ukryj_publicznie"]

    fieldsets = (
        (
            "Zgłoszenie",
            {
                "fields": (
                    "status",
                    "przyczyna_zwrotu",
                    "uwagi_zglaszajacego",
                    "zglosil",
                    "utworzono",
                    "ostatnio_zmieniony",
                    "link_do_strony",
                ),
            },
        ),
        (
            "Osiągnięcie (formularz POL-on)",
            {
                "fields": (
                    "tytul",
                    "dyscyplina",
                    "rodzaj",
                    "typ",
                    ("rok_realizacji", "kraj_realizacji"),
                    ("rok_upublicznienia", "kraj_upublicznienia"),
                    "zasieg",
                    "nazwa_wydawcy",
                    "charakterystyka",
                    "widoczne_publicznie",
                ),
            },
        ),
        (
            "POL-on (przyszła wysyłka — obecnie nieużywane)",
            {
                "classes": ("grp-collapse grp-closed",),
                "fields": ("polon_id", "polon_wersja"),
            },
        ),
    )

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("rodzaj", "zglosil")
            .prefetch_related("autorzy_set__autor")
        )

    @admin.display(description="Pierwszy autor")
    def pierwszy_autor(self, obj):
        autorzy = list(obj.autorzy_set.all())
        if not autorzy:
            return ""
        return str(autorzy[0].autor) + (" i in." if len(autorzy) > 1 else "")

    @admin.display(description="Strona osiągnięcia")
    def link_do_strony(self, obj):
        if not obj.pk:
            return ""
        return format_html('<a href="{}">🔗 otwórz</a>', obj.get_absolute_url())

    def save_model(self, request, obj, form, change):
        # Na żądaniu, nie na instancji admina (ta jest wspólna dla wątków).
        if change and "status" in form.changed_data:
            request._oa_poprzedni_status = form.initial.get("status")
        super().save_model(request, obj, form, change)

    def response_change(self, request, obj):
        # Po zapisie inline'ów (autorzy są już w bazie) — powiadom zgłaszającego.
        self._powiadom_po_zmianie_statusu(request, obj)
        return super().response_change(request, obj)

    def _powiadom_po_zmianie_statusu(self, request, obj):
        poprzedni = getattr(request, "_oa_poprzedni_status", None)
        if poprzedni is None or poprzedni == obj.status:
            return
        szablon = SZABLONY_ZMIANY_STATUSU.get(obj.status)
        if szablon is None or obj.zglosil_id is None:
            return
        self._komunikat_o_powiadomieniu(
            request, obj, powiadom_zglaszajacego(request, obj, szablon)
        )

    def _komunikat_o_powiadomieniu(self, request, obj, wynik):
        if wynik is None:
            messages.warning(
                request,
                f"Zgłaszający „{obj}” nie ma adresu e-mail — przekaż mu "
                "informację inną drogą.",
            )
        elif wynik:
            messages.info(
                request, f"Zgłaszający ({obj.zglosil.email}) dostał e-mail o zmianie."
            )
        else:
            messages.warning(
                request,
                "Nie udało się wysłać e-maila do zgłaszającego — "
                "przekaż mu informację inną drogą.",
            )

    def _zapisz_z_historia(self, request, obj, komentarz, **zmiany):
        """Zmiana akcją masową — z wersją w historii rekordu (FD#587)."""
        for pole, wartosc in zmiany.items():
            setattr(obj, pole, wartosc)
        with reversion.create_revision():
            reversion.set_user(request.user)
            reversion.set_comment(komentarz)
            obj.save()

    @admin.action(
        description="Zaakceptuj zaznaczone zgłoszenia", permissions=["change"]
    )
    def zaakceptuj(self, request, queryset):
        liczba = 0
        for obj in queryset.exclude(status=StatusOsiagniecia.ZAAKCEPTOWANE):
            self._zapisz_z_historia(
                request,
                obj,
                "Zaakceptowano (akcja masowa).",
                status=StatusOsiagniecia.ZAAKCEPTOWANE,
            )
            if obj.zglosil_id is not None:
                wynik = powiadom_zglaszajacego(
                    request, obj, SZABLONY_ZMIANY_STATUSU[obj.status]
                )
                self._komunikat_o_powiadomieniu(request, obj, wynik)
            liczba += 1
        self.message_user(request, f"Zaakceptowano zgłoszeń: {liczba}.")

    @admin.action(
        description="Pokazuj publicznie na stronie autora", permissions=["change"]
    )
    def pokaz_publicznie(self, request, queryset):
        for obj in queryset.filter(widoczne_publicznie=False):
            self._zapisz_z_historia(
                request,
                obj,
                "Widoczne publicznie (akcja masowa).",
                widoczne_publicznie=True,
            )

    @admin.action(
        description="Ukryj na publicznej stronie autora", permissions=["change"]
    )
    def ukryj_publicznie(self, request, queryset):
        for obj in queryset.filter(widoczne_publicznie=True):
            self._zapisz_z_historia(
                request,
                obj,
                "Ukryte na stronie autora (akcja masowa).",
                widoczne_publicznie=False,
            )


class SlownikAdmin(admin.ModelAdmin):
    list_display = ["nazwa", "kod", "aktualny"]
    list_filter = ["aktualny"]
    search_fields = ["nazwa", "kod"]

    def get_readonly_fields(self, request, obj=None):
        # Kod z POL-on jest kluczem aktualizacji słownika — nie zmieniamy go.
        if obj is not None and obj.kod:
            return ["kod"]
        return []


@admin.register(Rodzaj_Osiagniecia)
class Rodzaj_OsiagnieciaAdmin(SlownikAdmin):
    list_display = ["nazwa", "kod", "kod_dyscypliny_polon", "liczba_typow", "aktualny"]
    list_filter = ["aktualny", "kod_dyscypliny_polon"]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_liczba_typow=Count("typy"))

    @admin.display(description="Typy", ordering="_liczba_typow")
    def liczba_typow(self, obj):
        return obj._liczba_typow


class Typ_OsiagnieciaForm(forms.ModelForm):
    class Meta:
        model = Typ_Osiagniecia
        fields = ["kod", "nazwa", "rodzaj", "aktualny"]


@admin.register(Typ_Osiagniecia)
class Typ_OsiagnieciaAdmin(SlownikAdmin):
    form = Typ_OsiagnieciaForm
    list_display = ["nazwa", "kod", "rodzaj", "aktualny"]
    list_filter = ["aktualny", "rodzaj__kod_dyscypliny_polon"]
    list_select_related = ["rodzaj"]
    autocomplete_fields = ["rodzaj"]


@admin.register(Zasieg_Osiagniecia)
class Zasieg_OsiagnieciaAdmin(SlownikAdmin):
    pass


@admin.register(Kraj)
class KrajAdmin(SlownikAdmin):
    pass
