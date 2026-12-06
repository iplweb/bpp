import logging

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.http import HttpResponseRedirect, JsonResponse
from django.urls import NoReverseMatch, path, reverse
from django.utils.html import format_html, strip_tags
from django.utils.translation import ngettext

from dspace_api.admin_mixins import moze_eksportowac_do_dspace
from dspace_api.links import (
    public_url_for_odpowiednik,
    public_url_for_sent,
    url_z_handle,
)
from dspace_api.models import (
    PEWNOSC,
    SPOSOB_DOPASOWANIA,
    Dopasowanie_DSpace,
    Mapowanie_DSpace,
    Odpowiednik_DSpace,
    Propozycja_Odpowiednika_DSpace,
    SentToDSpace,
)
from dspace_api.odpowiedniki import (
    KonfliktPropozycji,
    zastosuj_pewne,
    zastosuj_propozycje,
)
from dspace_api.tasks import wyszukaj_odpowiedniki_w_dspace

logger = logging.getLogger(__name__)


def _uczelnie_dostepne_dla(user):
    """Uczelnie, do których użytkownik ma dostęp w panelu administracyjnym.

    Superuser — wszystkie. Puste ``accessible_uczelnie`` oznacza brak
    ograniczenia (ta sama konwencja co w ``bpp.middleware.SiteResolutionMiddleware``)."""
    from bpp.models import Uczelnia

    qs = Uczelnia.objects.all()
    if user.is_superuser:
        return qs
    dostepne = user.accessible_uczelnie.values_list("pk", flat=True)
    if dostepne.exists():
        qs = qs.filter(pk__in=dostepne)
    return qs


@admin.register(Mapowanie_DSpace)
class Mapowanie_DSpaceAdmin(admin.ModelAdmin):
    list_display = ["uczelnia", "charakter_formalny", "collection_uuid", "opis"]
    list_filter = ["uczelnia"]
    autocomplete_fields = ["charakter_formalny"]
    search_fields = ["opis"]

    class Media:
        js = ("dspace_api/dspace_collection_picker.js",)

    # Feature A: jedna uczelnia → zawsze domyślna; wiele → uczelnia z requestu.
    def get_changeform_initial_data(self, request):
        data = super().get_changeform_initial_data(request)
        if "uczelnia" not in data:
            from bpp.models import Uczelnia

            uczelnia = Uczelnia.objects.get_for_request(request)
            if uczelnia is not None:
                data["uczelnia"] = uczelnia.pk
        return data

    # Feature B: pole collection_uuid jako combobox zasilany na żywo z DSpace.
    # Progressive enhancement — bez JS zostaje zwykłe pole tekstowe UUID.
    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "collection_uuid" and formfield is not None:
            formfield.widget.attrs.update(
                {
                    "class": "dspace-collection-picker",
                    "data-collections-url": reverse(
                        "admin:dspace_api_mapowanie_dspace_collections"
                    ),
                    "data-uczelnia-field": "id_uczelnia",
                }
            )
        return formfield

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "collections/",
                self.admin_site.admin_view(self.collections_json_view),
                name="dspace_api_mapowanie_dspace_collections",
            ),
        ]
        return custom + urls

    def collections_json_view(self, request):
        """Zwróć listę kolekcji DSpace wybranej uczelni jako JSON.

        Błędy (timeout/auth/sieć/brak konfiguracji) zwracamy jako ``error`` ze
        statusem 200 + pustą listą — JS pokazuje wtedy fallback do ręcznego
        wpisania UUID, zamiast traktować to jak twardy błąd HTTP.

        Wyjątki: użytkownik spoza grupy eksportu do DSpace (i nie superuser)
        → 403; uczelnia nieistniejąca lub spoza zakresu użytkownika → 404.
        W obu przypadkach nie nawiązujemy żadnego połączenia z DSpace."""
        if not moze_eksportowac_do_dspace(request.user):
            return JsonResponse(
                {"error": "Brak uprawnień.", "collections": []}, status=403
            )

        uczelnia_id = request.GET.get("uczelnia")
        if not uczelnia_id:
            return JsonResponse({"collections": []})

        from dspace_api.client import DSpaceClient

        uczelnia = None
        if uczelnia_id.isdigit():
            uczelnia = (
                _uczelnie_dostepne_dla(request.user).filter(pk=uczelnia_id).first()
            )
        if uczelnia is None:
            return JsonResponse(
                {"error": "Nie znaleziono uczelni.", "collections": []}, status=404
            )
        if not (uczelnia.dspace_api_endpoint or "").strip():
            return JsonResponse(
                {
                    "error": "Uczelnia nie ma skonfigurowanego adresu API DSpace.",
                    "collections": [],
                }
            )
        try:
            collections = DSpaceClient(uczelnia).fetch_collections()
        except Exception:
            logger.warning(
                "DSpace: pobranie listy kolekcji nie powiodło się dla uczelni %s",
                uczelnia_id,
                exc_info=True,
            )
            return JsonResponse(
                {
                    "error": "Nie udało się pobrać listy kolekcji z DSpace. "
                    "Wpisz UUID kolekcji ręcznie.",
                    "collections": [],
                }
            )
        return JsonResponse({"collections": collections})


