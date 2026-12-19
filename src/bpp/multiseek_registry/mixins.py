from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import translation

from bpp.models.multiseek import BppMultiseekVisibility

#: Atrybut requestu z ustawieniami widoczności wczytanymi raz na żądanie.
_ATRYBUT_REQUESTU = "_bpp_multiseek_widocznosc"


def widocznosci(request=None):
    """Wszystkie ustawienia widoczności pól wyszukiwarki: ``field_name`` → wiersz.

    Jedno zapytanie na żądanie zamiast kilku na KAŻDE z ~60 pól (formularz
    wyszukiwarki robił ich ponad 300 przy każdym wyświetleniu). Wynik
    trzymamy na obiekcie ``request``, więc żyje tylko do końca żądania —
    zmiana w adminie jest widoczna od następnego. Na produkcji samo
    zapytanie obsługuje cacheops (``bpp.bppmultiseekvisibility`` w
    ``CACHEOPS``), który unieważnia je przy zapisie.

    Bez requestu (testy, kod spoza widoków) czytamy z bazy za każdym razem.
    """
    if request is not None:
        zapamietane = getattr(request, _ATRYBUT_REQUESTU, None)
        if zapamietane is not None:
            return zapamietane

    wynik = {vis.field_name: vis for vis in BppMultiseekVisibility.objects.all()}

    if request is not None:
        setattr(request, _ATRYBUT_REQUESTU, wynik)
    return wynik


class BppMultiseekVisibilityMixin:
    """Klasa zapewniająca funkcję .enable, która to z kolei odpytuje bazę danych
    o dostępność lub niedostępność danego obiektu dla danego użytkownika."""

    def _nazwa_widocznosci(self):
        if (
            hasattr(self, "bpp_multiseek_visibility_field_name")
            and self.bpp_multiseek_visibility_field_name
        ):
            return self.bpp_multiseek_visibility_field_name
        return self.field_name

    def _etykieta_pl(self):
        """Etykieta po polsku — tę trzymamy w bazie (panel jest po polsku), bez
        względu na język strony, z której przyszło żądanie (FD 669)."""
        with translation.override("pl"):
            return str(self.label)

    def _utworz(self, field_name):
        """Utwórz brakujący wiersz — dzieje się to RAZ w życiu bazy dla pola."""
        max_sort_order = BppMultiseekVisibility.objects.aggregate(Max("sort_order"))
        try:
            with transaction.atomic():
                return BppMultiseekVisibility.objects.create(
                    field_name=field_name,
                    label=self._etykieta_pl(),
                    public=self.public,
                    authenticated=True,
                    staff=True,
                    sort_order=(max_sort_order["sort_order__max"] or 0) + 1,
                )
        except IntegrityError:
            # Równoległe żądanie utworzyło wiersz pierwsze (unikalne
            # ``field_name``) — bierzemy jego.
            return BppMultiseekVisibility.objects.get(field_name=field_name)

    def _get_or_create(self, request=None):
        field_name = self._nazwa_widocznosci()
        wszystkie = widocznosci(request)
        vis = wszystkie.get(field_name)

        if vis is None:
            vis = self._utworz(field_name)
            wszystkie[field_name] = vis
        elif vis.label != self._etykieta_pl():
            # Etykieta zmieniona w kodzie — zapis tylko raz, potem już się
            # zgadza.
            vis.label = self._etykieta_pl()
            vis.save(update_fields=["label"])

        return vis

    @property
    def visibility_options(self):
        return self._get_or_create()

    def option_enabled(self, request=None):
        return True

    @property
    def ui_order(self):
        return self.visibility_options.sort_order

    def kolejnosc(self, request=None):
        """``ui_order`` z ustawień wczytanych raz dla requestu."""
        return self._get_or_create(request).sort_order

    def enabled(self, request=None):
        # Multi-hosted: przekazujemy request niżej, żeby option_enabled mogło
        # ustalić uczelnię z hosta (np. IndexCopernicus → pokazuj_index_copernicus).
        if not self.option_enabled(request):
            return False

        vis = self._get_or_create(request)

        if request is None or not request.user.is_authenticated:
            # Jeżeli nie został podany parametr 'request' lub użytkownik jest anonimowy
            # to zwróc wartość parametru 'widoczny dla wszystkich'
            return vis.public

        if request.user.is_staff:
            return vis.staff

        if request.user.is_authenticated:
            return vis.authenticated

        raise NotImplementedError("This should not happen")
