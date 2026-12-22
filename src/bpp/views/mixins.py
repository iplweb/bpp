from braces.views._access import AccessMixin
from django.http import Http404
from django.shortcuts import redirect

from bpp.models import OpcjaWyswietlaniaField, Uczelnia


class UczelniaSettingRequiredMixin(AccessMixin):
    """Mixin wymagający ustawienia obiektu uczelnia; do ukrywania stron
    w przypadku ustawienia "pokazuj_nigdy", do sprawdzania loginu dla
    "pokazuj_zalogowanym", do przepuszczania zawsze w przypadku "pokazuj_zawsze"

    Opcjonalnie od zalogowanych mozna wymagac konkretnej grupy, przykladowo
    GR_RAPORTY_WYSWIETLANIE
    """

    uczelnia_attr = None
    group_required = None

    def dispatch(self, request, *args, **kwargs):
        res = OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE

        uczelnia = Uczelnia.objects.get_for_request(request)

        if uczelnia:
            res = getattr(uczelnia, self.uczelnia_attr)

        if res == OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE:
            pass

        elif res == OpcjaWyswietlaniaField.POKAZUJ_NIGDY:
            raise Http404

        elif res == OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM:
            if not request.user.is_authenticated:
                return self.handle_no_permission(request)

            if self.group_required and self.group_required:
                # Jeżeli wymagana jest jakas grupa to wymagaj jej od zalogowanych
                if (
                    not request.user.is_superuser
                    and not request.user.groups.filter(
                        name=self.group_required
                    ).exists()
                ):
                    return self.handle_no_permission(request)

        elif res == OpcjaWyswietlaniaField.POKAZUJ_GDY_W_ZESPOLE:
            if not request.user.is_staff:
                return self.handle_no_permission(request)

        else:
            raise NotImplementedError

        return super().dispatch(request, *args, **kwargs)


class PrzekierujGdyPustaListaMixin:
    """Pusta lista (np. importów użytkownika) przekierowuje od razu na
    formularz nowego obiektu — ``url_gdy_pusta`` to nazwa adresu.

    Dawniej robił to skrypt inline w szablonie (``location.href = …``),
    który blokowałaby polityka CSP bez ``'unsafe-inline'``.
    """

    url_gdy_pusta = None

    def get(self, request, *args, **kwargs):
        odpowiedz = super().get(request, *args, **kwargs)
        if not self.object_list.exists():
            return redirect(self.url_gdy_pusta)
        return odpowiedz