@admin.register(SentToDSpace)
class SentToDSpaceAdmin(admin.ModelAdmin):
    list_display = [
        "object_id",
        "content_type",
        "uczelnia",
        "submitted_successfully",
        "dspace_uuid",
        "repozytorium_link",
        "last_updated_on",
    ]
    list_filter = ["submitted_successfully", "uczelnia"]
    search_fields = ["object_id", "exception"]
    readonly_fields = [
        "content_type",
        "object_id",
        "uczelnia",
        "dspace_uuid",
        "dspace_handle",
        "repozytorium_link",
        "bitstreams",
        "data_sent",
        "submitted_successfully",
        "submitted_at",
        "exception",
        "api_response_status",
        "last_updated_on",
    ]

    def has_add_permission(self, request):
        return False

    @admin.display(description="Zobacz w repozytorium")
    def repozytorium_link(self, obj):
        url = public_url_for_sent(obj)
        if not url:
            return "—"
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">🔗 Otwórz w repozytorium</a>',
            url,
        )


# --- Odpowiedniki w repozytorium (FD#658) -----------------------------------


def _link_do_rekordu_bpp(content_type, object_id, etykieta):
    """Link do formularza rekordu BPP w adminie."""
    try:
        url = reverse(
            f"admin:{content_type.app_label}_{content_type.model}_change",
            args=[object_id],
        )
    except NoReverseMatch:
        return etykieta
    return format_html('<a href="{}">{}</a>', url, etykieta)


def _link_do_repozytorium(url, etykieta):
    if not url:
        return "—"
    return format_html(
        '<a href="{}" target="_blank" rel="noopener">🔗 {}</a>', url, etykieta
    )


class _TylkoDostepneUczelnieMixin:
    """Ogranicza listę do uczelni, do których użytkownik ma dostęp."""

    uczelnia_lookup = "uczelnia"

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        return qs.filter(
            **{f"{self.uczelnia_lookup}__in": _uczelnie_dostepne_dla(request.user)}
        )


