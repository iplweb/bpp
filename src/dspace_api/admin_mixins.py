"""Mixin admina dokładający do change-formów rekordów publikacji sekcję
„Repozytorium DSpace" (lista par uczelnia — link do pracy w repozytorium,
z możliwością wpisania lub zmiany linku) oraz bramkę uprawnień do wysyłki."""

from django import forms
from django.contrib import admin
from django.contrib.admin.utils import flatten_fieldsets
from django.utils.html import format_html, format_html_join

OPIS_SEKCJI = (
    "Link do tej pracy w repozytorium DSpace uczelni — pokazywany na "
    "stronie pracy jako „Repozytorium”. Wklej adres pracy z repozytorium "
    "(np. https://repozytorium.uczelnia.pl/items/…, …/handle/11315/31255, "
    "https://hdl.handle.net/11315/31255) albo sam handle 11315/31255. "
    "Wyczyść pole, żeby usunąć link."
)

#: Pole tylko do odczytu z listą linków — dla użytkownika bez prawa zmiany.
FIELD_NAME = "dspace_repo_link"
#: Pola formularza (spoza modelu) z linkiem pracy w repozytorium uczelni:
#: ``dspace_link_<pk uczelni>``.
PREFIKS_POLA = "dspace_link_"
SEKCJA = "Repozytorium DSpace"


def moze_eksportowac_do_dspace(user):
    """Czy użytkownik może korzystać z funkcji eksportu do DSpace w adminie.

    Superuser — zawsze; pozostali — tylko członkowie grupy
    ``GR_EKSPORT_DSPACE``."""
    from bpp.const import GR_EKSPORT_DSPACE

    if not getattr(user, "is_active", False):
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name=GR_EKSPORT_DSPACE).exists()


def _fieldsets_contain(fieldsets, field_name):
    """Czy ``field_name`` występuje już w którymś z fieldsetów (uwzględniając
    wiersze będące tuplami/listami pól)."""
    for _name, opts in fieldsets:
        for entry in opts.get("fields", ()):
            if entry == field_name:
                return True
            if isinstance(entry, (list, tuple)) and field_name in entry:
                return True
    return False


