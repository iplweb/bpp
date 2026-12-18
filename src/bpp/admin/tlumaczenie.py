"""Tłumaczenia tekstów interfejsu wpisywane w panelu (FD 669).

Lista z wyszukiwaniem i filtrem „aktywne”, akcje włącz/wyłącz, podpowiedzi
tekstów źródłowych z katalogu ``locale/en`` (z obecnym tłumaczeniem) i widok
„Teksty bez tłumaczenia angielskiego” z przyciskiem „Dodaj tłumaczenie”.
"""

from urllib.parse import urlencode

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.urls import path, reverse

from bpp import tlumaczenia_z_bazy
from bpp.models import Tlumaczenie

POMOC = (
    "Własne tłumaczenia angielskie TEKSTÓW INTERFEJSU (napisy, przyciski, "
    "komunikaty), które mają pierwszeństwo przed tłumaczeniem wbudowanym. "
    "Nie dotyczą danych z bazy — tytułów prac, nazw jednostek czy źródeł; "
    "angielskie nazwy słowników wpisuje się w zakładkach „Wersja angielska” "
    "tych słowników. Zmiana jest widoczna na stronie po kilku sekundach."
)


class TlumaczenieForm(forms.ModelForm):
    class Meta:
        model = Tlumaczenie
        fields = [
            "tekst_zrodlowy",
            "kontekst",
            "tlumaczenie_en",
            "tlumaczenie_en_mnoga",
            "aktywne",
        ]
        widgets = {
            "tekst_zrodlowy": forms.TextInput(
                attrs={"list": "bpp-teksty-katalogu", "size": 100}
            ),
            "tlumaczenie_en": forms.Textarea(attrs={"rows": 3}),
            "tlumaczenie_en_mnoga": forms.Textarea(attrs={"rows": 2}),
        }


def _skrot(tekst, dlugosc=90):
    return tekst if len(tekst) <= dlugosc else tekst[: dlugosc - 1] + "…"


@admin.register(Tlumaczenie)
class TlumaczenieAdmin(admin.ModelAdmin):
    form = TlumaczenieForm
    list_display = [
        "tekst_skrot",
        "kontekst",
        "tlumaczenie_skrot",
        "aktywne",
        "zmieniono",
    ]
    list_filter = ["aktywne"]
    search_fields = ["tekst_zrodlowy", "tlumaczenie_en", "kontekst"]
    readonly_fields = ["tlumaczenie_wbudowane", "utworzono", "zmieniono"]
    fields = [
        "tekst_zrodlowy",
        "kontekst",
        "tlumaczenie_wbudowane",
        "tlumaczenie_en",
        "tlumaczenie_en_mnoga",
        "aktywne",
        "utworzono",
        "zmieniono",
    ]
    actions = ["wlacz", "wylacz"]
    change_list_template = "admin/bpp/tlumaczenie/change_list.html"
    change_form_template = "admin/bpp/tlumaczenie/change_form.html"

    @admin.display(description="tekst źródłowy", ordering="tekst_zrodlowy")
    def tekst_skrot(self, obj):
        return _skrot(obj.tekst_zrodlowy)

    @admin.display(description="tłumaczenie angielskie")
    def tlumaczenie_skrot(self, obj):
        return _skrot(obj.tlumaczenie_en)

    @admin.display(description="Obecne tłumaczenie wbudowane")
    def tlumaczenie_wbudowane(self, obj):
        if obj is None or not obj.tekst_zrodlowy:
            return "—"
        wbudowane = tlumaczenia_z_bazy.tlumaczenie_z_katalogu(
            obj.tekst_zrodlowy, obj.kontekst
        )
        return wbudowane or "(brak — tekst wyświetla się po polsku)"

    def _zmien_aktywne(self, request, queryset, aktywne):
        liczba = queryset.update(aktywne=aktywne)
        # ``update`` nie wysyła sygnałów — unieważniamy ręcznie.
        tlumaczenia_z_bazy.uniewaznij()
        self.message_user(
            request,
            f"Zmieniono tłumaczeń: {liczba}.",
            messages.SUCCESS,
        )

    @admin.action(description="Włącz zaznaczone tłumaczenia")
    def wlacz(self, request, queryset):
        self._zmien_aktywne(request, queryset, True)

    @admin.action(description="Wyłącz zaznaczone tłumaczenia")
    def wylacz(self, request, queryset):
        self._zmien_aktywne(request, queryset, False)

    def get_urls(self):
        return [
            path(
                "bez-tlumaczenia/",
                self.admin_site.admin_view(self.bez_tlumaczenia_view),
                name="bpp_tlumaczenie_bez_tlumaczenia",
            ),
            *super().get_urls(),
        ]

    def _kontekst_pomocy(self, extra_context):
        extra_context = extra_context or {}
        extra_context["pomoc_tlumaczen"] = POMOC
        return extra_context

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, self._kontekst_pomocy(extra_context))

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        extra_context = self._kontekst_pomocy(extra_context)
        extra_context["teksty_katalogu"] = tlumaczenia_z_bazy.wpisy_katalogu()
        return super().changeform_view(request, object_id, form_url, extra_context)

    def bez_tlumaczenia_view(self, request):
        """Teksty z katalogu ``locale/en`` bez tłumaczenia angielskiego."""
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        wszystkie = request.GET.get("wszystkie") == "1"
        szukaj = (request.GET.get("q") or "").strip().lower()
        z_panelu = {
            (t, k): pk
            for pk, t, k in Tlumaczenie.objects.values_list(
                "pk", "tekst_zrodlowy", "kontekst"
            )
        }
        dodaj = reverse("admin:bpp_tlumaczenie_add")
        wiersze = []
        widziane = set()
        for wpis in tlumaczenia_z_bazy.wpisy_katalogu():
            klucz = (wpis.tekst, wpis.kontekst)
            if klucz in widziane:
                continue
            widziane.add(klucz)
            if not wszystkie and wpis.przetlumaczony:
                continue
            if szukaj and szukaj not in wpis.tekst.lower():
                continue
            pk = z_panelu.get(klucz)
            wiersze.append(
                {
                    "wpis": wpis,
                    "zmien": (
                        reverse("admin:bpp_tlumaczenie_change", args=(pk,))
                        if pk
                        else None
                    ),
                    "dodaj": dodaj
                    + "?"
                    + urlencode(
                        {"tekst_zrodlowy": wpis.tekst, "kontekst": wpis.kontekst}
                    ),
                }
            )
        kontekst = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Teksty bez tłumaczenia angielskiego",
            "wiersze": wiersze,
            "wszystkie": wszystkie,
            "szukaj": request.GET.get("q", ""),
            "pomoc_tlumaczen": POMOC,
            "moze_dodawac": self.has_add_permission(request),
        }
        return TemplateResponse(
            request, "admin/bpp/tlumaczenie/bez_tlumaczenia.html", kontekst
        )
