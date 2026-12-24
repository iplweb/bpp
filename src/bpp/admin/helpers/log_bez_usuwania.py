from django.core.exceptions import PermissionDenied


class LogBezUsuwaniaMixin:
    """Log, którego wpisów nie można usuwać ręcznie — także superużytkownik.

    Celowo NIE przez ``has_delete_permission = False``: admin sprawdza to
    uprawnienie również przy usuwaniu obiektów, z którymi wpis znika
    kaskadowo (źródło, konto użytkownika), i nie pozwoliłby ich usunąć.
    Dlatego ``has_delete_permission`` zostaje przy superużytkowniku,
    a zablokowane są ekrany samego logu: przycisk, strona i akcja zbiorcza.
    """

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def change_view(self, request, object_id, form_url="", extra_context=None):
        extra_context = {**(extra_context or {}), "show_delete": False}
        return super().change_view(request, object_id, form_url, extra_context)

    def delete_view(self, request, object_id, extra_context=None):
        raise PermissionDenied("Wpisów logu nie można usuwać.")

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions
