import logging
import uuid

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey, GenericRelation
from django.contrib.contenttypes.models import ContentType
from django.contrib.postgres.fields import ArrayField
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models import Count, Q
from django.utils.dateparse import parse_date, parse_datetime
from liveops.models import LiveOperation

from bpp.fields import YearField
from bpp.models import Autor, Dyscyplina_Naukowa

logger = logging.getLogger(__name__)

# Pola stanu operacji liveops zerowane przed (po)ponownym enqueue. Zwierciadło
# ``liveops.views.RestartView.post`` (liveops inline'uje ten reset, nie wystawia
# go jako metody modelu) — trzymamy JEDNĄ kopię, żeby ``ZapiszDoBazyMixin`` nie
# zdryfował. Bez tego ``cancel_requested=True`` po anulowanym runie od razu
# ubiłby nowy przebieg.
_POLA_LIVEOPS_RESET = (
    "finished_on",
    "started_on",
    "finished_successfully",
    "cancelled",
    "cancel_requested",
    "traceback",
    "result_context",
    "current_stage",
    "stage_states",
    "log",
    "percent",
    "log_seq",
)


KOMUNIKAT_PLIK_Z_HASLEM_USUNIETY = (
    "Ze względów bezpieczeństwa danych plik zabezpieczony hasłem został "
    "usunięty z serwera zaraz po przetworzeniu, a hasło nie zostało nigdzie "
    "zapisane. Dlatego tego importu nie można zapisać do bazy ani uruchomić "
    "ponownie. Aby zapisać zmiany, utwórz nowy import, zaznacz „Zapisz zmiany "
    "do bazy” i ponownie wpisz hasło do pliku."
)

KOMUNIKAT_BRAK_PLIKU = (
    "Plik tego importu nie jest już dostępny na serwerze. Utwórz nowy import "
    "i wgraj plik ponownie."
)

NAZWA_USUNIETEGO_PLIKU_Z_HASLEM = (
    "(plik zabezpieczony hasłem — usunięty po przetworzeniu)"
)


class _LiveopsResetMixin:
    """Wspólny ``reset_liveops_state`` dla importów POLON/absencji
    oraz obsługa pliku importu (usuwanie odszyfrowanej kopii, brak pliku)."""

    @property
    def nazwa_pliku(self):
        """Nazwa pliku do wyświetlenia — także gdy plik już usunięto."""
        if self.plik:
            return self.plik.name
        if self.plik_byl_zaszyfrowany:
            return NAZWA_USUNIETEGO_PLIKU_Z_HASLEM
        return ""

    @property
    def plik_dostepny(self):
        """Czy plik importu da się jeszcze przeczytać (ponowny przebieg)."""
        if not self.plik:
            return False
        return self.plik.storage.exists(self.plik.name)

    @property
    def blokada_ponownego_przebiegu(self):
        """Import z pliku zabezpieczonego hasłem NIGDY nie jest uruchamiany
        ponownie ani zapisywany do bazy drugim przebiegiem — jego plik jest
        kasowany po pierwszym przebiegu. Decyduje sama flaga, NIE istnienie
        pliku: między ``p.result()`` a skasowaniem pliku jest okno, w którym
        plik jeszcze leży na dysku, a import jest już „zakończony"."""
        return self.plik_byl_zaszyfrowany

    @property
    def komunikat_braku_pliku(self):
        if self.plik_byl_zaszyfrowany:
            return KOMUNIKAT_PLIK_Z_HASLEM_USUNIETY
        return KOMUNIKAT_BRAK_PLIKU

    def usun_plik_jesli_byl_zaszyfrowany(self):
        """Kasuje z dysku odszyfrowaną kopię pliku, który był zabezpieczony
        hasłem, i czyści pole ``plik``. Plik bez hasła — bez zmian."""
        if not self.plik_byl_zaszyfrowany or not self.plik:
            return
        nazwa, storage = self.plik.name, self.plik.storage
        # Najpierw plik, POTEM pole: gdy storage zawiedzie, nazwa zostaje
        # w rekordzie i zadanie sprzątające ponowi próbę. Odwrotna kolejność
        # osierocałaby plik — pustego pola nikt już nie szuka.
        try:
            usun_plik_importu(storage, nazwa, pomin=self)
        except OSError:
            logger.exception(
                "Nie udało się usunąć pliku importu %s (pk=%s) — zostaje do "
                "ponownej próby przez zadanie sprzątające",
                type(self).__name__,
                self.pk,
            )
            return
        # ``update()`` zamiast ``save()``: rekord mógł zniknąć w międzyczasie.
        type(self).objects.filter(pk=self.pk).update(plik="")
        self.plik = ""

    def on_restart(self):
        """Hook liveops wołany PRZED resetem stanu — także przez centralny
        ``liveops:restart`` (przycisk „Ponów”), którego nie kontrolujemy.
        Import z pliku z hasłem odrzucamy tu, zanim cokolwiek zostanie
        skasowane: ``PermissionDenied`` daje 403, nie 500, i nie rusza wyników."""
        if self.blokada_ponownego_przebiegu:
            from django.core.exceptions import PermissionDenied

            raise PermissionDenied(KOMUNIKAT_PLIK_Z_HASLEM_USUNIETY)
        self.get_details_set().all().delete()

    def reset_liveops_state(self):
        """Zeruje pola stanu operacji liveops (jak ``RestartView.post``), tak by
        kolejny ``enqueue()`` wystartował z czystym przebiegiem. NIE zapisuje
        (caller składa ``update_fields``) i NIE woła ``enqueue``. Zwraca listę
        ustawionych pól — do doklejenia w ``save(update_fields=)``."""
        self.finished_on = None
        self.started_on = None
        self.finished_successfully = False
        self.cancelled = False
        self.cancel_requested = False
        self.traceback = None
        self.result_context = None
        self.current_stage = -1
        self.stage_states = {}
        self.log = []
        self.percent = 0
        self.log_seq = 0
        return list(_POLA_LIVEOPS_RESET)


