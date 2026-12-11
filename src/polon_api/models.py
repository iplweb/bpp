import logging
from datetime import timedelta

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone
from liveops.models import LiveOperation
from polon2_client import (
    ENVIRONMENTS,
    PROD,
    PolonClient,
    PolonReloginRequired,
    Token,
)

from bpp.fields import EncryptedTextField

logger = logging.getLogger(__name__)

#: Po ilu godzinach uznajemy znacznik „pobieranie trwa” za porzucony
#: (zabity worker). Sama poprawność tokena nie zależy od znacznika — chroni
#: ją blokada wiersza przy odświeżaniu (:meth:`KlientPolonBPP.refresh`).
POBIERANIE_PORZUCONE_PO_GODZINACH = 12

#: Od ilu dni przed wygaśnięciem tokena ostrzegamy w panelu.
OSTRZEGAJ_DNI_PRZED_WYGASNIECIEM = 5

#: Komunikat przy wygasłym / unieważnionym refresh tokenie
#: (:class:`polon2_client.PolonReloginRequired`).
KOMUNIKAT_PONOWNE_LOGOWANIE = (
    "Token POL-on wygasł albo został unieważniony — zaloguj się ponownie."
)


class RodzajDanych(models.TextChoices):
    PRACOWNIK = "pracownik", "Pracownicy"
    PROJEKT = "projekt", "Projekty naukowe"
    PATENT = "patent", "Patenty (ochrona własności)"
    OSIAGNIECIE_ARTYSTYCZNE = "osiagniecie_artystyczne", "Osiągnięcia artystyczne"