class DSpaceLinkAdminMixin:
    """Na formularzu edycji rekordu dokłada na końcu sekcję „Repozytorium
    DSpace": po jednym wierszu na uczelnię — nazwa uczelni i link do pracy
    w jej repozytorium, niezależnie od źródła (wysyłka z BPP, odpowiednik
    wpisany ręcznie albo znaleziony automatycznie). Wiersze pokazują to samo,
    co link „Repozytorium” na stronie pracy (``linki_rekordu``).

    Link uczelni z requestu można wpisać, zmienić albo usunąć (ten, kto może
    zmieniać rekord); link z wysyłki z BPP i linki innych uczelni są tylko
    do odczytu. Nie pokazuje się na formularzu dodawania.

    Mixin musi stać w liście baz danego ``ModelAdmin`` przed ``ModelAdmin``,
    żeby jego ``get_fieldsets``/``get_readonly_fields``/``get_form``
    opakowały metody admina przez ``super()``."""

    def has_eksport_dspace_permission(self, request, obj=None):
        """Bramka akcji „Wyślij do DSpace" (``allowed_permissions``).

        Wymaga jednocześnie członkostwa w grupie eksportu do DSpace (lub
        superusera) i prawa ``change`` do modelu. Django łączy pozycje
        ``allowed_permissions`` przez OR, dlatego oba warunki sprawdzamy
        tutaj, w jednej metodzie."""
        return moze_eksportowac_do_dspace(request.user) and self.has_change_permission(
            request, obj
        )

    def _dspace_linki(self, obj):
        """``uczelnia_id → LinkRekordu``; liczone raz na obiekt (admin woła
        to z kilku metod przy jednym renderowaniu formularza)."""
        if obj is None or getattr(obj, "pk", None) is None:
            return {}
        cache = getattr(obj, "_dspace_linki_cache", None)
        if cache is None:
            from dspace_api.links import linki_rekordu

            cache = linki_rekordu(obj)
            obj._dspace_linki_cache = cache
        return cache

    def _dspace_uczelnia(self, request):
        from bpp.models import Uczelnia

        return Uczelnia.objects.get_for_request(request)

    def _dspace_edycja_dostepna(self, request, obj):
        """Link wpisuje ten, kto może zmieniać rekord — przy edycji
        istniejącego rekordu."""
        if obj is None or getattr(obj, "pk", None) is None:
            return False
        return self.has_change_permission(request, obj)

    def _dspace_wiersze(self, request, obj):
        """Lista ``(nazwa_pola, uczelnia, LinkRekordu | None, edytowalny)``.

        Najpierw uczelnia z requestu (zawsze, żeby dało się dodać link), potem
        pozostałe uczelnie, które mają link do tej pracy."""
        linki = self._dspace_linki(obj)
        uczelnia = self._dspace_uczelnia(request)
        wiersze = []
        if uczelnia is not None:
            lr = linki.get(uczelnia.pk)
            wiersze.append(
                (
                    f"{PREFIKS_POLA}{uczelnia.pk}",
                    uczelnia,
                    lr,
                    lr is None or lr.sent is None,
                )
            )
        for uczelnia_id, lr in linki.items():
            if uczelnia is not None and uczelnia_id == uczelnia.pk:
                continue
            if lr.url:
                wiersze.append((f"{PREFIKS_POLA}{uczelnia_id}", lr.uczelnia, lr, False))
        return wiersze

    def _dspace_pola(self, request, obj):
        if not self._dspace_edycja_dostepna(request, obj):
            return []
        return [nazwa for nazwa, *_reszta in self._dspace_wiersze(request, obj)]

    def _dspace_tylko_podglad(self, request, obj):
        """Użytkownik bez prawa zmiany widzi same linki (pole readonly)."""
        if self._dspace_edycja_dostepna(request, obj):
            return False
        return any(lr.url for lr in self._dspace_linki(obj).values())

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        # Pole dorzucamy tylko, gdy realnie jest co pokazać — żeby nie wisiało
        # puste na formularzu dodawania ani na rekordach bez linku.
        if self._dspace_tylko_podglad(request, obj) and FIELD_NAME not in readonly:
            readonly = readonly + [FIELD_NAME]
        return readonly

    def get_fieldsets(self, request, obj=None):
        fieldsets = list(super().get_fieldsets(request, obj))
        pola = self._dspace_pola(request, obj)
        opis = OPIS_SEKCJI
        # Gdy admin nie ma jawnych fieldsetów, Django i tak dołoży readonly do
        # auto-fieldsetu — wtedy nie dublujemy pola z linkiem.
        if self._dspace_tylko_podglad(request, obj) and not _fieldsets_contain(
            fieldsets, FIELD_NAME
        ):
            pola = [FIELD_NAME]
            opis = "Link do tej pracy w repozytorium DSpace uczelni."
        if pola:
            fieldsets = fieldsets + [
                (SEKCJA, {"fields": tuple(pola), "description": opis})
            ]
        return fieldsets

    def get_form(self, request, obj=None, change=False, **kwargs):
        # ``fields=None`` woła ``ModelAdmin.get_fields`` (auto-fieldset) —
        # wtedy pól nie dokładamy, zrobi to nasz ``get_fieldsets``.
        if (
            not self._dspace_edycja_dostepna(request, obj)
            or kwargs.get("fields", ()) is None
        ):
            return super().get_form(request, obj, change=change, **kwargs)

        # Pola spoza modelu: modelform_factory odrzuciłby je jako nieznane,
        # więc budujemy formularz bez nich i dokładamy je w podklasie.
        fields = kwargs.get("fields")
        if fields is None:
            fields = flatten_fieldsets(self.get_fieldsets(request, obj))
        kwargs["fields"] = [f for f in fields if not f.startswith(PREFIKS_POLA)]
        form = super().get_form(request, obj, change=change, **kwargs)

        atrybuty = {"_dspace_edytowalne": {}}
        for nazwa, uczelnia, lr, edytowalny in self._dspace_wiersze(request, obj):
            if edytowalny:
                atrybuty[nazwa] = _pole_linku(uczelnia, lr)
                atrybuty[f"clean_{nazwa}"] = _clean_linku(nazwa, uczelnia)
                atrybuty["_dspace_edytowalne"][nazwa] = uczelnia
            else:
                atrybuty[nazwa] = _pole_tylko_do_odczytu(uczelnia, lr)
        return type(form.__name__, (form,), atrybuty)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        edytowalne = getattr(form, "_dspace_edytowalne", {})
        zmienione = [n for n in getattr(form, "changed_data", ()) if n in edytowalne]
        if not zmienione:
            return
        from dspace_api.odpowiedniki import ustaw_odpowiednik_reczny

        for nazwa in zmienione:
            ustaw_odpowiednik_reczny(obj, edytowalne[nazwa], form.cleaned_data[nazwa])
        obj.__dict__.pop("_dspace_linki_cache", None)

    @admin.display(description="Link do pracy")
    def dspace_repo_link(self, obj):
        wiersze = [lr for lr in self._dspace_linki(obj).values() if lr.url]
        if not wiersze:
            return "—"
        return format_html_join(
            "",
            '<div>{}: <a href="{}" target="_blank" rel="noopener">{}</a> '
            '<span class="grp-help">({})</span></div>',
            ((lr.uczelnia, lr.url, lr.url, _zrodlo(lr)) for lr in wiersze),
        )