def _uruchom_import(parent, p, analyze):
    """Wspólny ``run`` dla obu importów: woła rdzeń z liveops ``Progress`` i
    finalizuje wynikiem (``total`` z wierszy-dzieci + to, co zwrócił rdzeń).

    Rdzeń może zwrócić dodatkowy kontekst wyniku (import POLON zwraca
    ``{"statystyki": {...}}``); import absencji nie zwraca nic, stąd ``or {}``.
    ``p.result`` NADPISUJE ``result_context`` w całości, więc scalamy w jednym
    wywołaniu.

    ``liveops.runner._handle_error`` zapisuje traceback WYŁĄCZNIE do pola
    ``traceback`` (bez śladu na konsoli workera i w monitoringu). Owijamy
    właściwy przebieg, żeby błąd był WIDOCZNY: surowy traceback na stderr
    (konsola celery/run-site) + monitoring błędów (konwencja bg-tasków), po czym
    re-raise — liveops i tak zapisze traceback do bazy i pokaże błąd w UI."""
    from bpp.wersjonowanie import jako_uzytkownik

    try:
        if not parent.plik_dostepny:
            # Ponowny przebieg (restart liveops, „Zapisz do bazy") importu,
            # którego plik usunięto — błąd użytkownika, nie aplikacji.
            p.error(parent.komunikat_braku_pliku)
            return

        try:
            # Autor wpisów historii zmienianych rekordów = właściciel importu.
            with jako_uzytkownik(parent.owner):
                wynik = analyze(parent.plik.path if parent.plik else None, parent, p)
        except Exception:
            import sys
            import traceback as _traceback

            from bpp.zglaszanie_bledow import capture_exception

            _traceback.print_exc()
            capture_exception(sys.exc_info())
            raise
        # Kasujemy PRZED oznaczeniem sukcesu — po ``p.result()`` import jest
        # „zakończony" i w UI pojawiają się akcje kolejnego przebiegu.
        parent.usun_plik_jesli_byl_zaszyfrowany()
        p.result({"total": parent.get_details_set().count(), **(wynik or {})})
    finally:
        # Odszyfrowana kopia pliku z hasłem nie zostaje na serwerze — ani po
        # sukcesie, ani po błędzie czy anulowaniu (także po podglądzie).
        parent.usun_plik_jesli_byl_zaszyfrowany()


