import logging
from urllib.parse import urlparse

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.template.response import TemplateResponse
from django.urls import NoReverseMatch, path, reverse
from django.utils import timezone
from django.utils.html import format_html, strip_tags
from django.utils.http import urlencode
from django.utils.translation import ngettext

from bpp.admin.xlsx_export.mixins import EksportDanychMixin
from bpp.util.ssrf import waliduj_url_integracji
from dspace_api.admin_mixins import moze_eksportowac_do_dspace
from dspace_api.links import (
    public_url_for_odpowiednik,
    public_url_for_sent,
    url_z_handle,
)
from dspace_api.models import (
    PEWNOSC,
    SPOSOB_DOPASOWANIA,
    ZAWIESZONY_PO,
    Dopasowanie_DSpace,
    Mapowanie_DSpace,
    Odpowiednik_DSpace,
    Propozycja_Odpowiednika_DSpace,
    Przeliczenie_Kolekcji_DSpace,
    Regula_Kolekcji_DSpace,
    SentToDSpace,
)
from dspace_api.odpowiedniki import (
    KonfliktPropozycji,
    zastosuj_pewne,
    zastosuj_propozycje,
)
from dspace_api.polaczenie import adres_ip_dspace
from dspace_api.tasks import (
    przelicz_kolekcje_wyslanych,
    wyszukaj_odpowiedniki_w_dspace,
)
from dspace_api.wyszukiwanie import normalizuj_adres_api_dspace, sprawdz_api_dspace
from dspace_api.xlsx_propozycji import Propozycja_Odpowiednika_DSpaceResource

OPIS_WYSZUKIWANIA = (
    "Automat przeszukuje publiczne API repozytorium DSpace uczelni i dla "
    "każdej pracy z BPP, która nie ma jeszcze linku do repozytorium, szuka "
    "odpowiednika: najpierw po DOI, potem po tytule i roku. Gdy repozytorium "
    "jest małe w porównaniu z BPP, automat pobiera je w całości (po 100 "
    "pozycji na zapytanie) i porównuje z rekordami BPP na miejscu — wynik "
    "jest ten sam, a zapytań dużo mniej. Repozytorium jest tylko czytane — nic w nim nie zmieniamy, nie trzeba też loginu ani "
    "hasła. Wynikiem są propozycje: pewne (zgodny DOI) i prawdopodobne "
    "(zgodny tytuł i rok), które zatwierdzasz albo odrzucasz. Link do "
    "repozytorium pojawia się na stronie pracy dopiero po zatwierdzeniu "
    "propozycji. Pojedynczy link wpiszesz też ręcznie w formularzu pracy, "
    "w sekcji „Repozytorium DSpace”."
)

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


class _KolekcjaDSpacePickerMixin:
    """Uczelnia domyślna + pole ``collection_uuid`` jako lista kolekcji
    pobierana na żywo z DSpace (wspólne dla mapowań i reguł kolekcji)."""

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
                    "data-nazwa-field": "id_nazwa_kolekcji",
                }
            )
        return formfield

    def save_model(self, request, obj, form, change):
        from dspace_api.kolekcje import uzupelnij_nazwe_kolekcji

        if (
            "collection_uuid" in form.changed_data
            and "nazwa_kolekcji" not in form.changed_data
        ):
            # Zmieniono kolekcję, a nazwa została po poprzedniej.
            obj.nazwa_kolekcji = ""
        uzupelnij_nazwe_kolekcji(obj)
        super().save_model(request, obj, form, change)

    @admin.display(description="Kolekcja DSpace", ordering="nazwa_kolekcji")
    def kolekcja(self, obj):
        return kolekcja_html(obj)


def kolekcja_html(obj):
    """Nazwa kolekcji docelowej; dla zapisów sprzed zapamiętywania nazw —
    UUID z dopiskiem, jak ją uzupełnić."""
    if obj.nazwa_kolekcji:
        return format_html(
            '{}<br><small class="grp-help">{}</small>',
            obj.nazwa_kolekcji,
            obj.collection_uuid,
        )
    return format_html(
        '<code>{}</code><br><small class="grp-help">{}</small>',
        obj.collection_uuid,
        "nazwa nieznana — zapisz ponownie, BPP pobierze ją z DSpace",
    )