def _zrodlo(lr):
    """Krótka informacja, skąd pochodzi link."""
    if lr.sent is not None:
        return "wysłano z BPP"
    odp = lr.odpowiednik
    from dspace_api.models import SPOSOB_DOPASOWANIA

    if odp.sposob == SPOSOB_DOPASOWANIA.RECZNIE:
        return "wpisany ręcznie"
    return f"znaleziony automatycznie: {odp.get_sposob_display()}"


class _LinkWidget(forms.Widget):
    """Klikalny link z informacją o źródle — wiersz tylko do odczytu."""

    def __init__(self, url, zrodlo, attrs=None):
        super().__init__(attrs)
        self.url = url
        self.zrodlo = zrodlo

    def render(self, name, value, attrs=None, renderer=None):
        return format_html(
            '<a href="{}" target="_blank" rel="noopener">🔗 {}</a> — {}',
            self.url,
            self.url,
            self.zrodlo,
        )


def _pole_tylko_do_odczytu(uczelnia, lr):
    """Wiersz bez pola do wpisania — link z wysyłki z BPP (nadpisuje
    odpowiednik) albo link innej uczelni."""
    zrodlo = _zrodlo(lr)
    if lr.sent is not None and lr.odpowiednik is not None:
        zrodlo += "; ma pierwszeństwo przed linkiem wpisanym w BPP"
    return forms.CharField(
        label=str(uczelnia),
        required=False,
        disabled=True,
        initial=lr.url,
        widget=_LinkWidget(lr.url, zrodlo),
    )


def _wartosc_poczatkowa(uczelnia, odp):
    """Co pokazać w polu linku: zapisany adres, handle (gdy repozytorium go
    używa), a na końcu adres z UUID rekordu."""
    from dspace_api.links import handle_do_zapisu, url_z_uuid

    if odp is None:
        return ""
    return (
        odp.url
        or handle_do_zapisu(uczelnia, odp.handle)
        or url_z_uuid(uczelnia, odp.dspace_uuid)
        or ""
    )


def _pole_linku(uczelnia, lr):
    """Pole z linkiem pracy w repozytorium ``uczelnia``; wartość początkowa —
    aktualny odpowiednik rekordu (jeśli jest)."""
    odp = lr.odpowiednik if lr is not None else None
    help_text = ""
    if odp is not None:
        if lr.url:
            zrodlo = _zrodlo(lr)
            help_text = format_html(
                '{} · <a href="{}" target="_blank" rel="noopener">🔗 Otwórz '
                "w repozytorium</a>",
                zrodlo[:1].upper() + zrodlo[1:],
                lr.url,
            )
        else:
            help_text = (
                "Link nie jest pokazywany na stronie pracy: z samego handle "
                "nie da się go zbudować, bo uczelnia nie ma adresu repozytorium "
                "albo repozytorium nie używa handle."
            )
    return forms.CharField(
        label=str(uczelnia),
        required=False,
        initial=_wartosc_poczatkowa(uczelnia, odp),
        widget=forms.TextInput(attrs={"class": "vTextField"}),
        help_text=help_text,
    )


def _clean_linku(nazwa, uczelnia):
    def clean(self):
        """``None`` — brak linku (usunięcie); inaczej ``LinkDoRepozytorium``."""
        from dspace_api.links import (
            rozpoznaj_link_do_repozytorium,
            url_z_handle,
            uzywa_handle,
        )

        tekst = (self.cleaned_data.get(nazwa) or "").strip()
        if not tekst:
            return None
        link = rozpoznaj_link_do_repozytorium(tekst)
        if not link.url and not uzywa_handle(uczelnia):
            raise forms.ValidationError(
                "Repozytorium tej uczelni nie używa handle. Wklej pełny adres "
                "pracy w repozytorium (https://…)."
            )
        if not link.url and url_z_handle(uczelnia, link.handle) is None:
            raise forms.ValidationError(
                "Z samego handle nie da się zbudować linku, bo uczelnia nie "
                "ma ustawionego adresu repozytorium. Wklej pełny adres pracy "
                "w repozytorium (https://…)."
            )
        return link

    return clean
