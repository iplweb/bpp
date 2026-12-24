"""Jednorazowa sanityzacja istniejących pól „informacje”, „szczegóły”, „uwagi”.

Save-hook (``ModelZeSzczegolami.save()``) czyści te pola przy każdym zapisie
przez ``safe_html``, ale dane zapisane przed zawężeniem atrybutu ``style``
do właściwości formatujących tekst mogą nadal zawierać np. ``position`` czy
``z-index``. Pola trafiają przez ``|safe`` do opisu bibliograficznego
(i ``opis_bibliograficzny_cache``), więc trzeba je przepisać. Komenda
przechodzi konkretne modele dziedziczące po ``ModelZeSzczegolami``
i — z opcją ``--napraw`` — zapisuje zmiany (``save()`` wyzwala też
przebudowę ``opis_bibliograficzny_cache`` przez denorm).

Bez ``--napraw`` tylko raportuje, ile rekordów wymagałoby zmiany.
"""

from django.apps import apps
from django.core.management.base import BaseCommand
from django.db.models import Q

from bpp.models.abstract.metadata import ModelZeSzczegolami
from bpp.util import sanityzuj_jesli_html

POLA = ("informacje", "szczegoly", "uwagi")


def _modele_ze_szczegolami():
    out = []
    for m in apps.get_models():
        # Pomijamy modele niezarządzane (np. ``Rekord`` to SQL VIEW).
        if m._meta.abstract or not m._meta.managed:
            continue
        if issubclass(m, ModelZeSzczegolami):
            out.append(m)
    return sorted(out, key=lambda m: m.__name__)


class Command(BaseCommand):
    help = (
        "Sanityzuje istniejące pola informacje/szczegóły/uwagi rekordów "
        "(atrybut style tylko z dozwolonymi właściwościami)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--napraw",
            action="store_true",
            help="Zapisz zmiany (domyślnie tylko raport).",
        )

    @staticmethod
    def _przypisz_czyste_pola(obj):
        """Ustaw na obiekcie sanityzowane pola; zwróć listę zmienionych."""
        fields = []
        for pole in POLA:
            stara = getattr(obj, pole)
            nowa = sanityzuj_jesli_html(stara)
            if nowa != stara:
                setattr(obj, pole, nowa)
                fields.append(pole)
        return fields

    def _sanityzuj_model(self, model, napraw):
        flt = Q()
        for pole in POLA:
            flt |= Q(**{f"{pole}__icontains": "style"})

        zmienione = 0
        for obj in model.objects.filter(flt).iterator():
            fields = self._przypisz_czyste_pola(obj)
            if not fields:
                continue
            zmienione += 1
            if napraw:
                # save() (nie update()) — wyzwala denorm → przebudowa
                # opis_bibliograficzny_cache z czystych pól.
                obj.save(update_fields=fields)
        return zmienione

    def handle(self, *args, **options):
        napraw = options["napraw"]
        laczna_zmiana = 0

        for model in _modele_ze_szczegolami():
            zmienione = self._sanityzuj_model(model, napraw)
            if zmienione:
                laczna_zmiana += zmienione
                self.stdout.write(f"{model.__name__}: {zmienione} rekordów")

        czasownik = "naprawiono" if napraw else "do naprawy"
        self.stdout.write(
            self.style.SUCCESS(f"Łącznie {czasownik}: {laczna_zmiana} rekordów.")
        )
        if not napraw and laczna_zmiana:
            self.stdout.write("Uruchom ponownie z --napraw, aby zapisać zmiany.")