@admin.register(Mapowanie_DSpace)
class Mapowanie_DSpaceAdmin(_KolekcjaDSpacePickerMixin, admin.ModelAdmin):
    list_display = ["uczelnia", "charakter_formalny", "kolekcja", "opis"]
    list_filter = ["uczelnia"]
    autocomplete_fields = ["charakter_formalny"]
    search_fields = ["opis", "nazwa_kolekcji"]

    def get_urls(self):
        urls = super().get_urls()
        custom = [
            path(
                "collections/",
                self.admin_site.admin_view(self.collections_json_view),
                name="dspace_api_mapowanie_dspace_collections",
            ),
            path(
                "metadatafields/",
                self.admin_site.admin_view(self.metadatafields_json_view),
                name="dspace_api_mapowanie_dspace_metadatafields",
            ),
        ]
        return custom + urls

    def metadatafields_json_view(self, request):
        """Nazwy pól z rejestru metadanych DSpace uczelni jako JSON —
        podpowiedzi przy mapowaniu pól w ustawieniach uczelni. Lista
        zapisana w bazie (``dspace_api.rejestr``); DSpace odpytujemy tylko,
        gdy uczelnia nie ma jeszcze zapisanej listy.

        Tak jak przy kolekcjach: błąd połączenia to ``error`` ze statusem 200
        i pustą listą (pole zostaje zwykłym polem tekstowym), brak uprawnień
        → 403, uczelnia spoza zakresu użytkownika → 404."""
        from dspace_api.client import BLEDY_DSPACE
        from dspace_api.rejestr import rejestr_uczelni

        if not moze_eksportowac_do_dspace(request.user):
            return JsonResponse({"error": "Brak uprawnień.", "fields": []}, status=403)
        uczelnia_id = request.GET.get("uczelnia") or ""
        uczelnia = None
        if uczelnia_id.isdigit():
            uczelnia = (
                _uczelnie_dostepne_dla(request.user).filter(pk=uczelnia_id).first()
            )
        if uczelnia is None:
            return JsonResponse(
                {"error": "Nie znaleziono uczelni.", "fields": []}, status=404
            )
        if not (uczelnia.dspace_api_endpoint or "").strip():
            return JsonResponse(
                {
                    "error": "Uczelnia nie ma skonfigurowanego adresu API DSpace.",
                    "fields": [],
                }
            )
        try:
            rejestr = rejestr_uczelni(uczelnia)
        except BLEDY_DSPACE:
            logger.warning(
                "DSpace: pobranie rejestru metadanych nie powiodło się dla uczelni %s",
                uczelnia_id,
                exc_info=True,
            )
            return JsonResponse(
                {
                    "error": "Nie udało się pobrać rejestru metadanych z DSpace. "
                    "Wpisz nazwę pola ręcznie.",
                    "fields": [],
                }
            )
        return JsonResponse({"fields": sorted(rejestr.pola)})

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


class KonfliktDSpaceFilter(admin.SimpleListFilter):
    title = "konflikt ze zmianami w DSpace"
    parameter_name = "konflikt"

    def lookups(self, request, model_admin):
        return (("tak", "⚠️ Tak — czeka na decyzję"), ("nie", "Nie"))

    def queryset(self, request, queryset):
        if self.value() == "tak":
            return queryset.filter(konflikt__isnull=False)
        if self.value() == "nie":
            return queryset.filter(konflikt__isnull=True)
        return queryset


def _opis_wartosci(w):
    """„wartość [język] ⟨authority⟩” — jedna wartość metadanej w podglądzie
    konfliktu."""
    tekst = str(w.get("value") if w.get("value") is not None else "")
    if w.get("language"):
        tekst += f" [{w['language']}]"
    if w.get("authority"):
        tekst += f" ⟨{w['authority']}⟩"
    return tekst


def wiersze_konfliktu(konflikt):
    """Wiersze tabeli różnic: pole, co BPP wysłało, co jest w DSpace, co BPP
    chce wysłać (listy opisów wartości)."""
    wiersze = []
    for pole, r in sorted(((konflikt or {}).get("pola") or {}).items()):
        wiersze.append(
            {
                "pole": pole,
                "wyslane": [_opis_wartosci(w) for w in r.get("wyslane", [])],
                "w_dspace": [_opis_wartosci(w) for w in r.get("w_dspace", [])],
                "do_wyslania": [_opis_wartosci(w) for w in r.get("do_wyslania", [])],
            }
        )
    return wiersze