class ZmianaZImportu(models.Model):
    """Jedna zmiana rekordu BPP zapisana przez import — stan „przed” i „po”.

    Podstawa przycisku „Cofnij ten import” (:mod:`import_polon.cofanie`).
    Historia wersji (django-reversion) tu nie wystarcza: dyscypliny, absencje
    i zatrudnienia autorów celowo NIE są wersjonowane (patrz
    :mod:`bpp.wersjonowanie`), a przywrócenie całej wersji autora cofnęłoby
    też zmiany zrobione po imporcie ręcznie. Tu zapisujemy wyłącznie pola,
    które zmienił import, więc cofnięcie przywraca tylko je — i tylko wtedy,
    gdy od importu nikt ich nie zmienił.

    Wspólna dla importów dyscyplin (z pliku i z API), absencji (z pliku
    i z API) i autorów z API — import wskazuje ``GenericForeignKey``.
    """

    class Operacja(models.TextChoices):
        UTWORZONO = "utworzono", "utworzono"
        ZMIENIONO = "zmieniono", "zmieniono"
        USUNIETO = "usunieto", "usunięto"

    class Wynik(models.TextChoices):
        PRZYWROCONO = "przywrocono", "przywrócono"
        KONFLIKT = "konflikt", "pominięto — zmieniono po imporcie"

    import_typ = models.ForeignKey(
        ContentType, on_delete=models.CASCADE, related_name="+"
    )
    import_id = models.UUIDField()
    import_obj = GenericForeignKey("import_typ", "import_id")

    obiekt_typ = models.ForeignKey(
        ContentType, on_delete=models.CASCADE, related_name="+"
    )
    obiekt_id = models.PositiveBigIntegerField()

    autor = models.ForeignKey(
        Autor, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    opis = models.CharField("Co", max_length=255)
    operacja = models.CharField(max_length=16, choices=Operacja.choices)
    #: Wartości pól (``attname`` → wartość w JSON-ie): przy zmianie tylko pola
    #: zmienione, przy utworzeniu/usunięciu — cały rekord. ``None`` = rekordu
    #: nie było (``przed`` przy utworzeniu, ``po`` przy usunięciu).
    przed = models.JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)
    po = models.JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)
    utworzono = models.DateTimeField(auto_now_add=True)

    wynik_cofniecia = models.CharField(
        max_length=16, choices=Wynik.choices, blank=True, default=""
    )
    uwagi_cofniecia = models.TextField(blank=True, default="")
    cofnieto = models.DateTimeField(null=True, blank=True)
    cofnal = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = "zmiana zapisana przez import"
        verbose_name_plural = "zmiany zapisane przez importy"
        ordering = ("pk",)
        indexes = [models.Index(fields=["import_typ", "import_id"])]

    def __str__(self):
        return f"{self.get_operacja_display()}: {self.opis}"


def _relacja_zmian():
    return GenericRelation(
        ZmianaZImportu,
        content_type_field="import_typ",
        object_id_field="import_id",
    )


class CofanieImportuMixin:
    """Stan cofania importu — dla szablonów i widoków (``zmiany_z_importu``
    to ``GenericRelation`` do :class:`ZmianaZImportu` w każdym imporcie)."""

    #: Nazwa adresu ekranu „Cofnij ten import” (argument: pk importu).
    nazwa_url_cofniecia = None

    @property
    def url_cofniecia(self):
        from django.urls import reverse

        return reverse(self.nazwa_url_cofniecia, args=[self.pk])

    @property
    def liczba_zmian_do_cofniecia(self):
        return self.zmiany_z_importu.filter(wynik_cofniecia="").count()

    @property
    def mozna_cofnac(self):
        return (
            self.finished_successfully
            and self.zapisz_zmiany_do_bazy
            and self.zmiany_z_importu.filter(wynik_cofniecia="").exists()
        )

    @property
    def cofniecie(self):
        """Podsumowanie wykonanego cofnięcia albo ``None``."""
        cofniete = self.zmiany_z_importu.exclude(wynik_cofniecia="")
        ostatnia = cofniete.select_related("cofnal").order_by("-cofnieto").first()
        if ostatnia is None:
            return None
        W = ZmianaZImportu.Wynik
        return {
            "kiedy": ostatnia.cofnieto,
            "kto": ostatnia.cofnal,
            "przywrocono": cofniete.filter(wynik_cofniecia=W.PRZYWROCONO).count(),
            "konfliktow": cofniete.filter(wynik_cofniecia=W.KONFLIKT).count(),
        }