@admin.register(Odpowiednik_DSpace)
class Odpowiednik_DSpaceAdmin(_TylkoDostepneUczelnieMixin, admin.ModelAdmin):
    list_display = [
        "rekord_bpp",
        "uczelnia",
        "handle",
        "sposob",
        "repozytorium_link",
        "zmieniono",
    ]
    list_filter = ["uczelnia", "sposob"]
    search_fields = ["handle", "url"]
    fields = [
        "rekord_bpp",
        "uczelnia",
        "handle",
        "url",
        "dspace_uuid",
        "sposob",
        "repozytorium_link",
        "utworzono",
        "zmieniono",
    ]
    readonly_fields = [
        "rekord_bpp",
        "uczelnia",
        "sposob",
        "repozytorium_link",
        "utworzono",
        "zmieniono",
    ]

    def has_add_permission(self, request):
        # Odpowiedniki powstają z zatwierdzonych propozycji wyszukiwania.
        return False

    @admin.display(description="Rekord w BPP")
    def rekord_bpp(self, obj):
        rekord = obj.rekord
        etykieta = str(rekord) if rekord is not None else f"#{obj.object_id}"
        return _link_do_rekordu_bpp(obj.content_type, obj.object_id, etykieta)

    @admin.display(description="Zobacz w repozytorium")
    def repozytorium_link(self, obj):
        return _link_do_repozytorium(
            public_url_for_odpowiednik(obj), "Otwórz w repozytorium"
        )

    def save_model(self, request, obj, form, change):
        if change and form.changed_data:
            obj.sposob = SPOSOB_DOPASOWANIA.RECZNIE
        super().save_model(request, obj, form, change)


class Dopasowanie_DSpaceForm(forms.ModelForm):
    class Meta:
        model = Dopasowanie_DSpace
        fields = ["uczelnia"]

    def clean_uczelnia(self):
        uczelnia = self.cleaned_data["uczelnia"]
        if not (uczelnia.dspace_api_endpoint or "").strip():
            raise forms.ValidationError(
                "Ta uczelnia nie ma ustawionego adresu API DSpace (Uczelnia → "
                "DSpace → „Adres API DSpace”)."
            )
        return uczelnia


