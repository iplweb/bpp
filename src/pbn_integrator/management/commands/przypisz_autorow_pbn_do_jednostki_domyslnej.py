"""FD 728: przypisz do jednostki domyślnej uczelni autorów, którzy w PBN
mają bieżące zatrudnienie w tej uczelni, a w BPP żadnej jej jednostki.

Domyślnie tylko pokazuje listę (nic nie zapisuje); zapis — z ``--wykonaj``.
Autorzy z jakimkolwiek przypisaniem do jednostki uczelni (także zakończonym)
nie są ruszani; przypisanie wyłącznie do jednostki obcej nie wystarcza.

Wiersz „aktualna jednostka: X → Y” pokazuje, że zmieni się aktualna jednostka
autora (trigger wybiera najnowsze trwające zatrudnienie) — np. u osoby,
która ma już jednostkę innej uczelni, a w PBN jest zatrudniona także tu.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from bpp.models import Autor, Uczelnia
from pbn_integrator.utils.jednostka_domyslna import (
    biezace_zatrudnienia,
    brakujace_przypisania,
    jednostka_domyslna_uczelni,
    q_zatrudniony_w,
    utworz_przypisania,
)

SKAD = "komenda przypisz_autorow_pbn_do_jednostki_domyslnej"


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
        uczelnie = self._uczelnie(uczelnia)
        if not uczelnie:
            self.stdout.write("Żadna uczelnia nie ma ustawionego PBN UID.")
            return
        jednostki = self._jednostki_domyslne(uczelnie)

        warunek = Q()
        for u in uczelnie:
            warunek |= q_zatrudniony_w(u.pbn_uid_id, prefiks="pbn_uid__")
        autorzy = (
            Autor.objects.filter(warunek)
            .select_related("pbn_uid", "aktualna_jednostka")
            .order_by("nazwisko", "imiona", "pk")
        )

        licznik = {}
        zmiana_aktualnej = 0
        # Podgląd robi te same zapisy i wycofuje transakcję na końcu — dzięki
        # temu pokazuje dokładnie to, co zrobi ``--wykonaj``, łącznie z tym,
        # jak trigger przestawi aktualną jednostkę.
        with transaction.atomic():
            for autor in autorzy.iterator(chunk_size=500):
                plan = brakujace_przypisania(
                    autor,
                    biezace_zatrudnienia(autor.pbn_uid),
                    uczelnie=uczelnie,
                    jednostki=jednostki,
                )
                if plan:
                    zmiana_aktualnej += self._przypisz(autor, plan, licznik)
            if not wykonaj:
                transaction.set_rollback(True)

        podsumowanie = ", ".join(f"{k}: {v}" for k, v in sorted(licznik.items()))
        tryb = "Przypisano" if wykonaj else "Do przypisania (podgląd, bez zmian)"
        self.stdout.write(f"{tryb}: {podsumowanie or 'nikogo'}")
        if zmiana_aktualnej:
            self.stdout.write(
                f"Zmiana aktualnej jednostki z innej niż obca: {zmiana_aktualnej}"
            )

    def _uczelnie(self, skrot):
        uczelnie = Uczelnia.objects.exclude(pbn_uid_id=None)
        if skrot:
            uczelnie = uczelnie.filter(skrot=skrot)
            if not uczelnie.exists():
                raise CommandError(f"Brak uczelni {skrot!r} z PBN UID.")
        return list(uczelnie)

    def _jednostki_domyslne(self, uczelnie):
        jednostki = {}
        for u in uczelnie:
            jednostki[u.pk] = jednostka_domyslna_uczelni(u)
            nazwa = jednostki[u.pk].nazwa if jednostki[u.pk] else None
            self.stdout.write(
                f"{u.skrot}: jednostka domyślna = "
                f"{nazwa or 'BRAK — uczelnia pominięta'}"
            )
        return jednostki

    def _przypisz(self, autor, plan, licznik):
        """Zapisz ``plan`` jednego autora i wypisz go. Zwraca 1, gdy zmieniła
        się aktualna jednostka z innej niż obca, inaczej 0."""
        przed = autor.aktualna_jednostka
        utworz_przypisania(autor, plan, skad=SKAD)
        autor.refresh_from_db(fields=["aktualna_jednostka"])
        po = autor.aktualna_jednostka
        for p in plan:
            licznik[p.uczelnia.skrot] = licznik.get(p.uczelnia.skrot, 0) + 1
            self.stdout.write(
                f"{p.uczelnia.skrot}\t{autor.pk}\t{autor.nazwisko} "
                f"{autor.imiona}\t{p.jednostka.skrot}\tod {p.od or '—'}"
                f"\tdo {p.do or '—'}"
            )
        # Obca → domyślna to cel tej komendy; pokazujemy tylko zmianę
        # z prawdziwej jednostki (np. innej uczelni).
        if przed is None or not przed.skupia_pracownikow or po == przed:
            return 0
        self.stdout.write(
            f"\t  aktualna jednostka: {przed.skrot} → {po.skrot if po else '—'}"
        )
        return 1