class ImportPlikuAbsencji(CofanieImportuMixin, _LiveopsResetMixin, LiveOperation):
    nazwa_url_cofniecia = "import_polon:importplikuabsencji-cofnij"

    class Zrodlo(models.TextChoices):
        PLIK = "plik", "plik XLSX/CSV z POL-on"
        API = "polon_api", "API POL-on"

    zrodlo = models.CharField(
        "Źródło danych",
        max_length=16,
        choices=Zrodlo.choices,
        default=Zrodlo.PLIK,
        help_text="API POL-on: nieobecności pobrane wcześniej z API (aplikacja "
        "„POL-on API”) zamiast pliku.",
    )
    plik = models.FileField(
        max_length=255, upload_to="protected/import_polon", blank=True
    )
    plik_byl_zaszyfrowany = models.BooleanField(
        default=False,
        editable=False,
        help_text=(
            "Wgrany plik był zabezpieczony hasłem; jego odszyfrowana kopia "
            "jest usuwana z serwera po przetworzeniu."
        ),
    )
    zapisz_zmiany_do_bazy = models.BooleanField(default=False)
    # Tylko import z API: uczelnia, której pracowników POL-on importujemy
    # (import z pliku jest globalny — bez uczelni, jak dotąd).
    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        help_text="Uczelnia, której nieobecności z POL-on importujemy (API).",
    )
    zmiany_z_importu = _relacja_zmian()

    def run(self, p):
        if self.zrodlo == self.Zrodlo.API:
            from polon_api.import_nieobecnosci import analyze_api_import_absencji

            _uruchom_import(self, p, analyze_api_import_absencji)
            return

        from .core.import_absencji import analyze_file_import_absencji

        _uruchom_import(self, p, analyze_file_import_absencji)

    @property
    def nazwa_pliku(self):
        if self.zrodlo == self.Zrodlo.API:
            return "API POL-on"
        return super().nazwa_pliku

    @property
    def plik_dostepny(self):
        # Import z API nie ma pliku — dane są w tabeli rekordów POL-on.
        if self.zrodlo == self.Zrodlo.API:
            return True
        return super().plik_dostepny

    def get_details_set(self):
        return self.wierszimportuplikuabsencji_set.all()


class WierszImportuPlikuAbsencji(models.Model):
    parent = models.ForeignKey(ImportPlikuAbsencji, on_delete=models.CASCADE)
    dane_z_xls = models.JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)
    nr_wiersza = models.PositiveSmallIntegerField()

    autor = models.ForeignKey(Autor, on_delete=models.SET_NULL, null=True, blank=True)
    rok = models.PositiveSmallIntegerField(null=True, blank=True)
    ile_dni = models.PositiveSmallIntegerField(null=True, blank=True)
    #: Liczba dni w BPP przed importem (``None`` — brak wpisu za ten rok).
    ile_dni_w_bpp = models.PositiveSmallIntegerField(null=True, blank=True)

    wymaga_zmiany = models.BooleanField(default=None, null=True, blank=True)
    rezultat = models.TextField(blank=True, default="")

    class Meta:
        ordering = ("nr_wiersza",)


