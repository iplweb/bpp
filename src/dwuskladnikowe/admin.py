from django.contrib import admin
from django.http import HttpResponseRedirect
from django.urls import reverse

from dwuskladnikowe.models import Wymog2FA


@admin.register(Wymog2FA)
class Wymog2FAAdmin(admin.ModelAdmin):
    """Jedno ustawienie całej instalacji — lista prowadzi od razu do niego."""

    radio_fields = {"kogo": admin.VERTICAL}

    def changelist_view(self, request, extra_context=None):
        if not self.has_view_permission(request):
            return super().changelist_view(request, extra_context)
        Wymog2FA.objects.get_or_create(pk=1)
        return HttpResponseRedirect(
            reverse("admin:dwuskladnikowe_wymog2fa_change", args=[1])
        )

    # Dotyczy także superużytkowników, więc ustawia to tylko superużytkownik.
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
