import urllib

from django.contrib import messages
from django.contrib.postgres.aggregates.general import StringAgg
from django.db import connection, transaction
from django.db.models import CharField, Count, F
from django.db.models.functions import Cast
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.translation import gettext
from django.views.generic import FormView
from django_filters.views import FilterView
from django_tables2 import SingleTableMixin

from nowe_raporty.views import BaseRaportAuthMixin
from raport_slotow.core import autorzy_zerowi
from raport_slotow.filters import RaportZerowyFilter
from raport_slotow.forms.zerowy import RaportSlotowZerowyParametryFormularz
from raport_slotow.models import RaportZerowyEntry
from raport_slotow.tables import RaportSlotowZerowyTable
from raport_slotow.uczelnia_helper import uczelnia_dla_odczytu
from raport_slotow.util import MyExportMixin, create_temporary_table_as


class RaportSlotowZerowyParametry(BaseRaportAuthMixin, FormView):
    form_class = RaportSlotowZerowyParametryFormularz
    uczelnia_attr = "pokazuj_raport_slotow_zerowy"
    template_name = "raport_slotow/raport_slotow_zerowy_zamowienie.html"


class RaportSlotowZerowyWyniki(
    BaseRaportAuthMixin, MyExportMixin, SingleTableMixin, FilterView
):
    """Pokazuje listę wszystkich autorów, którzy mają zadeklarowane dziedziny naukowe
    ale nie posiadają slotów za konkretny rok.
    """

    template_name = "raport_slotow/raport_slotow_zerowy.html"
    uczelnia_attr = "pokazuj_raport_slotow_zerowy"
    filterset_class = RaportZerowyFilter
    table_class = RaportSlotowZerowyTable

    min_pk = None

    def get_context_data(self, *args, **kwargs):
        context = super().get_context_data(**kwargs)
        context["export_link"] = urllib.parse.urlencode(
            dict(self.request.GET, **{"_export": "xlsx"}), doseq=True
        )
        context["min_pk"] = self.form.cleaned_data["min_pk"]
        context["data"] = self.form.cleaned_data

        return context

    def get(self, request, *args, **kwargs):
        # Parse GET data via form
        self.form = RaportSlotowZerowyParametryFormularz(data=request.GET)
        if not self.form.is_valid():
            messages.info(
                request,
                gettext(
                    "Podane parametry raportu nie przeszły walidacji. "
                    "Spróbuj ponownie. "
                ),
            )
            return HttpResponseRedirect(
                reverse("raport_slotow:raport-slotow-zerowy-parametry")
            )

        return super().get(request, *args, **kwargs)

    @transaction.atomic
    def render_to_response(self, context, **kwargs):
        # Kod z django_tables2/export/views.py
        # Napis przycisku zależy od języka interfejsu (FD 669) — akceptujemy
        # polski i bieżący, gdyby język zmienił się między wczytaniem
        # formularza a kliknięciem.
        if self.request.GET.get("submit") in ("Pobierz XLS", gettext("Pobierz XLS")):
            return self.create_export("xlsx")

        response = super().render_to_response(context, **kwargs)
        if hasattr(response, "render"):
            # Wynik czyta z tabeli TYMCZASOWEJ (sesyjnej) PostgreSQL. Render
            # musi się odbyć jeszcze w ciele widoku — pod ASGI leniwy render
            # TemplateResponse leci osobnym sync_to_async-chunkiem i inny
            # request współdzielący wątek może w międzyczasie zamknąć
            # połączenie (temp table znika → "relacja nie istnieje").
            response.render()
        return response

    def get_queryset(self):
        od_roku = self.form.cleaned_data["od_roku"]

        do_roku = self.form.cleaned_data["do_roku"]

        # Strona 'existent' (punkty) zawężona do uczelni oglądającego —
        # autor z punktami na innej uczelni nie może „znikać" z raportu
        # zerowego tej uczelni. Strona 'defined' (deklaracje) pozostaje
        # globalna (deklaracja dyscypliny jest niezależna od afiliacji).
        request = getattr(self, "request", None)
        uczelnia = uczelnia_dla_odczytu(request) if request is not None else None

        res = autorzy_zerowi(
            min_pk=self.form.cleaned_data["min_pk"],
            od_roku=od_roku,
            do_roku=do_roku,
            uczelnia=uczelnia,
        )
        create_temporary_table_as("raport_slotow_raportzerowyentry", res)
        with connection.cursor() as cursor:
            cursor.execute(
                "ALTER TABLE raport_slotow_raportzerowyentry ADD COLUMN id SERIAL"
            )

            # Django <5 compiled set operations (EXCEPT/UNION) with anonymous
            # column aliases (col1, col2, col3); Django 5+ preserves the
            # left-hand SELECT's names instead (autor_id, rok, dyscyplina_id).
            # Discover the actual column order and rename to what the
            # RaportZerowyEntry model expects.
            cursor.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'raport_slotow_raportzerowyentry' "
                "ORDER BY ordinal_position"
            )
            existing = [row[0] for row in cursor.fetchall() if row[0] != "id"]
            target = ["autor_id", "rok", "dyscyplina_naukowa_id"]
            for old, new in zip(existing, target, strict=True):
                if old != new:
                    cursor.execute(
                        f"ALTER TABLE raport_slotow_raportzerowyentry "
                        f"RENAME COLUMN {old} TO {new}"
                    )

        qset = RaportZerowyEntry.objects.group_by(
            "autor", "dyscyplina_naukowa"
        ).annotate(
            lata=StringAgg(Cast("rok", CharField()), ", ", order_by=("rok",)),
            ile_lat=Count("rok"),
            ile_deklaracji=Count("dyscyplina_naukowa"),
        )

        if (
            self.form.cleaned_data["rodzaj_raportu"]
            == RaportSlotowZerowyParametryFormularz.RodzajeRaportu.SUMA_LAT
        ):
            qset = qset.filter(ile_lat=F("ile_deklaracji"))

        return qset
