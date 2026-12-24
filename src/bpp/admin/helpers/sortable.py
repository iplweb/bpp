from adminsortable2.admin import SortableAdminMixin
from django import forms

ACTIONS_DJANGO = "admin/js/actions.js"


class BppSortableAdminMixin(SortableAdminMixin):
    """``SortableAdminMixin`` zgodny z Grappelli.

    adminsortable2 podmienia ``admin/js/actions.js`` na własną kopię skryptu
    z czystego Django. Ta szuka ``#changelist-form`` i ``div.actions``, a w
    szablonach Grappelli są ``#grp-changelist-form`` i
    ``div.grp-changelist-actions`` — skrypt padał, licznik zaznaczonych stał
    na zerze, a zaznaczone wiersze się nie podświetlały. Przywracamy skrypt
    Grappelli (pod tą samą ścieżką statyczną).
    """

    @property
    def media(self):
        media = super().media
        js = []
        for plik in media._js:
            # Django 6.1 owija ścieżki w ``Script``, a ``str()`` daje cały znacznik.
            if getattr(plik, "_path", str(plik)).startswith(
                "adminsortable2/js/actions-"
            ):
                js += ["bpp/js/sortable-akcje.js", ACTIONS_DJANGO]
            else:
                js.append(plik)
        return forms.Media(css=media._css, js=js)