class ImportPlikuPolon(CofanieImportuMixin, _LiveopsResetMixin, LiveOperation):
    nazwa_url_cofniecia = "import_polon:importplikupolon-cofnij"

    class Zrodlo(models.TextChoices):
        PLIK = "plik", "plik XLSX/CSV z POL-on"
        API = "polon_api", "API POL-on"

    rok = YearField()
    zrodlo = models.CharField(
        "Źródło danych",
        max_length=16,
        choices=Zrodlo.choices,
        default=Zrodlo.PLIK,
        help_text="API POL-on: dane pobrane wcześniej z API (aplikacja "
        "„POL-on API”) zamiast pliku.",
    )
    plik = models.FileField(
        max_length=255, upload_to="protected/import_polon", blank=True
    )
    plik_byl_zaszyfrowany = models.BooleanField(
        default=False,
        editable=False,
        help_text=(
            "Wgrany plik był zabezpieczony hasłem; jego odszyfrowana kopia "
            "jest usuwana z serwera po przetworzeniu."
        ),
    )
    ukryj_niezmatchowanych_autorow = models.BooleanField(default=True)
    zapisz_zmiany_do_bazy = models.BooleanField(default=False)
    ignoruj_miejsce_pracy = models.BooleanField(
        default=False,
        verbose_name="Ignoruj miejsce pracy",
        help_text="Pomiń walidację pola ZATRUDNIENIE (czy zaczyna się od nazwy uczelni)",
    )
    # Tylko import z API — plik XLSX nie mówi, czy warunki są uproszczone.
    pomin_uproszczone = models.BooleanField(
        "Pomiń osoby z uproszczonymi warunkami zatrudnienia", default=False
    )
    # Multi-hosted: uczelnia, DLA której robiony jest import. Ustawiana z
    # requestu (domena→Site→Uczelnia) przy tworzeniu importu. Zawęża walidację
    # ZATRUDNIENIE, dopasowanie autora i raport niezmatchowanych do jednej
    # uczelni. ``null=True`` — zgodność wstecz ze starymi importami i single-
    # host bez rozstrzygnięcia (wtedy zachowanie jak dawniej, bez zawężenia).
    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        help_text="Uczelnia, dla której wykonywany jest import (multi-hosted).",
    )
    zmiany_z_importu = _relacja_zmian()

    def run(self, p):
        if self.zrodlo == self.Zrodlo.API:
            from polon_api.import_dyscyplin import analyze_api_import_polon

            _uruchom_import(self, p, analyze_api_import_polon)
            return

        from import_polon.core import analyze_file_import_polon

        _uruchom_import(self, p, analyze_file_import_polon)

    @property
    def nazwa_pliku(self):
        if self.zrodlo == self.Zrodlo.API:
            return "API POL-on"
        return super().nazwa_pliku

    @property
    def plik_dostepny(self):
        # Import z API nie ma pliku — dane są w tabeli rekordów POL-on.
        if self.zrodlo == self.Zrodlo.API:
            return True
        return super().plik_dostepny

    @property
    def nazwa_pliku_skrocona(self):
        """Nazwa pliku bez katalogu i z wyciętym środkiem — do tabeli na liście."""
        from import_polon.utils import skroc_nazwe_pliku

        return skroc_nazwe_pliku(self.nazwa_pliku)

    @property
    def statystyki(self):
        """Liczniki zapisane przez rdzeń importu (+ wartość pochodna), albo ``None``.

        ``None`` dla importów sprzed wprowadzenia statystyk oraz dla tych, które
        nie doszły do ``p.result`` (w trakcie, anulowane, zakończone błędem).
        Osobna właściwość, bo szablon nie może bezpiecznie łańcuchować po
        ``result_context``, które bywa ``None``.

        ``z_uczelni`` liczymy TUTAJ, a nie w szablonie, bo szablon Django nie ma
        arytmetyki; nie zapisujemy jej też do bazy, bo wartość pochodna
        utrwalona obok składników prędzej czy później się z nimi rozjedzie.
        """
        dane = (self.result_context or {}).get("statystyki")
        if dane is None:
            return None

        odrzuconych = dane.get("odrzuconych_zatrudnienie")
        # ``.get``, nie ``[...]``: to dane z bazy, nie inwariant kodu. Niekompletny
        # JSON (ręczna edycja, import z przyszłej wersji rdzenia) nie może wywalić
        # 500 na CAŁEJ liście — property nie jest wyciszane przez resolver szablonu.
        wierszy = dane.get("wierszy_w_pliku")
        return {
            **dane,
            # ``None`` (walidacja ZATRUDNIENIE wyłączona) propaguje się dalej —
            # szablon pokaże „n/d", a nie zmyśloną liczbę.
            "z_uczelni": (
                None
                if odrzuconych is None or wierszy is None
                else wierszy - odrzuconych
            ),
        }

    @property
    def stan_danych_polon(self):
        """Dzień stanu i daty pobrania danych z API POL-on — do nagłówka
        wyników; ``None`` dla importu z pliku i importów sprzed tego pola."""
        api = ((self.result_context or {}).get("statystyki") or {}).get("polon_api")
        if not api or not api.get("dzien_stanu"):
            return None
        od, do = (
            parse_datetime(api[klucz]) if api.get(klucz) else None
            for klucz in ("pobrano_od", "pobrano_do")
        )
        return {
            "dzien": parse_date(api["dzien_stanu"]),
            "pobrano": do,
            # Część osób pobrano dużo wcześniej niż resztę.
            "najstarsze": od if od and (do - od).days >= 1 else None,
        }

    @property
    def zapis_przez_zaznaczanie(self):
        """Z API zapisuje się wybrane osoby (:mod:`import_polon.zapis`),
        z pliku — cały import."""
        return (
            self.zrodlo == self.Zrodlo.API
            and self.finished_successfully
            and not self.zapisz_zmiany_do_bazy
        )

    @property
    def dzialania_spoza_polon(self):
        """Czy na liście osób spoza POL-on można coś zrobić: tylko import
        z API, w którym znamy uczelnię."""
        return (
            self.zrodlo == self.Zrodlo.API
            and self.finished_successfully
            and self.uczelnia_id is not None
        )

    def decyzje_spoza_polon(self):
        return DecyzjaSpozaPolon.objects.filter(uczelnia=self.uczelnia, rok=self.rok)

    @property
    def niecofniete_zapisy(self):
        """Zapisy wybranych osób, które da się jeszcze cofnąć."""
        zmiany = ZmianaZImportu.objects.filter(
            import_typ=ContentType.objects.get_for_model(ZapisWybranychOsob),
            wynik_cofniecia="",
        )
        return self.zapisy.filter(pk__in=zmiany.values("import_id"))

    @property
    def ma_zmiany_do_cofniecia(self):
        return (
            self.zmiany_z_importu.filter(wynik_cofniecia="").exists()
            or self.niecofniete_zapisy.exists()
        )

    def get_details_set(self):
        return WierszImportuPlikuPolon.objects.filter(parent=self)

    def autorzy_niezmatchowani(self):
        """Autor_Dyscyplina dla roku importu, których autora NIE było w pliku.

        Multi-hosted: gdy znana jest ``uczelnia`` importu, lista jest zawężona
        do autorów ZWIĄZANYCH Z TĄ UCZELNIĄ przez realną jednostkę — obecnie
        LUB historycznie (``aktualna_jednostka`` albo któryś wpis
        ``Autor_Jednostka`` w uczelni, w obu przypadkach jednostka musi mieć
        ``skupia_pracownikow=True``). Jednostki obce/techniczne
        (``skupia_pracownikow=False``) NIE kwalifikują autora, nawet jeśli ich
        uczelnia to bieżąca uczelnia (lustrzana jednostka obca o nazwie naszej
        uczelni jest pomijana). Bez tego zawężenia raport wyciekałby autorów
        innych uczelni współistniejących w bazie. Gdy ``uczelnia`` nieznana
        (stare importy / brak rozstrzygnięcia) — zachowanie wsteczne: wszyscy
        z dyscypliną dla roku, bez zawężenia.
        """
        from bpp.models import Autor_Dyscyplina

        matched_authors = (
            self.get_details_set()
            .filter(autor__isnull=False)
            .values_list("autor_id", flat=True)
        )

        qs = Autor_Dyscyplina.objects.filter(rok=self.rok)
        if self.uczelnia_id is not None:
            qs = qs.filter(
                autor__in=Autor.objects.kiedykolwiek_zatrudnieni(self.uczelnia)
            )

        return (
            qs.exclude(autor_id__in=matched_authors)
            .select_related(
                "autor",
                "autor__tytul",
                "dyscyplina_naukowa",
                "subdyscyplina_naukowa",
                "rodzaj_autora",
            )
            .annotate(
                liczba_prac=Count(
                    "autor__autorzy",
                    filter=Q(autor__autorzy__rekord__rok=self.rok),
                )
            )
            .order_by("autor__nazwisko", "autor__imiona")
        )


