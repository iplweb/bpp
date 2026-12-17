from decimal import Decimal

from dal import autocomplete
from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db.models import DecimalField, ExpressionWrapper, F, Value
from django.db.models.functions import Coalesce
from django.http import (
    HttpResponseBadRequest,
    HttpResponseNotAllowed,
    HttpResponseRedirect,
)
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from import_export import resources

from bpp.admin.core import DynamicAdminFilterMixin
from bpp.admin.filters import (
    OrcidAutoraDyscyplinyObecnyFilter,
    PBN_UID_IDAutoraObecnyFilter,
)
from bpp.admin.helpers.djangoql import BppDjangoQLSearchMixin
from bpp.admin.xlsx_export.mixins import EksportDanychMixin
from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.kopiowanie_dyscyplin_autorow import przygotuj_kopie, zastosuj_kopie
from bpp.models import Autor, Autor_Dyscyplina
from ewaluacja_common.models import Rodzaj_Autora

SZABLON_KOPII = "admin/bpp/autor_dyscyplina/kopiuj_na_kolejny_rok.html"
SZABLON_LISTY_KOPII = "admin/bpp/autor_dyscyplina/_lista_do_utworzenia.html"
#: Ile wierszy listy w podglądzie pokazujemy naraz; listę „Zostaną
#: utworzone” doczytuje się sama po przewinięciu (htmx, ``intersect``).
MAKS_WIERSZY_PODGLADU = 200


def moze_kopiowac_dyscypliny(user):
    """„Kopiuj na kolejny rok”: superużytkownik i grupa „wprowadzanie danych”."""
    return user.is_active and (
        user.is_superuser or user.groups.filter(name=GR_WPROWADZANIE_DANYCH).exists()
    )


def _lista_id(tekst):
    """``"1,2,3"`` → ``[1, 2, 3]``; pusty tekst → ``None`` (bez zawężenia)."""
    if not tekst:
        return None
    return sorted({int(x) for x in tekst.split(",") if _liczba(x)})


def _liczba(tekst):
    # ``isdigit`` przepuszcza np. „²”, którego ``int()`` nie przyjmie.
    tekst = tekst.strip()
    return tekst.isascii() and tekst.isdigit()


class KopiujNaKolejnyRokForm(forms.Form):
    rok_zrodlowy = forms.IntegerField(
        label="Rok źródłowy", min_value=1900, max_value=2200
    )
    rok_docelowy = forms.IntegerField(
        label="Rok docelowy", min_value=1900, max_value=2200
    )
    rodzaje_autora = forms.ModelMultipleChoiceField(
        label="Rodzaje autora do skopiowania",
        queryset=Rodzaj_Autora.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Wybierz co najmniej jeden rodzaj autora."},
    )
    #: ID autorów rozdzielone przecinkami (akcja „Kopiuj zaznaczone…”);
    #: jedno pole zamiast tysięcy — limit ``DATA_UPLOAD_MAX_NUMBER_FIELDS``.
    autorzy = forms.CharField(required=False, widget=forms.HiddenInput)
    #: ID autorów odznaczonych na liście w podglądzie (wypełnia JS).
    wykluczeni = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rodzaje_autora"].label_from_instance = str
        if not self.is_bound and "rodzaje_autora" not in self.initial:
            self.initial["rodzaje_autora"] = list(
                Rodzaj_Autora.objects.values_list("pk", flat=True)
            )

    def _clean_lista_id(self, nazwa):
        tekst = self.cleaned_data.get(nazwa, "")
        if tekst and not all(_liczba(x) for x in tekst.split(",")):
            raise forms.ValidationError("Nieprawidłowa lista autorów.")
        return tekst

    def clean_autorzy(self):
        return self._clean_lista_id("autorzy")

    def clean_wykluczeni(self):
        return self._clean_lista_id("wykluczeni")

    def parametry_kopii(self):
        """Argumenty ``przygotuj_kopie``/``zastosuj_kopie`` z poprawnego
        formularza (bez lat). Wszystkie rodzaje zaznaczone = bez zawężenia,
        więc kopiują się też wiersze bez rodzaju autora."""
        wybrane = {r.pk for r in self.cleaned_data["rodzaje_autora"]}
        wszystkie = set(Rodzaj_Autora.objects.values_list("pk", flat=True))
        return {
            "autorzy": _lista_id(self.cleaned_data["autorzy"]),
            "rodzaje_autora": None if wybrane >= wszystkie else sorted(wybrane),
            "wykluczeni": _lista_id(self.cleaned_data["wykluczeni"]) or (),
        }

    def clean(self):
        dane = super().clean()
        zrodlowy, docelowy = dane.get("rok_zrodlowy"), dane.get("rok_docelowy")
        if zrodlowy is not None and zrodlowy == docelowy:
            self.add_error(
                "rok_docelowy", "Rok docelowy musi być różny od roku źródłowego."
            )
        return dane