class PolonPolaczenie(models.Model):
    """Połączenie uczelni z API POL-on 2.

    Przechowujemy WYŁĄCZNIE refresh token (offline, ważny 30 dni od
    ostatniego użycia) — zaszyfrowany tak jak tokeny PBN
    (:class:`bpp.fields.EncryptedTextField`). Hasła ani kodu OTP nie
    zapisujemy nigdzie.
    """

    uczelnia = models.OneToOneField(
        "bpp.Uczelnia", on_delete=models.CASCADE, related_name="polon_polaczenie"
    )
    srodowisko = models.CharField(
        "Środowisko",
        max_length=10,
        choices=[(k, f"{k} ({e.api_url})") for k, e in ENVIRONMENTS.items()],
        default=PROD,
    )
    login = models.CharField(
        "Login w MCL OPI",
        max_length=255,
        blank=True,
        default="",
        help_text="Tylko do informacji, kto połączył uczelnię z POL-on.",
    )
    refresh_token = EncryptedTextField("Refresh token", blank=True, default="")
    refresh_wygasa = models.DateTimeField(
        "Token ważny do",
        null=True,
        blank=True,
        help_text="Termin przedłuża się przy każdym użyciu tokena (pobraniu danych).",
    )
    polaczono = models.DateTimeField("Ostatnie logowanie", null=True, blank=True)
    polaczyl = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="Zalogował(a)",
    )
    instytucja_uuid = models.UUIDField(
        "UUID instytucji w POL-on", null=True, blank=True
    )
    instytucja_nazwa = models.CharField(
        "Instytucja w POL-on", max_length=512, blank=True, default=""
    )
    wymaga_ponownego_logowania = models.BooleanField(default=False)
    ostatni_blad = models.TextField("Ostatni błąd", blank=True, default="")
    pobieranie_od = models.DateTimeField(
        "Pobieranie trwa od",
        null=True,
        blank=True,
        help_text="Znacznik, że trwa pobieranie danych — drugie pobieranie dla "
        "tego samego połączenia nie rusza równolegle.",
    )

    class Meta:
        verbose_name = "połączenie z POL-on"
        verbose_name_plural = "połączenia z POL-on"

    def __str__(self):
        return f"POL-on ({self.srodowisko}): {self.instytucja_nazwa or self.uczelnia}"

    def zapisz_tokeny(self, token: Token):
        """Zapisuje nowy refresh token (MCL może go wymienić przy odświeżeniu)."""
        self.refresh_token = token.refresh_token
        if token.refresh_expires_at is not None:
            self.refresh_wygasa = token.refresh_expires_at
        self.wymaga_ponownego_logowania = False
        self.save(
            update_fields=[
                "refresh_token",
                "refresh_wygasa",
                "wymaga_ponownego_logowania",
            ]
        )

    def oznacz_wymaga_logowania(self, blad):
        """Oznacza połączenie po :class:`polon2_client.PolonReloginRequired`."""
        self.wymaga_ponownego_logowania = True
        self.ostatni_blad = f"{KOMUNIKAT_PONOWNE_LOGOWANIE} ({blad})"
        self.save(update_fields=["wymaga_ponownego_logowania", "ostatni_blad"])

    def klient(self, **kw) -> "KlientPolonBPP":
        """Klient :mod:`polon2_client` z bezpiecznym odświeżaniem tokena
        (patrz :class:`KlientPolonBPP`)."""
        return KlientPolonBPP(self, **kw)

    def zajmij_pobieranie(self) -> bool:
        """Ustawia znacznik „pobieranie trwa”; ``False``, gdy inne pobieranie
        dla tego połączenia już trwa (i nie jest porzucone).

        Atomowe (jeden ``UPDATE … WHERE``), więc dwa zadania naraz nie
        zajmą połączenia jednocześnie.
        """
        teraz = timezone.now()
        porzucone = teraz - timedelta(hours=POBIERANIE_PORZUCONE_PO_GODZINACH)
        zajeto = (
            PolonPolaczenie.objects.filter(pk=self.pk)
            .filter(
                models.Q(pobieranie_od__isnull=True)
                | models.Q(pobieranie_od__lt=porzucone)
            )
            .update(pobieranie_od=teraz)
        )
        if zajeto:
            self.pobieranie_od = teraz
        return bool(zajeto)

    def zwolnij_pobieranie(self):
        PolonPolaczenie.objects.filter(pk=self.pk).update(pobieranie_od=None)
        self.pobieranie_od = None

    @property
    def pobieranie_trwa(self):
        return self.pobieranie_od is not None and self.pobieranie_od >= (
            timezone.now() - timedelta(hours=POBIERANIE_PORZUCONE_PO_GODZINACH)
        )

    @property
    def token_wygasl(self):
        return self.refresh_wygasa is not None and self.refresh_wygasa <= timezone.now()

    def status(self):
        """Opis stanu połączenia do wyświetlenia w panelu."""
        if not self.refresh_token:
            return "Niepołączone — zaloguj się do POL-on."
        if self.wymaga_ponownego_logowania or self.token_wygasl:
            return "Token wygasł albo został unieważniony — zaloguj się ponownie."
        if not self.instytucja_uuid:
            return "Zalogowano — wybierz instytucję."
        if self.refresh_wygasa is not None and self.refresh_wygasa - timezone.now() < (
            timedelta(days=OSTRZEGAJ_DNI_PRZED_WYGASNIECIEM)
        ):
            return (
                "Połączono — token wkrótce wygaśnie; pobierz dane albo zaloguj "
                "się ponownie."
            )
        return "Połączono."

    @property
    def gotowe(self):
        return bool(
            self.refresh_token
            and self.instytucja_uuid
            and not self.wymaga_ponownego_logowania
            and not self.token_wygasl
        )


