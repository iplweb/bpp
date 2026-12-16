"""FD 728: przypisz do jednostki domyślnej uczelni autorów, którzy w PBN
mają bieżące zatrudnienie w tej uczelni, a w BPP żadnej jej jednostki.

Domyślnie tylko pokazuje listę (nic nie zapisuje); zapis — z ``--wykonaj``.
Autorzy z jakimkolwiek przypisaniem do jednostki uczelni (także zakończonym)
nie są ruszani; przypisanie wyłącznie do jednostki obcej nie wystarcza.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from bpp.models import Autor, Uczelnia
from pbn_integrator.utils.jednostka_domyslna import (
    biezace_zatrudnienia,
    brakujace_przypisania,
    jednostka_domyslna_uczelni,
    przypisz_do_jednostki_domyslnej,
)


class Command(BaseCommand):
    help = (
        "Przypisuje do jednostki domyślnej uczelni autorów zatrudnionych w niej "
        "według PBN, a bez żadnej jej jednostki w BPP. Bez --wykonaj tylko "
        "pokazuje listę."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--uczelnia",
            help="Skrót uczelni (Uczelnia.skrot); domyślnie wszystkie z PBN UID.",
        )
        parser.add_argument(
            "--wykonaj",
            action="store_true",
            help="Zapisz przypisania (bez tej flagi — tylko podgląd).",
        )

    def handle(self, *args, uczelnia=None, wykonaj=False, **options):
        uczelnie = Uczelnia.objects.exclude(pbn_uid_id=None)
        if uczelnia:
            uczelnie = uczelnie.filter(skrot=uczelnia)
            if not uczelnie.exists():
                raise CommandError(f"Brak uczelni {uczelnia!r} z PBN UID.")
        uczelnie = list(uczelnie)

        for u in uczelnie:
            jednostka = jednostka_domyslna_uczelni(u)
            self.stdout.write(
                f"{u.skrot}: jednostka domyślna = "
                f"{jednostka.nazwa if jednostka else 'BRAK — uczelnia pominięta'}"
            )

        warunek = Q()
        for u in uczelnie:
            warunek |= Q(
                pbn_uid__versions__0__object__currentEmployments__contains=[
                    {"institutionId": str(u.pbn_uid_id)}
                ]
            )
        autorzy = (
            Autor.objects.filter(warunek)
            .select_related("pbn_uid")
            .order_by("nazwisko", "imiona", "pk")
        )
        dozwolone = {u.pk for u in uczelnie}

        licznik = {}
        with transaction.atomic():
            for autor in autorzy.iterator(chunk_size=500):
                zatrudnienia = [
                    z
                    for z in biezace_zatrudnienia(autor.pbn_uid)
                    if any(z.get("institutionId") == u.pbn_uid_id for u in uczelnie)
                ]
                plan = [
                    p
                    for p in brakujace_przypisania(autor, zatrudnienia)
                    if p[0].pk in dozwolone
                ]
                if not plan:
                    continue
                for u, jednostka, od in plan:
                    licznik[u.skrot] = licznik.get(u.skrot, 0) + 1
                    self.stdout.write(
                        f"{u.skrot}\t{autor.pk}\t{autor.nazwisko} {autor.imiona}"
                        f"\t{jednostka.skrot}\tod {od or '—'}"
                    )
                if wykonaj:
                    przypisz_do_jednostki_domyslnej(
                        autor,
                        zatrudnienia,
                        skad="komenda przypisz_autorow_pbn_do_jednostki_domyslnej",
                    )

        podsumowanie = ", ".join(f"{k}: {v}" for k, v in sorted(licznik.items()))
        tryb = "Przypisano" if wykonaj else "Do przypisania (podgląd, bez zmian)"
        self.stdout.write(f"{tryb}: {podsumowanie or 'nikogo'}")
