from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.html import escape
from django.utils.safestring import mark_safe

from bpp.admin.core import DynamicAdminFilterMixin
from bpp.admin.helpers.pbn_api.uprawnienia import (
    KOMUNIKAT_BRAK_UPRAWNIEN,
    WysylkaDoPBNAdminMixin,
    akcja_wysylajaca_do_pbn,
)
from bpp.admin.helpers.site_filtered import SiteFilteredAdminMixin
from bpp.permissions import moze_wprowadzac_dane
from pbn_api.exceptions import AlreadyEnqueuedError

from .models import OperacjaNaWpisieZablokowana, PBN_Export_Queue

User = get_user_model()


class ZamowilUniqueFilter(admin.SimpleListFilter):
    """Custom filter that shows only users who have ordered PBN exports"""

    title = "zamówił"
    parameter_name = "zamowil"

    def lookups(self, request, model_admin):
        # Get unique user IDs from PBN_Export_Queue
        user_ids = (
            PBN_Export_Queue.objects.values_list("zamowil", flat=True)
            .distinct()
            .order_by("zamowil")
        )

        # Fetch only those users and return as choices
        users = User.objects.filter(id__in=user_ids).order_by("username")
        return [(user.id, str(user)) for user in users]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(zamowil=self.value())
        return queryset


class RenderHTMLWidget(forms.Textarea):
    def render(self, name, value, renderer, attrs=None):
        # value bywa treścią błędu z PBN (niezaufana) — escapujemy przed
        # zamianą \n na <br>, żeby nie wpuścić HTML-a do panelu admina.
        # xss-ok: escape() przed zamianą \n na <br>
        return mark_safe(escape(value or "").replace("\n", "<br>"))


@admin.register(PBN_Export_Queue)
class PBN_Export_QueueAdmin(
    WysylkaDoPBNAdminMixin,
    SiteFilteredAdminMixin,
    DynamicAdminFilterMixin,
    admin.ModelAdmin,
):
    uczelnia_field_path = "uczelnia"
    list_per_page = 10

    def get_list_display(self, request):
        # Praca współautorska idzie do PBN osobno z każdej uczelni — przy
        # kilku uczelniach widać, z której jest dany wpis.
        ret = list(super().get_list_display(request))
        if PBN_Export_Queue._wiele_uczelni_w_systemie() and "uczelnia" not in ret:
            ret.insert(2, "uczelnia")
        return ret

    def get_list_filter(self, request):
        ret = list(super().get_list_filter(request))
        if PBN_Export_Queue._wiele_uczelni_w_systemie() and "uczelnia" not in ret:
            ret.append("uczelnia")
        return ret

    list_display = [
        "rekord_do_wysylki",
        "operacja",
        "object_id",
        "zamowil",
        "wysylke_podjeto",
        "wysylke_zakonczono",
        "ilosc_prob",
        "zakonczono_pomyslnie",
        "retry_after_user_authorised",
    ]

    search_fields = ["zamowil__username", "zamowil__email"]

    list_filter = [
        ZamowilUniqueFilter,
        "operacja",
        "zakonczono_pomyslnie",
        "retry_after_user_authorised",
    ]

    date_hierarchy = "zamowiono"

    readonly_fields = [
        "object_id",
        "content_type",
        "operacja",
        # Uczelnia wyznacza profil PBN i token wysyłki — zmiana w gotowym
        # wpisie wysłałaby pracę na cudzy profil.
        "uczelnia",
        "zamowiono",
        "zamowil",
        "wysylke_podjeto",
        "wysylke_zakonczono",
        "ilosc_prob",
        "zakonczono_pomyslnie",
        "retry_after_user_authorised",
    ]

    def has_delete_permission(self, request, obj=None):
        # Zleceń WYCOFANIA nie usuwa się z kolejki — nigdy
        # (``PBN_Export_Queue.delete``).
        if obj is not None and obj.operacja == PBN_Export_Queue.Operacja.WYCOFANIE:
            return False
        if request.user.is_superuser:
            return True
        if obj is not None and obj.zamowil == request.user:
            return True
        return False

    from django.db import models

    formfield_overrides = {models.TextField: {"widget": RenderHTMLWidget}}

    def _resend_single_item(self, obj: PBN_Export_Queue, user, message_suffix=""):
        """Common logic for resending a single PBN export queue item.

        :return: True gdy zlecono ponowną wysyłkę, False gdy pominięto
            (dla rekordu istnieje już aktywny wpis w kolejce)."""
        try:
            obj.prepare_for_resend(user=user, message_suffix=message_suffix)
        except AlreadyEnqueuedError:
            return False
        obj.sprobuj_wyslac_do_pbn()
        return True

    @akcja_wysylajaca_do_pbn
    def resend_to_pbn_action(self, request, queryset):
        from django.core.cache import cache

        from pbn_export_queue.tasks import LOCK_PREFIX

        # Limit do 50 rekordów na raz
        limited_queryset = list(queryset[:50])
        count = 0
        skipped = 0

        for obj in limited_queryset:
            # Sprawdź czy nie ma już locka dla tego elementu
            lock_key = f"{LOCK_PREFIX}{obj.pk}"
            if not cache.get(lock_key):
                if self._resend_single_item(obj, request.user, " (akcja masowa)"):
                    count += 1
                else:
                    skipped += 1
            else:
                skipped += 1

        msg = f"Ponowiono wysyłkę do PBN dla {count} elementów"
        if skipped > 0:
            msg += f" ({skipped} pominięto - w trakcie przetwarzania)"
        if queryset.count() > 50:
            msg += (
                f". Uwaga: wybrano {queryset.count()} rekordów, przetworzono tylko 50."
            )

        self.message_user(request, msg)

    resend_to_pbn_action.short_description = "Wyślij ponownie"

    actions = [resend_to_pbn_action]

    def delete_model(self, request, obj):
        try:
            obj.delete()
        except OperacjaNaWpisieZablokowana as e:
            self.message_user(request, str(e), level=messages.ERROR)

    def delete_queryset(self, request, queryset):
        """Masowe usuwanie per wpis (te same reguły co ``delete()``):
        zlecenia wycofania i wpisy w trakcie wysyłki zostają."""
        for obj in queryset:
            try:
                obj.delete()
            except OperacjaNaWpisieZablokowana as e:
                self.message_user(request, f"{obj}: {e}", level=messages.WARNING)

    def save_form(self, request, form, change):
        return form.save(commit=False)

    def response_change(self, request, obj):
        if "_resend_to_pbn" in request.POST:
            if not moze_wprowadzac_dane(request.user):
                # Ta sama bramka co akcja „Wyślij ponownie” na liście.
                self.message_user(request, KOMUNIKAT_BRAK_UPRAWNIEN, messages.ERROR)
            elif self._resend_single_item(obj, request.user):
                self.message_user(request, f"Ponowiono wysyłkę do PBN: {obj}")
            else:
                self.message_user(
                    request,
                    f"Rekord jest już w kolejce do wysyłki — nie ponawiam: {obj}",
                    level=messages.INFO,
                )
            return HttpResponseRedirect(
                reverse(
                    f"admin:{obj._meta.app_label}_{obj._meta.model_name}_change",
                    args=[obj.pk],
                )
            )
        return super().response_change(request, obj)

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        # Uczyń FAKTYCZNIE readonly :-)
        messages.error(
            request,
            "Obiekt NIE został zapisany -- nie można edytować tej części serwisu.",
        )
        return
