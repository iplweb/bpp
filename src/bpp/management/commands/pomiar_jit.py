"""Czy JIT PostgreSQL pomaga BPP? Pomiar na prawdziwych danych.

Zbiera zapytania SQL z typowych stron i raportów (publiczne, moduł
redagowania, raporty slotów i ewaluacji), a potem każde dłuższe niż
``--prog-ms`` odtwarza kilka razy z ``SET jit = on`` i ``SET jit = off``.
Do tego mierzy czas całej strony lub raportu w obu trybach.

Po co i kiedy powtarzać: bpp-deploy, ``docs/konfiguracja/postgresql.md#jit``.

    uv run bin/run-site-manage.py pomiar_jit            # kopia bazy w run-site
    uv run bin/run-site-manage.py pomiar_jit --tylko raport

Wszystko, co komenda zapisuje w bazie (raport slotów uczelni), dzieje się
w transakcji wycofywanej na końcu. Obciąża bazę jak kilkunastu
użytkowników otwierających ciężkie raporty: na produkcji uruchamiaj ją
tylko poza godzinami pracy.
"""

import json
import statistics
import time
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.db.backends.signals import connection_created
from django.db.models import Count
from django.test import Client
from django.test.utils import override_settings
from django.urls import reverse

from bpp.models import Autor, Jednostka
from bpp.models.cache import Autorzy

KLUCZ_GENERACJI = "bpp-pub-cache:v1:generacja"


class _Tryb:
    """Ustawienie ``jit`` dla bieżącego i każdego nowego połączenia Django.

    Nowe połączenie powstaje np. po każdym żądaniu klienta testowego
    (``CONN_MAX_AGE = 0``), dlatego sam ``SET`` na bieżącym nie wystarczy.
    """

    jit = None

    @classmethod
    def ustaw(cls, sender, connection, **kwargs):
        if cls.jit is not None:
            with connection.cursor() as kursor:
                kursor.execute(f"SET jit = {cls.jit}")

    @classmethod
    def zmien(cls, jit):
        cls.jit = jit
        with connection.cursor() as kursor:
            kursor.execute("RESET jit" if jit is None else f"SET jit = {jit}")


def _odczyt(sql):
    return sql.lstrip().upper().startswith(("SELECT", "WITH"))


