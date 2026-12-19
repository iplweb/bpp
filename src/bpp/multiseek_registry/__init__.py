from django.db.models import Case, Q, TextField, When
from django.utils.translation import gettext_lazy as _
from multiseek.logic import Ordering, UnknownField, create_registry

from bpp.models import Rekord

from .dawne_etykiety import pole_po_etykiecie
from .fields import *  # noqa
from .reports import multiseek_report_types

registry = create_registry(
    Rekord,
    *multiseek_fields,  # noqa
    ordering=[
        Ordering("", _("(nieistotne)")),
        Ordering("tytul_oryginalny", _("tytuł oryginalny")),
        Ordering("rok", _("rok")),
        Ordering("impact_factor", _("impact factor")),
        Ordering("liczba_cytowan", _("liczba cytowań")),
        Ordering("liczba_autorow", _("liczba autorów")),
        Ordering("punkty_kbn", _("punkty MNiSW")),
        Ordering("charakter_formalny__nazwa", _("charakter formalny")),
        Ordering("typ_kbn__nazwa", _("typ MNiSW")),
        Ordering("zrodlo_lub_nadrzedne", _("źródło/wyd.nadrz.")),
        Ordering("utworzono", _("utworzono")),
        Ordering("ostatnio_zmieniony", _("ostatnio zmieniony")),
    ],
    default_ordering=["-rok", ""],
    report_types=multiseek_report_types,
)


def _get_default_queryset_for_model():
    return Rekord.objects.all().annotate(
        zrodlo_lub_nadrzedne=Case(
            When(
                Q(zrodlo_id=None),
                then="wydawnictwo_nadrzedne__tytul_oryginalny",
            ),
            When(
                Q(wydawnictwo_nadrzedne_id=None),
                then="zrodlo__nazwa",
            ),
            output_field=TextField(),
        )
    )


registry.get_default_queryset_for_model = _get_default_queryset_for_model

# Sortowanie najwyżej na 2 poziomach (multiseek domyślnie daje 3). Formularze
# zapisane wcześniej z trzecim kryterium działają — trzecie jest pomijane.
# Etykiety typów raportu i sortowania są tłumaczone (FD 669): formularz
# zapisuje je NUMEREM pozycji, nie tekstem. Etykiety PÓL też są tłumaczone;
# multiseek rozpoznaje pole po etykiecie, więc szukamy jej we wszystkich
# językach interfejsu (``dawne_etykiety.pole_po_etykiecie``).
registry.order_boxes = [_("Sortuj według"), _("następnie")]


def _get_fields(self, request):
    """Ta funkcja sortuje pola zgodnie z ustawieniem pola ui_order (czyli bazodanowy
    sort_order obiektu BppMultiseekVisibility) i zwraca je w kolejności.

    Kolejność bierzemy przez ``kolejnosc(request)``, czyli z ustawień
    wczytanych raz dla requestu (``mixins.widocznosci``), a nie przez
    ``ui_order``, które czyta bazę osobno dla każdego pola.
    """

    def _kolejnosc(pole):
        if hasattr(pole, "kolejnosc"):
            return pole.kolejnosc(request)
        return pole.ui_order

    return sorted((x for x in self.fields if x.enabled(request)), key=_kolejnosc)


registry.get_fields = lambda request, registry=registry: _get_fields(registry, request)


def _get_field_by_name(nazwa, registry=registry):
    """Pole po etykiecie — także DAWNEJ albo w innym języku interfejsu
    (patrz ``dawne_etykiety.py``).

    Nieznana etykieta to ``UnknownField`` (bazowa metoda zwraca ``None``,
    przez co odtwarzanie formularza kończyło się ``AttributeError``); widoki
    wyszukiwarki łapią ten wyjątek i czyszczą formularz zamiast zwracać 500.
    """
    pole = pole_po_etykiecie(nazwa, registry)
    if pole is not None:
        return pole
    raise UnknownField(f"Nieznane pole wyszukiwarki: {nazwa!r}")


registry.get_field_by_name = _get_field_by_name
