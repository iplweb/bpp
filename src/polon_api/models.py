from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from polon2_client import ENVIRONMENTS, PROD, PolonClient, Token

from bpp.fields import EncryptedTextField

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

    def klient(self, token: Token | None = None, **kw) -> PolonClient:
        """Klient :mod:`polon2_client`; nowe tokeny zapisują się same."""
        return PolonClient(
            token or self.refresh_token,
            institution=self.instytucja_uuid,
            environment=self.srodowisko,
            on_token_refresh=self.zapisz_tokeny,
            **kw,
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
    blad = models.TextField(blank=True, default="")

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