class Command(BaseCommand):
    help = "Porównuje czas stron i raportów BPP z JIT PostgreSQL i bez niego."

    def add_arguments(self, parser):
        parser.add_argument("--powtorzen", type=int, default=3)
        parser.add_argument(
            "--prog-ms",
            type=float,
            default=2.0,
            help="Odtwarzaj tylko zapytania dłuższe niż tyle ms (domyślnie 2).",
        )
        parser.add_argument(
            "--tylko", default="", help="Tylko zadania, których nazwa to zawiera."
        )
        parser.add_argument("--od-roku", type=int, default=2022)
        parser.add_argument("--do-roku", type=int, default=2025)

    def handle(self, *args, **opcje):
        self.powtorzen = opcje["powtorzen"]
        self.prog_ms = opcje["prog_ms"]
        uzytkownik = (
            get_user_model()
            .objects.filter(is_superuser=True, is_active=True)
            .order_by("pk")
            .first()
        )
        if uzytkownik is None:
            self.stderr.write("Brak aktywnego superużytkownika — nie ma kim mierzyć.")
            return
        self.klient = Client(HTTP_HOST="localhost")
        self.klient.force_login(uzytkownik)

        zadania = self._zadania(uzytkownik, opcje["od_roku"], opcje["do_roku"])
        zadania = [z for z in zadania if opcje["tylko"] in z[0]]

        connection_created.connect(_Tryb.ustaw)
        try:
            with override_settings(ALLOWED_HOSTS=["*"]):
                self._mierz(zadania)
        finally:
            connection_created.disconnect(_Tryb.ustaw)
            _Tryb.zmien(None)

    # --- co mierzymy -------------------------------------------------------

    def _zadania(self, uzytkownik, od_roku, do_roku):
        def strona(url):
            return lambda: self.klient.get(url)

        zadania = [
            ("publ: strona główna", strona("/")),
            ("publ: lista autorów", strona(reverse("bpp:browse_autorzy"))),
            ("publ: lista źródeł", strona(reverse("bpp:browse_zrodla"))),
            ("publ: rok", strona(reverse("bpp:browse_rok", args=(do_roku,)))),
        ]
        autor = self._najwiecej_prac("autor_id", Autor)
        if autor is not None:
            zadania.append(
                (
                    "publ: autor z największą liczbą prac",
                    strona(autor.get_absolute_url()),
                )
            )
        jednostka = self._najwiecej_prac("jednostka_id", Jednostka)
        if jednostka is not None:
            zadania.append(
                (
                    "publ: jednostka z największą liczbą prac",
                    strona(jednostka.get_absolute_url()),
                )
            )
        zadania += [
            ("admin: wyszukiwanie autora", strona("/admin/bpp/autor/?q=kowal")),
            (
                "admin: wydawnictwa ciągłe z roku",
                strona(f"/admin/bpp/wydawnictwo_ciagle/?rok__exact={do_roku}"),
            ),
            ("admin: wydawnictwa zwarte", strona("/admin/bpp/wydawnictwo_zwarte/")),
            (
                "raport: ewaluacja",
                strona(
                    reverse("raport_slotow:raport-ewaluacja")
                    + f"?od_roku={od_roku}&do_roku={do_roku}&_export=html"
                ),
            ),
            (
                "raport: sloty uczelni (Celery)",
                lambda: self._raport_slotow_uczelni(uzytkownik, od_roku, do_roku),
            ),
        ]
        if autor is not None:
            zadania.append(
                (
                    "raport: sloty autora",
                    lambda: self._raport_slotow_autora(autor, od_roku, do_roku),
                )
            )
        return zadania

    def _najwiecej_prac(self, pole, model):
        """Autor lub jednostka z największą liczbą prac — najcięższa strona."""
        wiersz = (
            Autorzy.objects.values(pole)
            .annotate(n=Count("pk"))
            .order_by("-n", pole)
            .first()
        )
        return model.objects.filter(pk=wiersz[pole]).first() if wiersz else None

    def _raport_slotow_autora(self, autor, od_roku, do_roku):
        odpowiedz = self.klient.post(
            reverse("raport_slotow:index"),
            {
                "obiekt": autor.pk,
                "od_roku": od_roku,
                "do_roku": do_roku,
                "minimalny_pk": 0,
                "dzialanie": "wszystko",
                "_export": "html",
            },
        )
        if odpowiedz.status_code != 302:
            return odpowiedz
        return self.klient.get(odpowiedz["Location"])

    def _raport_slotow_uczelni(self, uzytkownik, od_roku, do_roku):
        from raport_slotow.models.uczelnia import RaportSlotowUczelnia

        with transaction.atomic():
            raport = RaportSlotowUczelnia.objects.create(
                od_roku=od_roku, do_roku=do_roku, owner=uzytkownik
            )
            raport.run(mock.MagicMock())
            transaction.set_rollback(True)

    # --- jak mierzymy ------------------------------------------------------

    def _od_zera(self):
        """Pusty cache: jak pierwsze wejście po edycji danych."""
        cache.delete(KLUCZ_GENERACJI)
        try:
            from cacheops import invalidate_all
        except ImportError:
            return
        invalidate_all()

    def _zbierz(self, funkcja):
        self._od_zera()
        zapytania = []

        def podsluch(execute, sql, params, many, context):
            start = time.perf_counter()
            wynik = execute(sql, params, many, context)
            zapytania.append(((time.perf_counter() - start) * 1000, sql, params, many))
            return wynik

        with connection.execute_wrapper(podsluch):
            odpowiedz = funkcja()
        status = getattr(odpowiedz, "status_code", "-")
        return status, [
            (sql, params)
            for ms, sql, params, many in zapytania
            if not many and _odczyt(sql) and ms >= self.prog_ms
        ]

    def _calosc(self, funkcja, jit):
        _Tryb.zmien(jit)
        czasy = []
        for _ in range(self.powtorzen):
            self._od_zera()
            start = time.perf_counter()
            funkcja()
            czasy.append((time.perf_counter() - start) * 1000)
        _Tryb.zmien(None)
        return min(czasy)

    def _odtworz(self, kursor, sql, params, jit):
        kursor.execute(f"SET jit = {jit}")
        start = time.perf_counter()
        kursor.execute(sql, params)
        if kursor.description:
            kursor.fetchall()
        return (time.perf_counter() - start) * 1000

    def _kompilacja(self, kursor, sql, params):
        """Czas samej kompilacji JIT (ms) z ``EXPLAIN ANALYZE``; 0 = nie włączył się."""
        kursor.execute("SET jit = on")
        kursor.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + sql, params)
        plan = kursor.fetchone()[0]
        if isinstance(plan, str):
            plan = json.loads(plan)
        jit = plan[0].get("JIT")
        return jit["Timing"]["Total"] if jit else 0.0

    def _mierz(self, zadania):
        self.stdout.write(
            f"{'zadanie':42} {'status':>6} {'zapytań':>7} {'SQL bez':>8} "
            f"{'SQL z':>8} {'kompil.':>8} {'całość bez':>10} {'całość z':>9}  (ms)"
        )
        z_jit = []
        for nazwa, funkcja in zadania:
            status, zapytania = self._zbierz(funkcja)
            suma_bez = suma_z = suma_komp = 0.0
            with transaction.atomic(), connection.cursor() as kursor:
                for sql, params in zapytania:
                    bez, z = [], []
                    for _ in range(self.powtorzen):
                        bez.append(self._odtworz(kursor, sql, params, "off"))
                        z.append(self._odtworz(kursor, sql, params, "on"))
                    komp = self._kompilacja(kursor, sql, params)
                    suma_bez += statistics.median(bez)
                    suma_z += statistics.median(z)
                    suma_komp += komp
                    if komp:
                        z_jit.append(
                            (
                                statistics.median(bez),
                                statistics.median(z),
                                komp,
                                nazwa,
                                sql,
                            )
                        )
                transaction.set_rollback(True)
            calosc_bez = self._calosc(funkcja, "off")
            calosc_z = self._calosc(funkcja, "on")
            self.stdout.write(
                f"{nazwa:42} {status!s:>6} {len(zapytania):>7} {suma_bez:8.0f} "
                f"{suma_z:8.0f} {suma_komp:8.0f} {calosc_bez:10.0f} {calosc_z:9.0f}"
            )

        self.stdout.write("")
        if not z_jit:
            self.stdout.write("JIT nie włączył się w żadnym zapytaniu.")
            return
        self.stdout.write(
            "Zapytania, w których JIT się włączył (ms: bez / z JIT / kompilacja):"
        )
        for bez, z, komp, nazwa, sql in sorted(
            z_jit, key=lambda w: w[1] - w[0], reverse=True
        ):
            skrot = " ".join(sql.split())[:100]
            self.stdout.write(f"  {bez:7.1f} {z:7.1f} {komp:7.1f}  [{nazwa}] {skrot}")
