"""Zestawienie rekordów, w których data udostępnienia OA jest o dzień
wcześniejsza niż w PBN (FD#741).

PBN zapisuje datę jako północ czasu polskiego w UTC (20.12.2025 →
``2025-12-19T23:00:00Z``). Do FD#741 import z PBN i „Wzbogać z PBN” ucinały
godzinę i zapisywały dzień wcześniej (19.12.2025). Polecenie szuka rekordów
z dokładnie tym śladem: data w BPP równa dacie uciętej, a różna od dnia,
który pokazuje PBN.

Tylko do odczytu: niczego nie zmienia i z PBN się nie łączy (czyta lokalną
kopię PBN). Wynik to podgląd do akceptacji klienta przed ewentualną
poprawką.
"""

import datetime

from django.core.management import BaseCommand

from bpp.models import Wydawnictwo_Ciagle, Wydawnictwo_Zwarte
from pbn_api.daty import data_z_pbn


def data_ucieta(wartosc):
    """Dzień tak, jak go odczytywał stary kod (pierwsze 10 znaków)."""
    try:
        return datetime.date.fromisoformat(str(wartosc)[:10])
    except ValueError:
        return None


def rekordy_z_przesunieta_data(rok_od=None, rok_do=None):
    """``(rekord, data w BPP, data w PBN)`` dla rekordów o dzień za wcześnie."""
    for model in (Wydawnictwo_Ciagle, Wydawnictwo_Zwarte):
        qs = model.objects.filter(
            pbn_uid__isnull=False, openaccess_data_opublikowania__isnull=False
        )
        if rok_od is not None:
            qs = qs.filter(rok__gte=rok_od)
        if rok_do is not None:
            qs = qs.filter(rok__lte=rok_do)
        qs = qs.select_related("pbn_uid").order_by("rok", "pk")
        for rekord in qs.iterator(chunk_size=500):
            wersja = rekord.pbn_uid.current_version or {}
            oa = (wersja.get("object") or {}).get("openAccess") or {}
            wartosc = oa.get("releaseDate")
            if not wartosc:
                continue
            try:
                w_pbn = data_z_pbn(wartosc)
            except ValueError:
                continue
            w_bpp = rekord.openaccess_data_opublikowania
            if w_bpp != w_pbn and w_bpp == data_ucieta(wartosc):
                yield rekord, w_bpp, w_pbn


class Command(BaseCommand):
    help = (
        "Pokazuje rekordy, w których data udostępnienia OA jest o dzień "
        "wcześniejsza niż w PBN (skutek błędu z FD#741). Tylko do odczytu."
    )

    def add_arguments(self, parser):
        parser.add_argument("--rok-od", type=int, default=None)
        parser.add_argument("--rok-do", type=int, default=None)

    def handle(self, *args, rok_od=None, rok_do=None, **options):
        self.stdout.write("rodzaj;ID;rok;PBN UID;data w BPP;data w PBN;tytuł")
        ile = 0
        for rekord, w_bpp, w_pbn in rekordy_z_przesunieta_data(rok_od, rok_do):
            ile += 1
            tytul = " ".join((rekord.tytul_oryginalny or "").split())
            self.stdout.write(
                f"{rekord._meta.model_name};{rekord.pk};{rekord.rok};"
                f"{rekord.pbn_uid_id};{w_bpp:%d.%m.%Y};{w_pbn:%d.%m.%Y};{tytul}"
            )
        self.stderr.write(f"Rekordów z datą OA o dzień wcześniejszą: {ile}")