class ZapisWybranychOsob(CofanieImportuMixin, models.Model):
    """Jedna partia osób zapisana z podglądu importu z API. Rdzeń importu
    i cofanie traktują ją jak zapisany import: ma własne ``zmiany_z_importu``,
    więc każdą partię cofa się osobno."""

    class Rodzaj(models.TextChoices):
        DYSCYPLINY = "dyscypliny", "zapis dyscyplin"
        ZATRUDNIENIA = "zatrudnienia", "zakończenie zatrudnienia"

    nazwa_url_cofniecia = "import_polon:zapis-cofnij"
    zapisz_zmiany_do_bazy = True
    finished_successfully = True
    Zrodlo = ImportPlikuPolon.Zrodlo

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    parent = models.ForeignKey(
        ImportPlikuPolon, on_delete=models.CASCADE, related_name="zapisy"
    )
    utworzono = models.DateTimeField(auto_now_add=True)
    liczba_osob = models.PositiveIntegerField(default=0)
    rodzaj = models.CharField(
        max_length=16, choices=Rodzaj.choices, default=Rodzaj.DYSCYPLINY
    )
    zmiany_z_importu = _relacja_zmian()

    class Meta:
        verbose_name = "zapis wybranych osób z importu"
        verbose_name_plural = "zapisy wybranych osób z importów"
        ordering = ("-utworzono",)

    def __str__(self):
        return f"zapis z {self.utworzono:%Y-%m-%d %H:%M}, osób: {self.liczba_osob}"

    def get_absolute_url(self):
        return self.parent.get_absolute_url()

    @property
    def rok(self):
        return self.parent.rok

    @property
    def zrodlo(self):
        return self.parent.zrodlo

    @property
    def owner_id(self):
        return self.parent.owner_id

    def zwolnij_przywrocone(self):
        """Po cofnięciu: osoby przywrócone w całości można zapisać ponownie."""
        konflikty = self.zmiany_z_importu.filter(
            wynik_cofniecia=ZmianaZImportu.Wynik.KONFLIKT, autor__isnull=False
        )
        self.wiersze.exclude(autor__in=konflikty.values("autor")).update(zapis=None)