class KlientPolonBPP(PolonClient):
    """Klient POL-on dla jednego :class:`PolonPolaczenie`.

    MCL OPI przy KAŻDYM odświeżeniu wydaje nowy refresh token i unieważnia
    stary, a ponowne użycie starego odwołuje całą sesję (uczelnia musi się
    zalogować od nowa z kodem OTP). Dlatego odświeżenie:

    * idzie w transakcji z ``SELECT … FOR UPDATE`` na wierszu połączenia —
      dwa procesy (zadanie Celery, widok panelu, polecenie) nigdy nie
      odświeżają jednocześnie,
    * zaczyna się od ponownego odczytu tokena z bazy (mógł go już wymienić
      inny proces; wtedy odświeżamy NOWYM tokenem, nie swoją starą kopią),
    * zapisuje nowy token w tej samej transakcji, a transakcja jest
      ``durable`` — commit następuje od razu po odświeżeniu, zanim pójdzie
      jakiekolwiek kolejne zapytanie. Wywołanie wewnątrz cudzej transakcji
      to błąd programisty (``RuntimeError`` z Django), bo token mógłby
      zginąć przy jej wycofaniu.
    """

    def __init__(self, polaczenie: "PolonPolaczenie", **kw):
        self.polaczenie = polaczenie
        super().__init__(
            polaczenie.refresh_token,
            institution=polaczenie.instytucja_uuid,
            environment=polaczenie.srodowisko,
            **kw,
        )

    def refresh(self) -> Token:
        blad = None
        with transaction.atomic(durable=True):
            zablokowane = PolonPolaczenie.objects.select_for_update().get(
                pk=self.polaczenie.pk
            )
            if zablokowane.refresh_token != self.refresh_token:
                # Inny proces odświeżył w międzyczasie — nasza kopia jest
                # już unieważniona; jej użycie odwołałoby sesję.
                logger.info(
                    "POL-on: token połączenia %s wymieniony przez inny proces",
                    zablokowane.pk,
                )
                self.refresh_token = zablokowane.refresh_token
            if zablokowane.wymaga_ponownego_logowania or not self.refresh_token:
                blad = PolonReloginRequired(KOMUNIKAT_PONOWNE_LOGOWANIE)
            else:
                try:
                    token = super().refresh()
                except PolonReloginRequired as e:
                    # Oznaczenie musi przetrwać — dlatego zapis tu, a wyjątek
                    # dopiero po zatwierdzeniu transakcji.
                    zablokowane.oznacz_wymaga_logowania(e)
                    blad = e
                else:
                    zablokowane.zapisz_tokeny(token)
        if blad is not None:
            self.polaczenie.wymaga_ponownego_logowania = True
            raise blad
        self.polaczenie.refresh_token = token.refresh_token
        self.polaczenie.refresh_wygasa = zablokowane.refresh_wygasa
        self.polaczenie.wymaga_ponownego_logowania = False
        return token


class PolonPobranie(models.Model):
    """Jeden przebieg pobierania danych jednego rodzaju z POL-on."""

    class Status(models.TextChoices):
        W_TOKU = "w_toku", "W toku"
        ZAKONCZONE = "zakonczone", "Zakończone"
        BLAD = "blad", "Błąd"

    polaczenie = models.ForeignKey(
        PolonPolaczenie, on_delete=models.CASCADE, related_name="pobrania"
    )
    rodzaj = models.CharField(max_length=32, choices=RodzajDanych.choices)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.W_TOKU
    )
    rozpoczeto = models.DateTimeField(auto_now_add=True)
    zakonczono = models.DateTimeField(null=True, blank=True)
    uzytkownik = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    liczba_stron = models.PositiveIntegerField(default=0)
    liczba_rekordow = models.PositiveIntegerField("Zapisane rekordy", default=0)
    liczba_nowych = models.PositiveIntegerField("Nowe rekordy", default=0)
    pominieto = models.PositiveIntegerField("Pominięte (bez identyfikatora)", default=0)
    liczba_szczegolow = models.PositiveIntegerField(
        "Pobrane szczegóły (pracownicy)", default=0
    )
    blad = models.TextField(blank=True, default="")
    ostrzezenia = models.TextField("Ostrzeżenia", blank=True, default="")

    class Meta:
        ordering = ["-rozpoczeto"]
        verbose_name = "pobranie z POL-on"
        verbose_name_plural = "pobrania z POL-on"

    def __str__(self):
        return f"{self.get_rodzaj_display()} — {self.rozpoczeto:%Y-%m-%d %H:%M}"


