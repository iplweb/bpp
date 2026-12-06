"""Mixin admina dokładający do change-formów rekordów publikacji sekcję
„Repozytorium DSpace" (link do rekordu w repozytorium, pole do ręcznego
wpisania linku) oraz bramkę uprawnień do wysyłki."""

from django import forms
from django.contrib import admin
from django.contrib.admin.utils import flatten_fieldsets
from django.urls import reverse
from django.utils.html import format_html, format_html_join

FIELD_NAME = "dspace_repo_link"
#: Pole formularza (spoza modelu) z ręcznie wpisanym linkiem do repozytorium.
POLE_RECZNE = "dspace_link_reczny"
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
    DSpace": pole do ręcznego wpisania linku do pracy w repozytorium uczelni
    oraz (gdy jest) link do rekordu w repozytorium — z wysyłki z BPP albo
    z zatwierdzonego odpowiednika. Nie pokazuje się na formularzu dodawania.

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

    def _dspace_repo_links(self, obj):
        if obj is None or getattr(obj, "pk", None) is None:
            return []
        from dspace_api.links import public_links_for_rec

        return public_links_for_rec(obj)

    def _dspace_uczelnia(self, request):
        from bpp.models import Uczelnia

        return Uczelnia.objects.get_for_request(request)

    def _dspace_pole_reczne_dostepne(self, request, obj):
        """Ręczny link wpisuje ten, kto może zmieniać rekord — przy edycji
        istniejącego rekordu, gdy wiadomo, której uczelni dotyczy."""
        if obj is None or getattr(obj, "pk", None) is None:
            return False
        if not self.has_change_permission(request, obj):
            return False
        return self._dspace_uczelnia(request) is not None

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        # Pole dorzucamy tylko, gdy realnie jest co pokazać — żeby nie wisiało
        # puste na formularzu dodawania ani na rekordach bez linku.
        if self._dspace_repo_links(obj) and FIELD_NAME not in readonly:
            readonly = readonly + [FIELD_NAME]
        return readonly

    def _dspace_opis_sekcji(self, request):
        opis = (
            "Link do tej pracy w repozytorium uczelni pojawi się na stronie "
            "pracy. Wklej adres pracy z repozytorium albo sam handle."
        )
        if request.user.has_perm("dspace_api.add_dopasowanie_dspace"):
            return format_html(
                '{} <a href="{}">Znajdź automatycznie dla wszystkich prac →</a>',
                opis,
                reverse("admin:dspace_api_dopasowanie_dspace_add"),
            )
        return opis

    def get_fieldsets(self, request, obj=None):
        fieldsets = list(super().get_fieldsets(request, obj))
        pola = []
        if self._dspace_pole_reczne_dostepne(request, obj):
            pola.append(POLE_RECZNE)
        # Gdy admin nie ma jawnych fieldsetów, Django i tak dołoży readonly do
        # auto-fieldsetu — wtedy nie dublujemy pola z linkiem.
        if self._dspace_repo_links(obj) and not _fieldsets_contain(
            fieldsets, FIELD_NAME
        ):
            pola.append(FIELD_NAME)
        if pola:
            fieldsets = fieldsets + [
                (
                    SEKCJA,
                    {
                        "fields": tuple(pola),
                        "description": self._dspace_opis_sekcji(request),
                    },
                )
            ]
        return fieldsets

    def get_form(self, request, obj=None, change=False, **kwargs):
        # ``fields=None`` woła ``ModelAdmin.get_fields`` (auto-fieldset) —
        # wtedy pola nie dokładamy, zrobi to nasz ``get_fieldsets``.
        if (
            not self._dspace_pole_reczne_dostepne(request, obj)
            or kwargs.get("fields", ()) is None
        ):
            return super().get_form(request, obj, change=change, **kwargs)

        # Pole spoza modelu: modelform_factory odrzuciłby je jako nieznane,
        # więc budujemy formularz bez niego i dokładamy je w podklasie.
        fields = kwargs.get("fields")
        if fields is None:
            fields = flatten_fieldsets(self.get_fieldsets(request, obj))
        kwargs["fields"] = [f for f in fields if f != POLE_RECZNE]
        form = super().get_form(request, obj, change=change, **kwargs)
        uczelnia = self._dspace_uczelnia(request)
        return type(
            form.__name__,
            (form,),
            {
                POLE_RECZNE: _pole_linku_recznego(obj, uczelnia),
                f"clean_{POLE_RECZNE}": _clean_link_reczny,
                "_dspace_uczelnia": uczelnia,
            },
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if POLE_RECZNE not in getattr(form, "changed_data", ()):
            return
        from dspace_api.odpowiedniki import ustaw_odpowiednik_reczny

        ustaw_odpowiednik_reczny(
            obj, self._dspace_uczelnia(request), form.cleaned_data[POLE_RECZNE]
        )

    @admin.display(description="Zobacz w repozytorium")
    def dspace_repo_link(self, obj):
        links = self._dspace_repo_links(obj)
        if not links:
            return "—"
        return format_html_join(
            " · ",
            '<a href="{}" target="_blank" rel="noopener">🔗 {}</a>',
            ((url, uczelnia) for (uczelnia, url) in links),
        )


def _pole_linku_recznego(obj, uczelnia):
    """Pole formularza z linkiem rekordu do repozytorium ``uczelnia``;
    wartość początkowa — aktualny odpowiednik rekordu (jeśli jest)."""
    from django.contrib.contenttypes.models import ContentType

    from dspace_api.models import Odpowiednik_DSpace

    odp = Odpowiednik_DSpace.objects.filter(
        content_type=ContentType.objects.get_for_model(obj),
        object_id=obj.pk,
        uczelnia=uczelnia,
    ).first()
    return forms.CharField(
        label="Link do pracy w repozytorium",
        required=False,
        initial=(odp.url or odp.handle) if odp else "",
        widget=forms.TextInput(attrs={"size": 80}),
        help_text=(
            "Wklej adres tej pracy w repozytorium DSpace uczelni, np. "
            "https://repozytorium.uczelnia.pl/items/…, "
            "https://repozytorium.uczelnia.pl/handle/11315/31255, "
            "https://hdl.handle.net/11315/31255 albo sam handle 11315/31255. "
            "Wyczyść pole, żeby usunąć link."
        ),
    )


def _clean_link_reczny(self):
    """``None`` — brak linku (usunięcie); inaczej ``LinkDoRepozytorium``."""
    from dspace_api.links import rozpoznaj_link_do_repozytorium, url_z_handle

    tekst = (self.cleaned_data.get(POLE_RECZNE) or "").strip()
    if not tekst:
        return None
    link = rozpoznaj_link_do_repozytorium(tekst)
    if not link.url and url_z_handle(self._dspace_uczelnia, link.handle) is None:
        raise forms.ValidationError(
            "Z samego handle nie da się zbudować linku, bo uczelnia nie "
            "ma ustawionego adresu repozytorium. Wklej pełny adres pracy "
            "w repozytorium (https://…)."
        )
    return link