class DecyzjaSpozaPolon(models.Model):
    """Osoba z dyscypliną w BPP za dany rok, której nie ma w POL-on, a którą
    redaktor już załatwił — kolejne importy nie pokazują jej na liście „do
    załatwienia”. Sam wpis niczego w danych autora nie zmienia."""

    class Decyzja(models.TextChoices):
        BEZ_ZMIAN = "bez_zmian", "zostaje bez zmian"
        ZAKONCZONO = "zakonczono", "zakończono zatrudnienie"

    class Powod(models.TextChoices):
        SMIERC = "smierc", "śmierć"
        EMERYTURA = "emerytura", "emerytura"
        ZWOLNIENIE = "zwolnienie", "koniec umowy lub zwolnienie"
        INNY = "inny", "inny"

    autor = models.ForeignKey(Autor, on_delete=models.CASCADE, related_name="+")
    uczelnia = models.ForeignKey(
        "bpp.Uczelnia", on_delete=models.CASCADE, related_name="+"
    )
    rok = YearField()
    decyzja = models.CharField(max_length=16, choices=Decyzja.choices)
    powod = models.CharField("Powód", max_length=16, choices=Powod.choices)
    kto = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    utworzono = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "decyzja o osobie spoza POL-on"
        verbose_name_plural = "decyzje o osobach spoza POL-on"
        constraints = [
            models.UniqueConstraint(
                fields=["autor", "uczelnia", "rok"],
                name="import_polon_decyzja_spoza_polon_unikalna",
            )
        ]

    def __str__(self):
        return f"{self.autor}, {self.rok}: {self.get_decyzja_display()}"


class RodzajZmiany(models.TextChoices):
    """Co import zmienia u autora — do filtra „Rodzaj zmiany”."""

    NOWY_WPIS = "nowy_wpis", "nowy wpis"
    DYSCYPLINA = "dyscyplina", "dyscyplina"
    PROCENT = "procent", "procent dyscypliny"
    ETAT = "etat", "wymiar etatu"
    RODZAJ_AUTORA = "rodzaj_autora", "rodzaj autora (N/B/Z)"
    USUNIECIE = "usuniecie", "usunięcie wpisu"
    ORCID = "orcid", "ORCID"
    RECZNIE = "recznie", "do ręcznej poprawki"


