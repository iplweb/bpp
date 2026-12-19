from django.contrib.auth.mixins import UserPassesTestMixin
from django.shortcuts import get_object_or_404

from bpp.const import GR_WPROWADZANIE_DANYCH


def scope_import_do_uczelni(qs, request, uczelnia_path="uczelnia"):
    """Zawęź queryset importera do uczelni oglądającego (multi-hosted).

    Importer publikacji to WSPÓLNY warsztat redaktorów: w obrębie jednej
    uczelni redaktorzy widzą i kontynuują nawzajem swoje sesje/paczki. Ale w
    trybie multi-host dane jednej uczelni NIE mogą wyciec do redaktora innej
    (uwagi #2/#3 reviewera — dotąd obiekty pobierano po samym ``pk``).

    No-op (pełny dostęp), gdy:

    * user jest superuserem (admin cross-uczelnia widzi wszystko),
    * w systemie jest dokładnie jedna uczelnia (single-install — filtr zbędny),
    * brak mapowania Site→Uczelnia (``uczelnia is None``) — jak reszta systemu
      nie izolujemy (nie chcemy nagle ukryć wszystkiego).

    ``uczelnia_path`` — ścieżka ORM do FK uczelni: ``"uczelnia"`` dla
    ``ImportSession``/``MultipleWorksImport``, ``"parent__uczelnia"`` dla wpisu
    paczki (``MultipleWorksImportEntry``).
    """
    from bpp.models import Uczelnia
    from bpp.util.uczelnia_scope import tylko_jedna_uczelnia

    if request.user.is_superuser or tylko_jedna_uczelnia():
        return qs
    uczelnia = Uczelnia.objects.get_for_request(request)
    if uczelnia is None:
        return qs
    return qs.filter(**{uczelnia_path: uczelnia})


def moze_uzywac_importera(user):
    """Czy użytkownik ma dostęp do importera publikacji (superuser albo grupa
    „wprowadzanie danych”)."""
    return user.is_superuser or user.groups.filter(name=GR_WPROWADZANIE_DANYCH).exists()


class SesjaZakonczona(Exception):
    """Próba zmiany sesji importu, z której praca została już utworzona."""

    def __init__(self, session):
        super().__init__(session.pk)
        self.session = session


#: Metody HTTP, które niczego nie zmieniają.
BEZPIECZNE_METODY = frozenset({"GET", "HEAD", "OPTIONS"})


class ImporterPermissionMixin(UserPassesTestMixin):
    def dispatch(self, request, *args, **kwargs):
        try:
            return super().dispatch(request, *args, **kwargs)
        except SesjaZakonczona as e:
            return _odmowa_zmiany_zakonczonej(request, e.session)

    def test_func(self):
        return moze_uzywac_importera(self.request.user)

    def scope_do_uczelni(self, qs, uczelnia_path="uczelnia"):
        """Zawęź queryset do uczelni oglądającego (patrz
        :func:`scope_import_do_uczelni`)."""
        return scope_import_do_uczelni(qs, self.request, uczelnia_path)

    def get_scoped_or_404(self, model, uczelnia_path="uczelnia", **kwargs):
        """``get_object_or_404`` zawężone do uczelni oglądającego. Obiekt spoza
        uczelni redaktora daje 404 (nie da się go odczytać ani zmodyfikować)."""
        qs = self.scope_do_uczelni(model._default_manager.all(), uczelnia_path)
        obj = get_object_or_404(qs, **kwargs)
        if not self.ponowne_utworzenie_potwierdzone():
            _zablokuj_zmiane_zakonczonej(self.request, obj)
        return obj

    #: Widok, który po wyraźnym potwierdzeniu redaktora może ponownie
    #: utworzyć pracę z zakończonej sesji (``CreateView``).
    dopusc_ponowne_utworzenie = False

    def ponowne_utworzenie_potwierdzone(self):
        """Czy żądanie to potwierdzone na osobnej stronie ponowne utworzenie
        pracy (przycisk „Utwórz pracę ponownie”)."""
        return (
            self.dopusc_ponowne_utworzenie
            and self.request.method == "POST"
            and self.request.POST.get(POLE_POTWIERDZENIA) == "1"
        )


#: Pole formularza potwierdzającego ponowne utworzenie pracy.
POLE_POTWIERDZENIA = "potwierdz_ponowne"


def _zablokuj_zmiane_zakonczonej(request, obj):
    """Sesja, z której utworzono już pracę albo którą właśnie się tworzy,
    jest tylko do podglądu.

    Interfejs nie pokazuje dla niej przycisków zmieniających dane, ale bez
    tej blokady formularz kroku wysłany np. ze starej karty przeglądarki
    cofnąłby status (zapis weryfikacji → „Zweryfikowano”), a „Utwórz pracę”
    utworzyłoby drugi rekord. Ostatnią linią obrony (wyścig między tym
    sprawdzeniem a zapisem) jest ``ImportSession.save()``.
    """
    from .models import ImportSession

    if (
        isinstance(obj, ImportSession)
        and request.method not in BEZPIECZNE_METODY
        and obj.status
        in (ImportSession.Status.COMPLETED, ImportSession.Status.CREATING)
    ):
        raise SesjaZakonczona(obj)


def _odmowa_zmiany_zakonczonej(request, session):
    """Komunikat i powrót do podglądu zakończonej sesji (HTMX: pełne
    przekierowanie, żeby nie wstawić strony w fragment kreatora)."""
    from django.contrib import messages
    from django.http import HttpResponse, HttpResponseRedirect
    from django.utils.translation import gettext as _

    from .models import ImportSession

    # Obiekt mógł być nieaktualny (odmowa z ``save()``) — komunikat i adres
    # powrotu liczymy ze stanu w bazie.
    session.refresh_from_db(fields=["status"])
    if session.status == ImportSession.Status.CREATING:
        komunikat = _(
            "Z tej sesji importu właśnie tworzy się praca — zmian nie "
            "zapisano. Poczekaj na zakończenie tworzenia."
        )
    else:
        komunikat = _(
            "Z tej sesji importu utworzono już pracę — sesję można tylko "
            "przeglądać. Zmiany wprowadź w rekordzie w module redagowania."
        )
    messages.warning(request, komunikat)
    url = session.get_continue_url()
    if request.headers.get("HX-Request"):
        response = HttpResponse(status=200)
        response["HX-Redirect"] = url
        return response
    return HttpResponseRedirect(url)