class Autor_DyscyplinaResource(resources.ModelResource):
    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("autor")
            .prefetch_related("dyscyplina_naukowa", "subdyscyplina_naukowa")
        )

    def dehydrate_autor__pbn_uid_id(self, ad):
        if ad.autor.pbn_uid_id:
            return str(ad.autor.pbn_uid_id)
        return None

    class Meta:
        model = Autor_Dyscyplina

        fields = (
            "autor__nazwisko",
            "autor__imiona",
            "rok",
            "rodzaj_autora__skrot",
            "wymiar_etatu",
            "autor__pbn_uid_id",
            "autor__orcid",
            "autor__system_kadrowy_id",
            "dyscyplina_naukowa__nazwa",
            "dyscyplina_naukowa__kod",
            "procent_dyscypliny",
            "subdyscyplina_naukowa__nazwa",
            "subdyscyplina_naukowa__kod",
            "procent_subdyscypliny",
        )
        export_order = fields


class SumaProcentowFilter(admin.SimpleListFilter):
    """Custom filtr dla weryfikacji sumy procentów dyscypliny i subdyscypliny."""

    title = "suma procentów"
    parameter_name = "suma_procent"

    def lookups(self, request, model_admin):
        return (
            ("nieprawidlowa", "Suma != 100%"),
            ("prawidlowa", "Suma = 100%"),
            ("zero", "Suma = 0%"),
        )

    def queryset(self, request, queryset):
        from django.db.models import Q

        # Jeśli filtr nie jest aktywny, zwróć oryginalny queryset
        if self.value() is None:
            return queryset

        # Filtruj tylko autorów z jest_w_n=True LUB licz_sloty=True
        queryset = queryset.filter(
            Q(rodzaj_autora__jest_w_n=True) | Q(rodzaj_autora__licz_sloty=True)
        )

        # Annotate queryset z sumą procentów używając COALESCE dla NULL wartości
        qs = queryset.annotate(
            suma_procent=ExpressionWrapper(
                Coalesce(F("procent_dyscypliny"), Value(Decimal("0")))
                + Coalesce(F("procent_subdyscypliny"), Value(Decimal("0"))),
                output_field=DecimalField(),
            )
        )

        if self.value() == "nieprawidlowa":
            # Suma != 100 (z tolerancją 0.01 dla zaokrągleń)
            return qs.exclude(
                suma_procent__gte=Decimal("99.99"), suma_procent__lte=Decimal("100.01")
            )
        elif self.value() == "prawidlowa":
            # Suma = 100 (z tolerancją 0.01)
            return qs.filter(
                suma_procent__gte=Decimal("99.99"), suma_procent__lte=Decimal("100.01")
            )
        elif self.value() == "zero":
            # Suma = 0
            return qs.filter(suma_procent=Decimal("0"))

        return queryset