class PolonRekord(models.Model):
    """Surowy rekord pobrany z API POL-on (JSON bez PESEL i numerów
    dokumentów — patrz :func:`polon2_client.strip_identity_data`)."""

    uczelnia = models.ForeignKey(
        "bpp.Uczelnia", on_delete=models.CASCADE, related_name="+"
    )
    instytucja_uuid = models.UUIDField("UUID instytucji w POL-on")
    rodzaj = models.CharField(max_length=32, choices=RodzajDanych.choices)
    identyfikator = models.CharField(
        "Identyfikator w POL-on", max_length=255, db_index=True
    )
    dane = models.JSONField()
    szczegoly = models.JSONField(
        "Szczegóły",
        default=dict,
        blank=True,
        help_text="Odpowiedzi zapytań o szczegóły rekordu (dla pracownika: "
        "dane osobowe, zatrudnienia, warunki zatrudnienia, oświadczenia "
        "o dyscyplinach i liczbie N, stopnie i tytuły, funkcje) — bez PESEL "
        "i numerów dokumentów.",
    )
    szczegoly_pobrano = models.DateTimeField("Szczegóły pobrano", null=True, blank=True)
    pierwsze_pobranie = models.DateTimeField()
    ostatnie_pobranie = models.DateTimeField()
    pobranie = models.ForeignKey(
        PolonPobranie,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="Ostatnie pobranie",
    )

    class Meta:
        verbose_name = "rekord z POL-on"
        verbose_name_plural = "rekordy z POL-on"
        ordering = ["rodzaj", "identyfikator"]
        constraints = [
            models.UniqueConstraint(
                fields=["instytucja_uuid", "rodzaj", "identyfikator"],
                name="polon_rekord_unikalny_identyfikator",
            )
        ]

    def __str__(self):
        return f"{self.get_rodzaj_display()} {self.identyfikator}"


class ImportAutorowPolon(LiveOperation):
    """Wzbogacenie autorów BPP danymi pracowników z POL-on.

    Najpierw podgląd (``zapisz_zmiany_do_bazy=False``): lista zmian dla
    każdego pracownika. Zapis to ponowny przebieg z
    ``zapisz_zmiany_do_bazy=True`` (jak w imporcie POLON z pliku).
    Uzupełniamy wyłącznie PUSTE pola; różnice w polach wypełnionych są
    tylko raportowane (wyjątek: tytuł, gdy zaznaczono
    :attr:`aktualizuj_tytuly`). Nowych autorów nie tworzymy.
    """

    host_template_name = "polon_api/import_autorow_polon.html"
    result_template_name = "polon_api/import_autorow_polon_result.html"

    uczelnia = models.ForeignKey(
        "bpp.Uczelnia", on_delete=models.CASCADE, related_name="+"
    )
    zapisz_zmiany_do_bazy = models.BooleanField(default=False)
    aktualizuj_tytuly = models.BooleanField(
        "Aktualizuj tytuły",
        default=False,
        help_text="Zastąp tytuł autora w BPP tytułem z POL-on, gdy się "
        "różnią (domyślnie tylko uzupełniamy brakujący tytuł).",
    )

    class Meta:
        verbose_name = "import autorów z POL-on"
        verbose_name_plural = "importy autorów z POL-on"
        ordering = ["-created_on"]

    def __str__(self):
        tryb = "zapis" if self.zapisz_zmiany_do_bazy else "podgląd"
        return f"Import autorów z POL-on ({tryb}, {self.created_on:%Y-%m-%d %H:%M})"

    def run(self, p):
        from bpp.wersjonowanie import jako_uzytkownik

        from .import_autorow import analizuj_import_autorow

        with jako_uzytkownik(self.owner):
            statystyki = analizuj_import_autorow(self, p)
        p.result({"statystyki": statystyki})

    def get_details_set(self):
        return self.wiersze.all()

    def on_restart(self):
        self.wiersze.all().delete()

    def reset_liveops_state(self):
        from import_polon.models import _POLA_LIVEOPS_RESET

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

    @property
    def statystyki(self):
        return (self.result_context or {}).get("statystyki")


class WierszImportuAutorowPolon(models.Model):
    class Status(models.TextChoices):
        ZMIANY = "zmiany", "zmiany"
        BEZ_ZMIAN = "bez_zmian", "bez zmian"
        NIEDOPASOWANY = "niedopasowany", "nie dopasowano autora"
        POMINIETY = "pominiety", "pominięty"

    parent = models.ForeignKey(
        ImportAutorowPolon, on_delete=models.CASCADE, related_name="wiersze"
    )
    rekord = models.ForeignKey(
        PolonRekord, on_delete=models.SET_NULL, null=True, blank=True
    )
    polon_id = models.CharField(max_length=255)
    osoba = models.CharField("Pracownik w POL-on", max_length=512)
    autor = models.ForeignKey(
        "bpp.Autor", on_delete=models.SET_NULL, null=True, blank=True
    )
    status = models.CharField(max_length=16, choices=Status.choices)
    zmiany = models.JSONField(default=list)
    uwagi = models.JSONField(default=list)

    class Meta:
        ordering = ["osoba", "pk"]