@admin.register(Dopasowanie_DSpace)
class Dopasowanie_DSpaceAdmin(_TylkoDostepneUczelnieMixin, admin.ModelAdmin):
    form = Dopasowanie_DSpaceForm
    list_display = [
        "utworzono",
        "uczelnia",
        "status",
        "postep",
        "pewne_czekaja",
        "prawdopodobne_czekaja",
        "bez_odpowiednika",
        "propozycje_link",
    ]
    list_filter = ["uczelnia", "status"]
    actions = ["zastosuj_pewne_action"]
    readonly_fields = [
        "uczelnia",
        "status",
        "utworzono",
        "zakonczono",
        "utworzyl",
        "postep",
        "pewne_czekaja",
        "prawdopodobne_czekaja",
        "bez_odpowiednika",
        "propozycje_link",
        "blad",
    ]

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return []
        return self.readonly_fields

    def get_fields(self, request, obj=None):
        if obj is None:
            return ["uczelnia"]
        return self.readonly_fields

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "uczelnia":
            kwargs["queryset"] = _uczelnie_dostepne_dla(request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_changeform_initial_data(self, request):
        data = super().get_changeform_initial_data(request)
        if "uczelnia" not in data:
            from bpp.models import Uczelnia

            uczelnia = Uczelnia.objects.get_for_request(request)
            if uczelnia is not None:
                data["uczelnia"] = uczelnia.pk
        return data

    def has_change_permission(self, request, obj=None):
        # Przebieg ogląda się, nie edytuje. Uprawnienie „change” zostaje na
        # liście (akcja „zastosuj pewne”), ale formularz jest tylko do odczytu.
        if obj is not None:
            return False
        return super().has_change_permission(request, obj)

    def save_model(self, request, obj, form, change):
        obj.utworzyl = request.user
        super().save_model(request, obj, form, change)
        pk = obj.pk
        transaction.on_commit(lambda: wyszukaj_odpowiedniki_w_dspace.delay(pk))

    def response_add(self, request, obj, post_url_continue=None):
        self.message_user(
            request,
            "Uruchomiono wyszukiwanie odpowiedników w repozytorium (w tle). "
            "Odśwież tę stronę, żeby zobaczyć postęp.",
            messages.SUCCESS,
        )
        return HttpResponseRedirect(
            reverse("admin:dspace_api_dopasowanie_dspace_changelist")
        )

    def _czekajace(self, obj, pewnosc):
        return obj.propozycje.filter(
            pewnosc=pewnosc, decyzja=Propozycja_Odpowiednika_DSpace.DECYZJA.CZEKA
        ).count()

    @admin.display(description="Postęp")
    def postep(self, obj):
        return f"{obj.sprawdzono} / {obj.do_sprawdzenia}"

    @admin.display(description="Pewne (czekają)")
    def pewne_czekaja(self, obj):
        return self._czekajace(obj, PEWNOSC.PEWNE)

    @admin.display(description="Prawdopodobne (czekają)")
    def prawdopodobne_czekaja(self, obj):
        return self._czekajace(obj, PEWNOSC.PRAWDOPODOBNE)

    @admin.display(description="Propozycje")
    def propozycje_link(self, obj):
        url = (
            reverse("admin:dspace_api_propozycja_odpowiednika_dspace_changelist")
            + f"?dopasowanie__id__exact={obj.pk}&decyzja__exact=czeka"
        )
        return format_html('<a href="{}">🔎 Przejrzyj propozycje</a>', url)

    @admin.action(
        description="Zastosuj wszystkie pewne dopasowania (zgodny DOI)",
        permissions=["change"],
    )
    def zastosuj_pewne_action(self, request, queryset):
        razem = 0
        for dopasowanie in queryset:
            razem += zastosuj_pewne(dopasowanie)
        self.message_user(
            request,
            f"Zapisano odpowiedniki w repozytorium dla {razem} "
            f"{ngettext('rekordu', 'rekordów', razem)}.",
            messages.SUCCESS,
        )


@admin.register(Propozycja_Odpowiednika_DSpace)
class Propozycja_Odpowiednika_DSpaceAdmin(
    _TylkoDostepneUczelnieMixin, admin.ModelAdmin
):
    uczelnia_lookup = "dopasowanie__uczelnia"
    list_display = [
        "rekord_bpp",
        "rok_bpp",
        "tytul_dspace",
        "rok_dspace",
        "doi_dspace",
        "repozytorium_link",
        "pewnosc",
        "decyzja",
    ]
    list_filter = ["pewnosc", "decyzja", "dopasowanie"]
    search_fields = ["tytul_bpp", "tytul_dspace", "handle", "doi_dspace"]
    list_select_related = ["dopasowanie__uczelnia", "content_type"]
    actions = ["zastosuj_action", "odrzuc_action"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        # Propozycji się nie edytuje — tylko zatwierdza albo odrzuca akcją.
        if obj is not None:
            return False
        return super().has_change_permission(request, obj)

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    @admin.display(description="Rekord w BPP", ordering="tytul_bpp")
    def rekord_bpp(self, obj):
        etykieta = strip_tags(obj.tytul_bpp) or f"#{obj.object_id}"
        return _link_do_rekordu_bpp(obj.content_type, obj.object_id, etykieta)

    @admin.display(description="Rekord w repozytorium")
    def repozytorium_link(self, obj):
        url = url_z_handle(obj.dopasowanie.uczelnia, obj.handle) or obj.url
        return _link_do_repozytorium(url, obj.handle or "otwórz")

    @admin.action(description="Zastosuj zaznaczone propozycje", permissions=["change"])
    def zastosuj_action(self, request, queryset):
        try:
            ile = zastosuj_propozycje(list(queryset.select_related("dopasowanie")))
        except KonfliktPropozycji as e:
            self.message_user(request, str(e), messages.ERROR)
            return
        self.message_user(
            request,
            f"Zapisano odpowiedniki w repozytorium dla {ile} "
            f"{ngettext('rekordu', 'rekordów', ile)}.",
            messages.SUCCESS,
        )

    @admin.action(description="Odrzuć zaznaczone propozycje", permissions=["change"])
    def odrzuc_action(self, request, queryset):
        ile = queryset.filter(
            decyzja=Propozycja_Odpowiednika_DSpace.DECYZJA.CZEKA
        ).update(decyzja=Propozycja_Odpowiednika_DSpace.DECYZJA.ODRZUCONO)
        self.message_user(request, f"Odrzucono propozycji: {ile}.", messages.SUCCESS)
