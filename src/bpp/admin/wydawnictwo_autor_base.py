from django.contrib import admin
from django.contrib.admin.templatetags.admin_urls import add_preserved_filters
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils.text import Truncator

from bpp.admin.core import DynamicAdminFilterMixin, generuj_formularz_dla_autorow
from bpp.admin.helpers import get_rekord_id_from_GET_qs
from bpp.admin.helpers.sortable import BppSortableAdminMixin
from bpp.util import safe_tytul_html


class Wydawnictwo_Autor_Base(
    DynamicAdminFilterMixin, BppSortableAdminMixin, admin.ModelAdmin
):
    # Wartosci do ustawienia dla developera:

    klasa_autora = None  # Wydawnictwo_Ciagle_Autor
    base_rekord_class = None  # Wydawnictwo_Ciagle
    change_list_template = None  # "admin/bpp/wydawnictwo_ciagle_autor/change_list.html"

    # Poniżej nie zmieniamy

    show_full_result_count = False

    ordering = ["kolejnosc"]
    list_select_related = [
        "rekord",
        "jednostka",
        "autor",
        "jednostka__wydzial",
        "typ_odpowiedzialnosci",
    ]
    list_display = [
        "rekord_short",
        "autor",
        "jednostka",
        "zapisany_jako",
        "typ_odpowiedzialnosci",
        "afiliuje",
        "zatrudniony",
        "upowaznienie_pbn",
        "dyscyplina_naukowa",
        "przypieta",
        # "procent",
        "kolejnosc",
    ]
    list_filter = [
        "zatrudniony",
        "afiliuje",
        "upowaznienie_pbn",
        "dyscyplina_naukowa",
        "przypieta",
        "data_oswiadczenia",
    ]
    search_fields = [
        "rekord__tytul_oryginalny",
        "rekord__rok",
        "jednostka__nazwa",
        "autor__nazwisko",
        "autor__imiona",
    ]

    @property
    def form(self):
        return generuj_formularz_dla_autorow(
            self.klasa_autora, include_dyscyplina=True, include_rekord=True
        )

    # @admin.display(description="Rekord", ordering="rekord__tytul_oryginalny")
    def rekord_short(self, obj):
        tytul = safe_tytul_html(obj.rekord.tytul_oryginalny or "")
        # xss-ok: tytuł po safe_tytul_html, Truncator(html=True) domyka tagi
        return mark_safe(Truncator(tytul).chars(100, html=True))

    rekord_short.short_description = "Rekord"
    rekord_short.ordering = "rekord__tytul_oryginalny"

    list_per_page = 500

    def changelist_view(self, request, extra_context=None):
        if extra_context is None:
            extra_context = {}

        # Jeżeli jest podany parametr z ID rekordu w filtrowaniu, to można
        # przekazać go do templatki celem pokazania przycisku "Edycja rekordu".
        # Rodzica szukamy przez ``global_objects`` — rekord w koszu nadal
        # istnieje (szablon pokazuje wtedy komunikat zamiast listy autorów).
        v = request.GET.get("rekord__id__exact")
        if v:
            try:
                rekord_id = int(v)
            except (ValueError, TypeError):
                rekord_id = None  # śmieciowy parametr — zwykła lista bez rekordu

            if rekord_id is not None:
                extra_context["rekord_id"] = rekord_id
                try:
                    rec = self.base_rekord_class.global_objects.get(pk=rekord_id)
                except self.base_rekord_class.DoesNotExist:
                    extra_context["rekord_nie_istnieje"] = True
                else:
                    extra_context["rekord"] = rec
                    extra_context["rekord_w_koszu"] = rec.deleted_at is not None
                    extra_context["rekord_change_url"] = reverse(
                        f"admin:{rec._meta.app_label}_{rec._meta.model_name}_change",
                        args=(rec.pk,),
                        current_app=self.admin_site.name,
                    )

        return super().changelist_view(request=request, extra_context=extra_context)

    @staticmethod
    def get_extra_model_filters(request):
        if request.POST.get("rekord_id"):
            return {"rekord__id__iexact": request.POST.get("rekord_id")}
        return {}

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "rekord":
            # setting the user from the request object
            # kwargs["initial"] = 55  # request.user.id
            # making the field readonly
            kwargs["disabled"] = True
            kwargs["initial"] = get_rekord_id_from_GET_qs(request)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def get_changeform_initial_data(self, request):
        ret = super().get_changeform_initial_data(request)
        rekord_id = get_rekord_id_from_GET_qs(request)
        # ret["rekord_pk"] = rekord_id
        ret["rekord"] = rekord_id
        return ret

    def _response_post_save(self, request, obj):
        opts = self.model._meta
        if self.has_view_or_change_permission(request):
            post_url = reverse(
                f"admin:{opts.app_label}_{opts.model_name}_changelist",
                current_app=self.admin_site.name,
            )
            preserved_filters = self.get_preserved_filters(request)
            if "rekord__id__exact" not in preserved_filters:
                preserved_filters += f"rekord__id__exact={obj.rekord.pk}"
            post_url = add_preserved_filters(
                {"preserved_filters": preserved_filters, "opts": opts}, post_url
            )
        else:
            post_url = reverse("admin:index", current_app=self.admin_site.name)
        return HttpResponseRedirect(post_url)