def _wykryto(konflikt):
    from django.utils.dateparse import parse_datetime

    dt = parse_datetime((konflikt or {}).get("wykryto") or "")
    return timezone.localtime(dt).strftime("%Y-%m-%d %H:%M") if dt else "—"


@admin.register(SentToDSpace)
class SentToDSpaceAdmin(admin.ModelAdmin):
    change_form_template = "admin/dspace_api/senttodspace/change_form.html"
    list_display = [
        "object_id",
        "content_type",
        "uczelnia",
        "submitted_successfully",
        "konflikt_kolumna",
        "dspace_uuid",
        "repozytorium_link",
        "wycofany",
        "last_updated_on",
    ]
    list_filter = [
        "submitted_successfully",
        KonfliktDSpaceFilter,
        "wycofany",
        "uczelnia",
    ]
    search_fields = ["object_id", "exception"]
    readonly_fields = [
        "content_type",
        "object_id",
        "uczelnia",
        "dspace_uuid",
        "dspace_handle",
        "repozytorium_link",
        "konflikt_podglad",
        "bitstreams",
        "data_sent",
        "data_sent_successfully",
        "submitted_successfully",
        "submitted_at",
        "exception",
        "api_response_status",
        "wycofany",
        "wycofany_at",
        "blad_wycofania",
        "last_updated_on",
    ]
    exclude = ["konflikt"]

    def has_add_permission(self, request):
        return False

    def get_urls(self):
        return [
            path(
                "<path:object_id>/konflikt/",
                self.admin_site.admin_view(self.konflikt_view),
                name="dspace_api_senttodspace_konflikt",
            ),
            *super().get_urls(),
        ]

    @admin.display(description="Zobacz w repozytorium")
    def repozytorium_link(self, obj):
        url = public_url_for_sent(obj)
        if not url:
            return "—"
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">🔗 Otwórz w repozytorium</a>',
            url,
        )

    def _url_konfliktu(self, obj):
        return reverse("admin:dspace_api_senttodspace_konflikt", args=[obj.pk])

    @admin.display(description="Konflikt z DSpace")
    def konflikt_kolumna(self, obj):
        if obj.konflikt is None:
            return "—"
        return format_html(
            '<a href="{}">⚠️ {}</a>',
            self._url_konfliktu(obj),
            ", ".join(sorted(obj.konflikt.get("pola") or {})),
        )

    @admin.display(description="Konflikt ze zmianami w DSpace")
    def konflikt_podglad(self, obj):
        if obj.konflikt is None:
            return "Brak — BPP aktualizuje item w DSpace normalnie."
        return format_html(
            "⚠️ Wykryto {}: w DSpace zmieniono pola {}. BPP wstrzymało "
            'aktualizację itemu. <a href="{}">Przejrzyj różnice i zdecyduj</a>',
            _wykryto(obj.konflikt),
            ", ".join(sorted(obj.konflikt.get("pola") or {})),
            self._url_konfliktu(obj),
        )

    def _moze_nadpisac(self, request, obj):
        """Nadpisać item w DSpace może tylko ten, kto może eksportować do
        DSpace, zmieniać dany rekord BPP i ma dostęp do uczelni."""
        if not moze_eksportowac_do_dspace(request.user):
            return False
        if not _uczelnie_dostepne_dla(request.user).filter(pk=obj.uczelnia_id).exists():
            return False
        model = obj.content_type.model_class()
        if model is None:
            return False
        opts = model._meta
        return request.user.has_perm(f"{opts.app_label}.change_{opts.model_name}")

    def konflikt_view(self, request, object_id):
        """Podgląd różnic (GET) i jawne potwierdzenie nadpisania (POST
        z ``potwierdz``) — dopiero ono wysyła rekord do DSpace mimo zmian
        wprowadzonych w repozytorium."""
        from django.contrib.admin.utils import unquote

        from dspace_api.actions import STATUSY
        from dspace_api.eksport import nadpisz_konflikt

        obj = self.get_object(request, unquote(object_id))
        if obj is None:
            raise Http404("Nie ma takiej informacji o wysłaniu do DSpace.")
        if not self.has_view_permission(request, obj):
            raise PermissionDenied
        moze = self._moze_nadpisac(request, obj)
        url_rekordu = reverse("admin:dspace_api_senttodspace_change", args=[obj.pk])

        if request.method == "POST":
            if not moze:
                raise PermissionDenied
            if obj.konflikt is None:
                self.message_user(
                    request, "Ten rekord nie ma już konfliktu z DSpace.", messages.INFO
                )
                return HttpResponseRedirect(url_rekordu)
            if request.POST.get("potwierdz"):
                wynik = nadpisz_konflikt(obj)
                status = wynik["status"]
                tekst = f"DSpace — {STATUSY.get(status, status)}"
                if wynik["powod"]:
                    tekst += f": {wynik['powod']}"
                poziom = (
                    messages.SUCCESS
                    if status in ("wyslano", "zaktualizowano", "bez_zmian")
                    else messages.WARNING
                )
                self.message_user(request, tekst, poziom)
                return HttpResponseRedirect(url_rekordu)

        if obj.konflikt is None and request.method == "GET":
            self.message_user(
                request, "Ten rekord nie ma konfliktu z DSpace.", messages.INFO
            )
            return HttpResponseRedirect(url_rekordu)

        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "original": obj,
            "title": "Konflikt ze zmianami w DSpace",
            "rekord": obj.object,
            "wiersze": wiersze_konfliktu(obj.konflikt),
            "wykryto": _wykryto(obj.konflikt),
            "repozytorium_url": public_url_for_sent(obj),
            "moze_nadpisac": moze,
            "url_rekordu": url_rekordu,
        }
        return TemplateResponse(
            request, "admin/dspace_api/senttodspace/konflikt.html", context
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
        # Odpowiedniki powstają z zatwierdzonych propozycji wyszukiwania albo
        # z linku wpisanego ręcznie w formularzu pracy (sekcja „Repozytorium
        # DSpace”) — tam wiadomo, którego rekordu dotyczą.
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


def adres_dspace_zablokowany_dla(user, uczelnia):
    """Czy ``user`` NIE może zmienić adresu API DSpace ``uczelnia``.

    Ten sam adres służy eksportowi do DSpace z loginem i hasłem
    (``DSpaceClient``) — zmiana adresu przekierowałaby poświadczenia na inny
    serwer. Dlatego poza superużytkownikiem adres można ustawić tylko, gdy
    uczelnia nie ma zapisanego hasła API DSpace albo nie ma jeszcze adresu."""
    if user.is_superuser or uczelnia is None:
        return False
    return bool(
        (uczelnia.dspace_api_endpoint or "").strip() and uczelnia.dspace_api_password
    )


def trwajace_wyszukiwanie(uczelnia):
    """Najnowszy niezawieszony przebieg w toku dla uczelni albo ``None``."""
    return (
        Dopasowanie_DSpace.objects.trwajace()
        .filter(uczelnia=uczelnia)
        .order_by("-utworzono")
        .first()
    )


def _kiedy(dt):
    return f"{timezone.localtime(dt):%Y-%m-%d %H:%M}"


class Dopasowanie_DSpaceForm(forms.ModelForm):
    adres_repozytorium = forms.CharField(
        label="Adres repozytorium DSpace",
        required=False,
        max_length=200,
        widget=forms.TextInput(attrs={"size": 60}),
        help_text=(
            "Adres strony repozytorium uczelni, np. "
            "https://repozytorium.uczelnia.pl (adres API …/server/api też "
            "zadziała). Zapamiętamy go w ustawieniach uczelni."
        ),
    )

    class Meta:
        model = Dopasowanie_DSpace
        fields = ["uczelnia", "zastosuj_pewne_od_razu"]

    #: Ustawiane przez ``Dopasowanie_DSpaceAdmin.get_form``.
    request_user = None
    uczelnia_poczatkowa = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        uczelnia = self.uczelnia_poczatkowa
        if uczelnia is not None:
            self.fields["adres_repozytorium"].initial = uczelnia.dspace_api_endpoint
        if self.request_user is not None and adres_dspace_zablokowany_dla(
            self.request_user, uczelnia
        ):
            pole = self.fields["adres_repozytorium"]
            pole.disabled = True
            pole.help_text = (
                "Adresu nie można tu zmienić: tej samej konfiguracji używa "
                "eksport do DSpace z zapisanym hasłem. Zmienić go może "
                "administrator systemu (superużytkownik) w ustawieniach "
                "uczelni, w sekcji „Repozytorium DSpace (eksport i linki)”."
            )

    def clean(self):
        cleaned = super().clean()
        uczelnia = cleaned.get("uczelnia")
        if uczelnia is None:
            return cleaned

        trwajacy = trwajace_wyszukiwanie(uczelnia)
        if trwajacy is not None:
            self.add_error(
                "uczelnia",
                format_html(
                    "Dla tej uczelni trwa już wyszukiwanie odpowiedników "
                    '(uruchomione {}) — <a href="{}">zobacz jego postęp</a> '
                    "i poczekaj, aż się zakończy.",
                    _kiedy(trwajacy.utworzono),
                    reverse(
                        "admin:dspace_api_dopasowanie_dspace_change",
                        args=[trwajacy.pk],
                    ),
                ),
            )
            return cleaned

        zapisany = (uczelnia.dspace_api_endpoint or "").strip()
        zablokowany = self.request_user is not None and adres_dspace_zablokowany_dla(
            self.request_user, uczelnia
        )
        wpisany = (cleaned.get("adres_repozytorium") or "").strip()
        if zablokowany and self.fields["adres_repozytorium"].disabled:
            # Pole tylko do odczytu — liczy się adres zapisany w uczelni.
            wpisany = ""

        if not wpisany:
            if not zapisany:
                self.add_error(
                    "adres_repozytorium",
                    "Wpisz adres repozytorium DSpace uczelni w tym polu, np. "
                    "https://repozytorium.uczelnia.pl — bez niego nie ma gdzie "
                    "szukać.",
                )
            cleaned["adres_repozytorium"] = zapisany
            return cleaned

        adres = normalizuj_adres_api_dspace(wpisany)
        if adres == zapisany.rstrip("/"):
            cleaned["adres_repozytorium"] = zapisany
            return cleaned

        if zablokowany:
            self.add_error(
                "adres_repozytorium",
                "Nie możesz zmienić adresu repozytorium tej uczelni: tej samej "
                "konfiguracji używa eksport do DSpace z zapisanym hasłem. "
                "Poproś administratora systemu o zmianę adresu.",
            )
            return cleaned

        if len(adres) > 200:
            self.add_error("adres_repozytorium", "Adres jest za długi.")
            return cleaned
        try:
            waliduj_url_integracji(adres)
            sprawdz_api_dspace(adres, adres_ip=_adres_ip_dla(uczelnia, adres))
        except forms.ValidationError as e:
            self.add_error("adres_repozytorium", e)
            return cleaned
        cleaned["adres_repozytorium"] = adres
        return cleaned


def _adres_ip_dla(uczelnia, adres):
    """Adres IP połączenia bezpośredniego uczelni, o ile ``adres`` wskazuje
    ten sam host co zapisany adres API DSpace; inaczej pusty napis."""
    zapisany = (uczelnia.dspace_api_endpoint or "").strip()
    if not zapisany or urlparse(adres).hostname != urlparse(zapisany).hostname:
        return ""
    return adres_ip_dspace(uczelnia)


@admin.register(Dopasowanie_DSpace)
class Dopasowanie_DSpaceAdmin(_TylkoDostepneUczelnieMixin, admin.ModelAdmin):
    form = Dopasowanie_DSpaceForm
    # Lista z opisem działania automatu u góry strony.
    change_list_template = "admin/dspace_api/dopasowanie_dspace/change_list.html"
    list_display = [
        "utworzono",
        "uczelnia",
        "status",
        "postep",
        "pewne_czekaja",
        "prawdopodobne_czekaja",
        "bez_odpowiednika",
        "pewne_od_razu",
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
        "kierunek",
        "pozycji_repozytorium",
        "pewne_czekaja",
        "prawdopodobne_czekaja",
        "bez_odpowiednika",
        "pewne_od_razu",
        "propozycje_link",
        "blad",
    ]

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return []
        return self.readonly_fields

    def get_fieldsets(self, request, obj=None):
        if obj is None:
            return [
                (
                    None,
                    {
                        "fields": [
                            "uczelnia",
                            "adres_repozytorium",
                            "zastosuj_pewne_od_razu",
                        ],
                        "description": OPIS_WYSZUKIWANIA,
                    },
                )
            ]
        return [(None, {"fields": self.readonly_fields})]

    def get_form(self, request, obj=None, change=False, **kwargs):
        from bpp.models import Uczelnia

        form = super().get_form(request, obj, change=change, **kwargs)
        if obj is not None:
            return form
        uczelnia_id = request.GET.get("uczelnia") or request.POST.get("uczelnia")
        uczelnia = None
        if uczelnia_id and str(uczelnia_id).isdigit():
            uczelnia = (
                _uczelnie_dostepne_dla(request.user).filter(pk=uczelnia_id).first()
            )
        if uczelnia is None:
            uczelnia = Uczelnia.objects.get_for_request(request)
        return type(
            form.__name__,
            (form,),
            {"request_user": request.user, "uczelnia_poczatkowa": uczelnia},
        )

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

    def changelist_view(self, request, extra_context=None):
        trwajace = self.get_queryset(request)
        extra_context = {
            "opis_wyszukiwania": OPIS_WYSZUKIWANIA,
            "trwajace_wyszukiwania": [
                f"{d.uczelnia}: trwa wyszukiwanie z {_kiedy(d.utworzono)} — "
                "poczekaj na koniec (odśwież stronę, żeby zobaczyć postęp)."
                for d in trwajace.trwajace().select_related("uczelnia")
            ],
            **(extra_context or {}),
        }
        return super().changelist_view(request, extra_context)

    def has_change_permission(self, request, obj=None):
        # Przebieg ogląda się, nie edytuje. Uprawnienie „change” zostaje na
        # liście (akcja „zastosuj pewne”), ale formularz jest tylko do odczytu.
        if obj is not None:
            return False
        return super().has_change_permission(request, obj)

    def save_model(self, request, obj, form, change):
        adres = form.cleaned_data.get("adres_repozytorium")
        uczelnia = obj.uczelnia
        if adres and adres != (uczelnia.dspace_api_endpoint or "").strip():
            # Bez Uczelnia.save(): pełna walidacja modelu mogłaby zablokować
            # zapis przez niezwiązane z DSpace pola; adres jest już
            # zwalidowany w formularzu.
            zmiany = {"dspace_api_endpoint": adres}
            if not _adres_ip_dla(uczelnia, adres):
                # Adres IP połączenia bezpośredniego dotyczy hosta starego
                # adresu — przy innym hoście kierowałby połączenia na zły
                # serwer.
                zmiany["dspace_adres_ip"] = None
            type(uczelnia).objects.filter(pk=uczelnia.pk).update(**zmiany)
            for pole, wartosc in zmiany.items():
                setattr(uczelnia, pole, wartosc)
            self.log_change(
                request,
                uczelnia,
                f"Zmieniono adres API DSpace na {adres} (formularz "
                "wyszukiwania odpowiedników w DSpace).",
            )
        obj.utworzyl = request.user

        # Dwa kliknięcia naraz: blokada wiersza uczelni szereguje zapisy,
        # a drugi widzi już przebieg pierwszego.
        type(uczelnia).objects.select_for_update().filter(pk=uczelnia.pk).first()
        trwajacy = trwajace_wyszukiwanie(uczelnia)
        if trwajacy is not None:
            obj.status = Dopasowanie_DSpace.STATUS.BLAD
            obj.blad = (
                "Nie uruchomiono: dla tej uczelni trwa już wyszukiwanie "
                f"z {_kiedy(trwajacy.utworzono)}."
            )
            obj.zakonczono = timezone.now()
            super().save_model(request, obj, form, change)
            obj._nie_uruchomiono = True
            return

        zawieszone = Dopasowanie_DSpace.objects.zawieszone().filter(uczelnia=uczelnia)
        if zawieszone.exists():
            ile = zawieszone.update(
                status=Dopasowanie_DSpace.STATUS.BLAD,
                zakonczono=timezone.now(),
                blad=(
                    "Przerwane: brak zakończenia przez "
                    f"{int(ZAWIESZONY_PO.total_seconds() // 3600)} godz. "
                    "(prawdopodobnie zatrzymano proces w tle). Wyniki "
                    "częściowe można przejrzeć; uruchom wyszukiwanie ponownie."
                ),
            )
            self.message_user(
                request,
                f"Poprzednie wyszukiwanie tej uczelni nie zakończyło się "
                f"w ciągu doby — oznaczono je jako przerwane ({ile}).",
                messages.WARNING,
            )

        super().save_model(request, obj, form, change)
        pk = obj.pk
        transaction.on_commit(lambda: wyszukaj_odpowiedniki_w_dspace.delay(pk))

    def response_add(self, request, obj, post_url_continue=None):
        if getattr(obj, "_nie_uruchomiono", False):
            self.message_user(request, obj.blad, messages.ERROR)
            return HttpResponseRedirect(
                reverse("admin:dspace_api_dopasowanie_dspace_changelist")
            )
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

    @admin.display(description="Pewne od razu")
    def pewne_od_razu(self, obj):
        if not obj.zastosuj_pewne_od_razu:
            return "nie"
        if obj.status == Dopasowanie_DSpace.STATUS.ZAKONCZONE:
            return f"tak — zastosowano {obj.zastosowano_pewnych}"
        return "tak"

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
    _TylkoDostepneUczelnieMixin, EksportDanychMixin, admin.ModelAdmin
):
    uczelnia_lookup = "dopasowanie__uczelnia"
    # Link „Eksport” na liście: plik XLSX z porównaniem rekordów BPP
    # i repozytorium — wszystkie propozycje pasujące do bieżących filtrów
    # i wyszukiwania, nie tylko bieżąca strona.
    resource_classes = [Propozycja_Odpowiednika_DSpaceResource]
    # Wiersze są lekkie (rekordy BPP dociągane jednym zapytaniem na typ),
    # a pełny przebieg dużej uczelni daje kilka tysięcy propozycji.
    max_allowed_export_items = 20000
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

    def has_export_permission(self, request):
        if not self.has_view_permission(request):
            return False
        return super().has_export_permission(request)

    def get_export_resource_kwargs(self, request, **kwargs):
        # Adresy rekordów w pliku budujemy od hosta, z którego wołano eksport
        # (multi-hosted: każda uczelnia ma własną domenę).
        return {
            **super().get_export_resource_kwargs(request, **kwargs),
            "request": request,
        }

    def get_export_queryset(self, request):
        return (
            super()
            .get_export_queryset(request)
            .select_related("dopasowanie__uczelnia", "content_type")
            .prefetch_related("rekord")
        )

    def get_export_filename(self, request, queryset, file_format):
        dzis = timezone.localdate().isoformat()
        return f"propozycje-odpowiednikow-dspace-{dzis}.{file_format.get_extension()}"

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