class Autor_DyscyplinaForm(forms.ModelForm):
    autor = forms.ModelChoiceField(
        queryset=Autor.objects.all(),
        widget=autocomplete.ModelSelect2(url="bpp:autor-autocomplete"),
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


class Autor_DyscyplinaAdmin(
    DynamicAdminFilterMixin,
    BppDjangoQLSearchMixin,
    EksportDanychMixin,
    admin.ModelAdmin,
):
    djangoql_completion_enabled_by_default = True
    djangoql_completion = True

    max_allowed_export_items = 10000

    resource_classes = [Autor_DyscyplinaResource]
    form = Autor_DyscyplinaForm

    # Bez tego każdy wiersz listy odpytuje osobno autor/rodzaj_autora/
    # dyscyplina_naukowa/subdyscyplina_naukowa (kolumny FK w list_display) oraz
    # obj.autor w metodach orcid/pbn_uid_id — ~5 zapytań × 100 wierszy/stronę.
    list_select_related = [
        "autor",
        "rodzaj_autora",
        "dyscyplina_naukowa",
        "subdyscyplina_naukowa",
    ]

    list_filter = [
        "rok",
        "dyscyplina_naukowa",
        "subdyscyplina_naukowa",
        "rodzaj_autora",
        "wymiar_etatu",
        SumaProcentowFilter,
        OrcidAutoraDyscyplinyObecnyFilter,
        PBN_UID_IDAutoraObecnyFilter,
    ]
    list_display = [
        "autor",
        "link_do_autora",
        "rok",
        "rodzaj_autora",
        "wymiar_etatu",
        "pbn_uid_id",
        "orcid",
        "dyscyplina_naukowa",
        "procent_dyscypliny",
        "subdyscyplina_naukowa",
        "procent_subdyscypliny",
    ]
    ordering = ("autor", "rok")

    import_export_change_list_template = "admin/bpp/autor_dyscyplina/change_list.html"
    actions = ["kopiuj_zaznaczone_na_kolejny_rok"]

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context["moze_kopiowac_dyscypliny"] = moze_kopiowac_dyscypliny(
            request.user
        )
        return super().changelist_view(request, extra_context)

    def get_actions(self, request):
        actions = super().get_actions(request)
        if not moze_kopiowac_dyscypliny(request.user):
            actions.pop("kopiuj_zaznaczone_na_kolejny_rok", None)
        return actions

    def get_urls(self):
        return [
            path(
                "kopiuj-na-kolejny-rok/",
                self.admin_site.admin_view(self.kopiuj_na_kolejny_rok_view),
                name="bpp_autor_dyscyplina_kopiuj_na_kolejny_rok",
            ),
            path(
                "kopiuj-na-kolejny-rok/lista/",
                self.admin_site.admin_view(self.kopiuj_lista_view),
                name="bpp_autor_dyscyplina_kopiuj_na_kolejny_rok_lista",
            ),
            *super().get_urls(),
        ]

    @admin.action(description="📋 Kopiuj zaznaczone na kolejny rok")
    def kopiuj_zaznaczone_na_kolejny_rok(self, request, queryset):
        """Zawężenie kopii do autorów zaznaczonych wierszy — prowadzi do tego
        samego formularza i podglądu co przycisk na liście."""
        if not moze_kopiowac_dyscypliny(request.user):
            raise PermissionDenied
        lata = sorted(set(queryset.values_list("rok", flat=True)))
        autorzy = sorted(set(queryset.values_list("autor_id", flat=True)))
        rok_zrodlowy = lata[0] if len(lata) == 1 else timezone.now().year
        form = KopiujNaKolejnyRokForm(
            initial={
                "rok_zrodlowy": rok_zrodlowy,
                "rok_docelowy": rok_zrodlowy + 1,
                "autorzy": ",".join(str(x) for x in autorzy),
            }
        )
        return self._kopiuj_odpowiedz(request, form, liczba_autorow=len(autorzy))

    def _kopiuj_odpowiedz(self, request, form, plan=None, liczba_autorow=None):
        context = {
            **self.admin_site.each_context(request),
            "title": "📋 Kopiuj na kolejny rok",
            "opts": self.model._meta,
            "form": form,
            "plan": plan,
            "liczba_autorow": liczba_autorow,
            "maks_wierszy": MAKS_WIERSZY_PODGLADU,
            "url_formularza": reverse(
                "admin:bpp_autor_dyscyplina_kopiuj_na_kolejny_rok"
            ),
        }
        if plan is not None:
            context.update(self._kontekst_listy(plan, od=0))
            if form.is_valid():
                context["wybrane_rodzaje"] = ", ".join(
                    r.skrot for r in form.cleaned_data["rodzaje_autora"]
                )
            context["rozbieznosci_pokaz"] = plan.rozbieznosci[:MAKS_WIERSZY_PODGLADU]
            context["rozbieznosci_reszta"] = max(
                0, len(plan.rozbieznosci) - MAKS_WIERSZY_PODGLADU
            )
        return TemplateResponse(request, SZABLON_KOPII, context)

    @staticmethod
    def _kontekst_listy(plan, od, wykluczeni=()):
        do = od + MAKS_WIERSZY_PODGLADU
        return {
            "do_utworzenia_pokaz": plan.do_utworzenia[od:do],
            "do_utworzenia_od": do,
            "do_utworzenia_reszta": max(0, len(plan.do_utworzenia) - do),
            "wykluczeni": set(wykluczeni),
            "url_listy": reverse(
                "admin:bpp_autor_dyscyplina_kopiuj_na_kolejny_rok_lista"
            ),
        }

    def kopiuj_lista_view(self, request):
        """Kolejna porcja listy „Zostaną utworzone” w podglądzie (htmx POST
        z polami formularza podglądu + ``od``). Nic nie zapisuje."""
        if not moze_kopiowac_dyscypliny(request.user):
            raise PermissionDenied
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        form = KopiujNaKolejnyRokForm(request.POST)
        od = request.POST.get("od", "")
        if not form.is_valid() or not _liczba(od):
            return HttpResponseBadRequest("Nieprawidłowe parametry podglądu.")
        parametry = form.parametry_kopii()
        # Odznaczeni zostają na liście (z pustym polem wyboru) — inaczej
        # przesunęłyby się porcje listy.
        wykluczeni = parametry.pop("wykluczeni")
        plan = przygotuj_kopie(
            form.cleaned_data["rok_zrodlowy"],
            form.cleaned_data["rok_docelowy"],
            **parametry,
        )
        return TemplateResponse(
            request,
            SZABLON_LISTY_KOPII,
            self._kontekst_listy(plan, od=int(od), wykluczeni=wykluczeni),
        )

    def kopiuj_na_kolejny_rok_view(self, request):
        """Formularz → podgląd (bez zapisu) → „Zastosuj” (jedna transakcja)."""
        if not moze_kopiowac_dyscypliny(request.user):
            raise PermissionDenied

        if request.method != "POST":
            rok = timezone.now().year
            form = KopiujNaKolejnyRokForm(
                initial={"rok_zrodlowy": rok, "rok_docelowy": rok + 1}
            )
            return self._kopiuj_odpowiedz(request, form)

        form = KopiujNaKolejnyRokForm(request.POST)
        if not form.is_valid():
            autorzy = _lista_id(request.POST.get("autorzy", ""))
            return self._kopiuj_odpowiedz(
                request,
                form,
                liczba_autorow=len(autorzy) if autorzy is not None else None,
            )

        zrodlowy = form.cleaned_data["rok_zrodlowy"]
        docelowy = form.cleaned_data["rok_docelowy"]
        parametry = form.parametry_kopii()
        autorzy = parametry["autorzy"]
        liczba_autorow = len(autorzy) if autorzy is not None else None

        if "zastosuj" not in request.POST:
            # Podgląd zawsze od pełnej listy: odznaczenia liczą się dopiero
            # przy „Zastosuj”.
            parametry["wykluczeni"] = ()
            plan = przygotuj_kopie(zrodlowy, docelowy, **parametry)
            return self._kopiuj_odpowiedz(
                request, form, plan=plan, liczba_autorow=liczba_autorow
            )

        wynik = zastosuj_kopie(zrodlowy, docelowy, user=request.user, **parametry)
        plan = wynik.plan
        komunikat = (
            f"Skopiowano powiązania autor-dyscyplina z roku {zrodlowy} na rok "
            f"{docelowy}: utworzono {wynik.utworzono}"
        )
        if plan.identyczne:
            komunikat += (
                f", pominięto {len(plan.identyczne)} (w roku {docelowy} już są "
                f"identyczne)"
            )
        if parametry["wykluczeni"]:
            komunikat += (
                f", pominięto {len(parametry['wykluczeni'])} odznaczonych w podglądzie"
            )
        if plan.rozbieznosci:
            komunikat += (
                f", pominięto {len(plan.rozbieznosci)} rozbieżnych (w roku "
                f"{docelowy} są inne dane — nie zostały zmienione)"
            )
        komunikat += "."
        if wynik.prac_do_przeliczenia:
            komunikat += (
                f" Prace z roku {docelowy} tych autorów "
                f"({wynik.prac_do_przeliczenia}) przeliczą się w tle."
            )
        komunikat += (
            " Sprawdź zmiany w oświadczeniach pracowników albo wykonaj import "
            "z POL-on za nowy rok — poprawi różnice."
        )
        self.message_user(
            request,
            komunikat,
            messages.SUCCESS if wynik.utworzono else messages.WARNING,
        )
        url = reverse("admin:bpp_autor_dyscyplina_changelist")
        return HttpResponseRedirect(f"{url}?rok={docelowy}")

    def get_readonly_fields(self, request, obj=None):
        ret = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            # Na formularzu zmiany pokaż link do autora tuż pod polem "autor".
            ret.append("link_do_autora")
        return ret

    def get_fields(self, request, obj=None):
        fields = [f for f in super().get_fields(request, obj) if f != "link_do_autora"]
        if obj is not None and "autor" in fields:
            fields.insert(fields.index("autor") + 1, "link_do_autora")
        return fields

    @admin.display(description="Link do autora")
    def link_do_autora(self, obj):
        if obj is None or obj.autor_id is None:
            return "-"
        url = reverse("admin:bpp_autor_change", args=[obj.autor_id])
        return format_html('<a href="{}">👤 przejdź do autora</a>', url)

    def orcid(self, obj):
        return obj.autor.orcid

    orcid.admin_order_field = "autor__orcid"

    def pbn_uid_id(self, obj):
        return obj.autor.pbn_uid_id

    pbn_uid_id.admin_order_field = "autor__pbn_uid_id"
    pbn_uid_id.short_description = "PBN UID autora"


admin.site.register(Autor_Dyscyplina, Autor_DyscyplinaAdmin)