class WierszImportuPlikuPolon(models.Model):
    class Stan(models.TextChoices):
        ZMIANA = "zmiana", "Zmiany"
        SPRAWDZ = "sprawdz", "Do sprawdzenia"
        BEZ_ZMIAN = "bez_zmian", "Bez zmian"
        POMINIETY = "pominiety", "Pominięci"

    parent = models.ForeignKey(ImportPlikuPolon, on_delete=models.CASCADE)
    dane_z_xls = models.JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)
    nr_wiersza = models.PositiveSmallIntegerField()

    autor = models.ForeignKey(Autor, on_delete=models.SET_NULL, null=True, blank=True)
    dyscyplina_naukowa = models.ForeignKey(
        Dyscyplina_Naukowa,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    subdyscyplina_naukowa = models.ForeignKey(
        Dyscyplina_Naukowa,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    rezultat = models.TextField(blank=True, default="")

    #: Puste w importach sprzed wprowadzenia pola.
    stan = models.CharField(max_length=16, choices=Stan.choices, blank=True, default="")
    #: Lista ``{"rodzaj", "pole", "przed", "po"}`` — wartości jako tekst do
    #: pokazania („BPP teraz → po zapisie”).
    zmiany = models.JSONField(blank=True, default=list)
    rodzaje_zmian = ArrayField(
        models.CharField(max_length=16, choices=RodzajZmiany.choices),
        blank=True,
        default=list,
    )

    #: Partia, w której zapisano tę osobę (tylko import z API).
    zapis = models.ForeignKey(
        ZapisWybranychOsob,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="wiersze",
    )
    #: Dlaczego ostatnia próba zapisu pominęła tę osobę.
    powod_pominiecia = models.TextField(blank=True, default="")

    class Meta:
        ordering = ("nr_wiersza",)

    @property
    def mozna_zapisac(self):
        return (
            self.stan == self.Stan.ZMIANA
            and self.zapis_id is None
            and self.autor_id is not None
            and self.rodzaje_zmian != [RodzajZmiany.RECZNIE]
        )

    @property
    def tylko_recznie(self):
        """Usunięcia wpisu i wyjścia z N nie zaznacza „Zaznacz wszystkie
        widoczne” — zabierają osobie sloty."""
        return RodzajZmiany.USUNIECIE in self.rodzaje_zmian or any(
            z["rodzaj"] == RodzajZmiany.RODZAJ_AUTORA and z["przed"] == "N"
            for z in self.zmiany
        )

    @property
    def rodzaje_zmian_etykiety(self):
        etykiety = dict(RodzajZmiany.choices)
        return [etykiety.get(r, r) for r in self.rodzaje_zmian]


class ImportPolonOverride(models.Model):
    """
    Model umożliwiający wymuszenie domyślnej logiki określania czy autor jest badawczy
    na podstawie grupy stanowisk.
    """

    grupa_stanowisk = models.CharField(
        max_length=200,
        unique=True,
        verbose_name="Grupa stanowisk",
        help_text="Nazwa grupy stanowisk z pliku POLON (np. 'Pracownik badawczo-dydaktyczny')",
    )
    jest_badawczy = models.BooleanField(
        verbose_name="Czy jest badawczy",
        help_text="Określa czy pracownik tej grupy stanowisk ma być oznaczony jako badawczy (typ B)",
    )

    class Meta:
        verbose_name = "Wymuszenie grupy stanowisk"
        verbose_name_plural = "Wymuszenia grup stanowisk"
        ordering = ("grupa_stanowisk",)

    def __str__(self):
        return f"{self.grupa_stanowisk} → {'TAK' if self.jest_badawczy else 'NIE'}"


def usun_plik_importu(storage, nazwa, pomin=None):
    """Kasuje plik importu z dysku, o ile żaden import (POLON ani absencji)
    — poza ``pomin`` — go już nie wskazuje. Jedno miejsce dla ``post_delete``
    i dla kasowania odszyfrowanej kopii po przebiegu. Zwraca True, gdy plik
    skasowano. Błąd storage (``OSError``) przechodzi do wołającego.

    Znane ograniczenie: sprawdzenie referencji i ``delete`` nie są atomowe —
    import utworzony w tej chwili z TĄ SAMĄ ścieżką straciłby plik. W kodzie
    nie ma ścieżki, która przypisuje istniejącą nazwę nowemu importowi
    (``upload_to`` nadaje unikalne nazwy), więc nie blokujemy tego dodatkowo.
    """
    if not nazwa:
        return False
    for model in (ImportPlikuPolon, ImportPlikuAbsencji):
        qs = model.objects.filter(plik=nazwa)
        if isinstance(pomin, model):
            qs = qs.exclude(pk=pomin.pk)
        if qs.exists():
            return False  # plik współdzielony z innym importem
    # ``FileSystemStorage.delete`` po cichu pomija brakujący plik.
    storage.delete(nazwa)
    return True


def _usun_plik_importu(sender, instance, **kwargs):
    """``post_delete``: kasuje plik usuniętego importu z dysku.

    Dawniej rekordy znikały (lista trzyma 10 ostatnich importów), a pliki
    zostawały w ``protected/import_polon/`` na zawsze. Plik kasujemy dopiero
    po commicie (wycofana transakcja nie zgubi pliku) i tylko wtedy, gdy żaden
    inny import nie wskazuje tej samej ścieżki.
    """
    from django.db import transaction

    nazwa = instance.plik.name if instance.plik else ""
    if not nazwa:
        return
    storage = instance.plik.storage

    transaction.on_commit(lambda: usun_plik_importu(storage, nazwa))


models.signals.post_delete.connect(
    _usun_plik_importu,
    sender=ImportPlikuPolon,
    dispatch_uid="import_polon_usun_plik_polon",
)
models.signals.post_delete.connect(
    _usun_plik_importu,
    sender=ImportPlikuAbsencji,
    dispatch_uid="import_polon_usun_plik_absencji",
)