# --- Reguły kolekcji (rekord w wielu kolekcjach) -----------------------------


@admin.register(Regula_Kolekcji_DSpace)
class Regula_Kolekcji_DSpaceAdmin(
    _TylkoDostepneUczelnieMixin, _KolekcjaDSpacePickerMixin, admin.ModelAdmin
):
    list_display = [
        "nazwa",
        "uczelnia",
        "zapytanie",
        "kolekcja",
        "kolejnosc",
        "aktywna",
        "pasujace_rekordy",
    ]
    list_filter = ["uczelnia", "aktywna"]
    search_fields = ["nazwa", "zapytanie", "nazwa_kolekcji"]
    fields = [
        "uczelnia",
        "nazwa",
        "zapytanie",
        "collection_uuid",
        "nazwa_kolekcji",
        "kolejnosc",
        "aktywna",
        "pasujace_rekordy",
    ]
    readonly_fields = ["pasujace_rekordy"]
    change_form_template = "admin/dspace_api/regula_kolekcji_dspace/change_form.html"
    change_list_template = "admin/dspace_api/regula_kolekcji_dspace/change_list.html"
    actions = ["przelicz_action"]

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "uczelnia":
            kwargs["queryset"] = _uczelnie_dostepne_dla(request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_urls(self):
        return [
            path(
                "przelicz/",
                self.admin_site.admin_view(self.przelicz_view),
                name="dspace_api_regula_kolekcji_dspace_przelicz",
            ),
            *super().get_urls(),
        ]

    @admin.action(
        description="🔄 Zastosuj zaznaczone reguły do wysłanych rekordów",
        permissions=["change"],
    )
    def przelicz_action(self, request, queryset):
        url = reverse("admin:dspace_api_regula_kolekcji_dspace_przelicz")
        return HttpResponseRedirect(
            url
            + "?"
            + urlencode(
                [("regula", pk) for pk in queryset.values_list("pk", flat=True)]
            )
        )

    def przelicz_view(self, request):
        """Strona pośrednia (GET) i uruchomienie w tle (POST) przeliczenia
        przypięć kolekcji dla rekordów już wysłanych do DSpace.

        Z ``regula=<id>`` (można wiele) — rekordy pasujące do tych reguł lub
        przypięte do ich kolekcji; z samym ``uczelnia=<id>`` — wszystkie
        wysłane rekordy uczelni. Zawsze liczone według wszystkich aktywnych
        reguł uczelni, bo przypięcia rekordu to suma reguł."""
        from dspace_api.reguly import wyslane_do_przeliczenia

        if not self.has_change_permission(request):
            raise PermissionDenied
        dane = request.POST if request.method == "POST" else request.GET
        dostepne = _uczelnie_dostepne_dla(request.user)

        reguly = []
        ids = [i for i in dane.getlist("regula") if i.isdigit()]
        if ids:
            reguly = list(
                self.get_queryset(request).filter(pk__in=ids).select_related("uczelnia")
            )
            if not reguly:
                raise Http404
            grupy = {}
            for r in reguly:
                grupy.setdefault(r.uczelnia, []).append(r)
        else:
            uczelnia_id = dane.get("uczelnia") or ""
            if not uczelnia_id:
                return TemplateResponse(
                    request,
                    "admin/dspace_api/regula_kolekcji_dspace/przelicz.html",
                    {
                        **self.admin_site.each_context(request),
                        "opts": self.model._meta,
                        "title": "Przelicz przypięcia kolekcji",
                        "wybierz_uczelnie": dostepne,
                    },
                )
            uczelnia = (
                dostepne.filter(pk=uczelnia_id).first()
                if uczelnia_id.isdigit()
                else None
            )
            if uczelnia is None:
                raise Http404
            grupy = {uczelnia: None}

        if request.method == "POST" and "potwierdz" in request.POST:
            for uczelnia, reguly_uczelni in grupy.items():
                zakres = (
                    "reguły: " + ", ".join(r.nazwa for r in reguly_uczelni)
                    if reguly_uczelni
                    else "wszystkie wysłane rekordy"
                )
                p = Przeliczenie_Kolekcji_DSpace.objects.create(
                    uczelnia=uczelnia,
                    reguly=[r.pk for r in reguly_uczelni or []],
                    zakres=zakres[:500],
                    utworzyl=request.user,
                )
                pk = p.pk
                transaction.on_commit(
                    lambda pk=pk: przelicz_kolekcje_wyslanych.delay(pk)
                )
            self.message_user(
                request,
                "Uruchomiono przeliczanie przypięć kolekcji w tle. Wynik "
                "(dodane, usunięte, błędy) zobaczysz na tej liście — odśwież "
                "stronę.",
                messages.SUCCESS,
            )
            return HttpResponseRedirect(
                reverse("admin:dspace_api_przeliczenie_kolekcji_dspace_changelist")
            )

        return TemplateResponse(
            request,
            "admin/dspace_api/regula_kolekcji_dspace/przelicz.html",
            {
                **self.admin_site.each_context(request),
                "opts": self.model._meta,
                "title": "Zastosuj reguły do wysłanych rekordów",
                "reguly": reguly,
                "grupy": [
                    {
                        "uczelnia": u,
                        "reguly": rr,
                        "liczba": len(wyslane_do_przeliczenia(u, rr)),
                    }
                    for u, rr in grupy.items()
                ],
            },
        )

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "zapytanie" and formfield is not None:
            formfield.widget.attrs.update({"rows": 3, "spellcheck": "false"})
        return formfield

    @admin.display(description="Pasujące rekordy")
    def pasujace_rekordy(self, obj):
        from dspace_api.reguly import BladReguly, policz_rekordy

        if obj is None or obj.pk is None:
            return "— (pojawi się po zapisaniu)"
        try:
            ile = policz_rekordy(obj.zapytanie)
        except BladReguly as e:
            return f"⚠️ niepoprawne zapytanie: {e}"
        url = (
            reverse("bpp:zapytanie")
            + "?"
            + urlencode({"model": "rekord", "query": obj.zapytanie})
        )
        return format_html(
            '{} — <a href="{}" target="_blank" rel="noopener">🔎 pokaż</a>', ile, url
        )


@admin.register(Przeliczenie_Kolekcji_DSpace)
class Przeliczenie_Kolekcji_DSpaceAdmin(_TylkoDostepneUczelnieMixin, admin.ModelAdmin):
    list_display = [
        "utworzono",
        "uczelnia",
        "zakres",
        "status",
        "postep",
        "dodano",
        "usunieto",
        "bledy",
        "zakonczono",
    ]
    list_filter = ["uczelnia", "status"]

    def has_add_permission(self, request):
        # Przebiegi uruchamia się z listy reguł kolekcji (strona pośrednia).
        return False

    def has_change_permission(self, request, obj=None):
        # Przebieg ogląda się, nie edytuje.
        return False

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields] + ["postep"]

    @admin.display(description="Postęp")
    def postep(self, obj):
        return f"{obj.przeliczono} / {obj.do_przeliczenia}"
