import contextlib
import logging
import re
import threading
import time
import unicodedata
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.contrib.contenttypes.fields import GenericRelation
from django.db import models, transaction
from django.utils import timezone
from liveops.models import LiveOperation
from polon2_client import (
    ENVIRONMENTS,
    PROD,
    PolonClient,
    PolonConnectionError,
    PolonHTTPError,
    PolonReloginRequired,
    Token,
)

from bpp.fields import EncryptedTextField
from import_polon.models import CofanieImportuMixin, ZmianaZImportu

from .teksty import tekst_z_polon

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
    JEDNOSTKA = "jednostka", "Struktura uczelni (jednostki)"


SRODOWISKA = [(k, f"{k} ({e.api_url})") for k, e in ENVIRONMENTS.items()]


class NiegotowePolaczenie(Exception):
    """Użytkownik nie może teraz pobierać z POL-on (brak tokena, wygasł,
    nie wybrano instytucji albo instytucja nie zgadza się z uczelnią).
    Treść to komunikat dla użytkownika."""


class PolonInstytucja(models.Model):
    """Powiązanie uczelni BPP z instytucją w POL-on.

    Rekordy POL-on należą do uczelni (:attr:`PolonRekord.uczelnia`
    + UUID instytucji), a tokeny — do użytkowników. Powiązanie powstaje,
    gdy pierwszy użytkownik po zalogowaniu wybierze instytucję dla
    uczelni; kolejni użytkownicy muszą wybrać tę samą instytucję (w tym
    samym środowisku), inaczej pobieranie jest zablokowane. Zmiana
    powiązania = usunięcie go przez superużytkownika (lista „Uczelnie
    w POL-on”) i ponowny wybór instytucji.

    Wiersz służy też za znacznik „pobieranie trwa” — dla jednej uczelni
    naraz działa jedno pobieranie, niezależnie od tego, czyim tokenem.
    """

    uczelnia = models.OneToOneField(
        "bpp.Uczelnia", on_delete=models.CASCADE, related_name="polon_instytucja"
    )
    instytucja_uuid = models.UUIDField("UUID instytucji w POL-on", unique=True)
    instytucja_nazwa = models.CharField(
        "Instytucja w POL-on", max_length=512, blank=True, default=""
    )
    srodowisko = models.CharField(
        "Środowisko", max_length=10, choices=SRODOWISKA, default=PROD
    )
    powiazano = models.DateTimeField("Powiązano", auto_now_add=True)
    powiazal = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="Powiązał(a)",
    )
    pobieranie_od = models.DateTimeField(
        "Pobieranie trwa od",
        null=True,
        blank=True,
        help_text="Znacznik, że trwa pobieranie danych tej uczelni — drugie "
        "pobieranie (także innego użytkownika) nie rusza równolegle.",
    )

    class Meta:
        verbose_name = "uczelnia w POL-on"
        verbose_name_plural = "uczelnie w POL-on"

    def __str__(self):
        return f"{self.uczelnia} → {self.instytucja_nazwa or self.instytucja_uuid}"

    def zajmij_pobieranie(self) -> bool:
        """Ustawia znacznik „pobieranie trwa”; ``False``, gdy inne pobieranie
        tej uczelni już trwa (i nie jest porzucone).

        Atomowe (jeden ``UPDATE … WHERE``), więc dwa zadania naraz nie
        zajmą uczelni jednocześnie.
        """
        teraz = timezone.now()
        porzucone = teraz - timedelta(hours=POBIERANIE_PORZUCONE_PO_GODZINACH)
        zajeto = (
            PolonInstytucja.objects.filter(pk=self.pk)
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
        # Tylko własny znacznik: po przerwaniu przez strażnika uczelnię mogło
        # już zająć nowe pobieranie, którego zawieszone zadanie nie zwolni.
        qs = PolonInstytucja.objects.filter(pk=self.pk)
        if self.pobieranie_od is not None:
            qs = qs.filter(pobieranie_od=self.pobieranie_od)
        qs.update(pobieranie_od=None)
        self.pobieranie_od = None

    @property
    def pobieranie_trwa(self):
        return self.pobieranie_od is not None and self.pobieranie_od >= (
            timezone.now() - timedelta(hours=POBIERANIE_PORZUCONE_PO_GODZINACH)
        )

    def zgodna(self, token: "PolonToken") -> bool:
        return (
            token.instytucja_uuid == self.instytucja_uuid
            and token.srodowisko == self.srodowisko
        )

    def dane_do_usuniecia(self) -> dict:
        """Ile pobranych danych POL-on uczelni zniknie przy przepięciu."""
        return {
            "rekordow": PolonRekord.objects.filter(
                uczelnia_id=self.uczelnia_id
            ).count(),
            "pobran": PolonPobranie.objects.filter(
                uczelnia_id=self.uczelnia_id
            ).count(),
        }

    def przepnij(self, token: "PolonToken", kto) -> dict:
        """Wiąże uczelnię z instytucją (i środowiskiem) wybraną w ``token``
        i usuwa dane pobrane z dotychczasowej instytucji — rekordy z dwóch
        instytucji (albo z produkcji i demo) nie mogą się mieszać.

        Importy (dyscyplin, autorów) zostają: to historia zmian w BPP.
        Zwraca liczby usuniętych rekordów i pobrań."""
        if self.pobieranie_trwa:
            raise NiegotowePolaczenie(
                "Pobieranie z POL-on trwa — przepięcie po jego zakończeniu."
            )
        with transaction.atomic():
            zajeta = (
                PolonInstytucja.objects.filter(instytucja_uuid=token.instytucja_uuid)
                .exclude(pk=self.pk)
                .first()
            )
            if zajeta is not None:
                raise InstytucjaNiepasujaca(
                    f"Instytucja „{token.instytucja_nazwa}” jest powiązana "
                    f"z uczelnią {zajeta.uczelnia}."
                )
            usuniete = self.dane_do_usuniecia()
            PolonRekord.objects.filter(uczelnia_id=self.uczelnia_id).delete()
            PolonPobranie.objects.filter(uczelnia_id=self.uczelnia_id).delete()
            self.instytucja_uuid = token.instytucja_uuid
            self.instytucja_nazwa = token.instytucja_nazwa
            self.srodowisko = token.srodowisko
            self.powiazal = kto
            self.powiazano = timezone.now()
            self.save()
        return usuniete


class InstytucjaNiepasujaca(Exception):
    """Wybrana instytucja POL-on nie odpowiada uczelni w BPP."""


def _normalizuj_nazwe(nazwa) -> str:
    """Nazwa do porównania: bez wielkości liter, polskich znaków,
    cudzysłowów i nadmiarowych spacji."""
    tekst = unicodedata.normalize("NFKD", str(nazwa or "").replace("ł", "l"))
    tekst = tekst.replace("Ł", "L")
    tekst = "".join(z for z in tekst if not unicodedata.combining(z))
    tekst = re.sub(r"[\"'„”«»]", "", tekst)
    return " ".join(tekst.casefold().split())


def uuid_polon_z_pbn(instytucja_pbn) -> UUID | None:
    """UUID instytucji w POL-on 2 według PBN (``polonUuid`` w danych
    instytucji; starsze ``polonUid`` to identyfikator starego POL-on —
    liczy się tylko, gdy ma postać UUID)."""
    if instytucja_pbn is None:
        return None
    wersje = list(instytucja_pbn.versions or [])
    # Najpierw wersja bieżąca, potem od najnowszej.
    wersje.sort(key=lambda w: not w.get("current"))
    kandydaci = [(w.get("object") or {}).get("polonUuid") for w in wersje] + [
        instytucja_pbn.polonUid
    ]
    for kandydat in kandydaci:
        try:
            return UUID(str(kandydat).strip())
        except ValueError:
            continue  # pusty albo identyfikator starego POL-on
    return None


def niezgodnosc_z_uczelnia(uczelnia, uuid, nazwa) -> str:
    """Opis, dlaczego instytucja POL-on ``uuid``/``nazwa`` NIE odpowiada
    uczelni w BPP; pusty napis — pasuje.

    Konto MCL może mieć role w kilku instytucjach; to zabezpieczenie nie
    pozwala pobrać do uczelni danych innej instytucji:

    * gdy PBN zna UUID uczelni w POL-on 2 (instytucja PBN uczelni,
      ``polonUuid``) — UUID musi się zgadzać,
    * w przeciwnym razie nazwa instytucji w POL-on musi się zgadzać
      z nazwą uczelni w BPP albo z nazwą jej instytucji w PBN.
    """
    if uczelnia is None:
        return ""
    instytucja_pbn = getattr(uczelnia, "pbn_uid", None)
    uuid_pbn = uuid_polon_z_pbn(instytucja_pbn)
    if uuid_pbn is not None:
        if uuid_pbn == UUID(str(uuid)):
            return ""
        return (
            f"Instytucja „{nazwa}” ({uuid}) to nie uczelnia {uczelnia}: według "
            f"PBN uczelnia ma w POL-on identyfikator {uuid_pbn}."
        )
    nazwy = {_normalizuj_nazwe(uczelnia.nazwa)}
    if instytucja_pbn is not None and instytucja_pbn.name:
        nazwy.add(_normalizuj_nazwe(instytucja_pbn.name))
    if _normalizuj_nazwe(nazwa) in nazwy:
        return ""
    return (
        f"Instytucja „{nazwa}” ({uuid}) to nie uczelnia {uczelnia}: nazwa "
        "w POL-on różni się od nazwy uczelni w BPP, a PBN nie podaje "
        "identyfikatora uczelni w POL-on. Jeśli to ta sama uczelnia, popraw "
        "nazwę uczelni w BPP albo powiąż uczelnię z instytucją PBN."
    )


class PolonToken(models.Model):
    """Połączenie JEDNEGO użytkownika BPP z API POL-on 2.

    Każdy użytkownik loguje się do POL-on sam (login MCL, hasło, kod OTP)
    — jak do PBN (:class:`bpp.models.PBNTokenUzytkownika`). Przechowujemy
    WYŁĄCZNIE refresh token (offline, ważny 30 dni od ostatniego użycia),
    zaszyfrowany (:class:`bpp.fields.EncryptedTextField`). Hasła ani kodu
    OTP nie zapisujemy nigdzie.
    """

    uzytkownik = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="polon_token",
        verbose_name="Użytkownik",
    )
    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        on_delete=models.CASCADE,
        related_name="+",
        null=True,
        blank=True,
        help_text="Uczelnia, której dane ten użytkownik pobiera z POL-on.",
    )
    srodowisko = models.CharField(
        "Środowisko", max_length=10, choices=SRODOWISKA, default=PROD
    )
    login = models.CharField("Login w MCL OPI", max_length=255, blank=True, default="")
    refresh_token = EncryptedTextField("Refresh token", blank=True, default="")
    refresh_wygasa = models.DateTimeField(
        "Token ważny do",
        null=True,
        blank=True,
        help_text="Termin przedłuża się przy każdym użyciu tokena (pobraniu danych).",
    )
    zalogowano = models.DateTimeField("Ostatnie logowanie", null=True, blank=True)
    instytucja_uuid = models.UUIDField(
        "UUID instytucji w POL-on", null=True, blank=True
    )
    instytucja_nazwa = models.CharField(
        "Instytucja w POL-on", max_length=512, blank=True, default=""
    )
    wymaga_ponownego_logowania = models.BooleanField(default=False)
    ostatni_blad = models.TextField("Ostatni błąd", blank=True, default="")

    class Meta:
        verbose_name = "połączenie użytkownika z POL-on"
        verbose_name_plural = "połączenia użytkowników z POL-on"

    def __str__(self):
        return f"POL-on ({self.srodowisko}): {self.uzytkownik}"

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
        """Oznacza token po :class:`polon2_client.PolonReloginRequired`."""
        self.wymaga_ponownego_logowania = True
        self.ostatni_blad = f"{KOMUNIKAT_PONOWNE_LOGOWANIE} ({tekst_z_polon(blad)})"
        self.save(update_fields=["wymaga_ponownego_logowania", "ostatni_blad"])

    def klient(self, **kw) -> "KlientPolonBPP":
        """Klient :mod:`polon2_client` z bezpiecznym odświeżaniem tokena
        (patrz :class:`KlientPolonBPP`)."""
        return KlientPolonBPP(self, **kw)

    @property
    def token_wygasl(self):
        return self.refresh_wygasa is not None and self.refresh_wygasa <= timezone.now()

    @property
    def zalogowany(self):
        """Token jest i (o ile wiemy) działa."""
        return bool(
            self.refresh_token
            and not self.wymaga_ponownego_logowania
            and not self.token_wygasl
        )

    def powiazanie(self) -> PolonInstytucja | None:
        """Powiązanie uczelni tego tokena z instytucją POL-on (albo ``None``)."""
        if self.uczelnia_id is None:
            return None
        return PolonInstytucja.objects.filter(uczelnia_id=self.uczelnia_id).first()

    def instytucja_do_pobierania(self) -> PolonInstytucja:
        """Powiązanie uczelni, do której wolno pobierać tym tokenem.

        :raises NiegotowePolaczenie: z komunikatem dla użytkownika, gdy token
            nie działa, nie wybrano instytucji albo wybrana instytucja nie
            jest tą, z którą powiązano uczelnię.
        """
        if not self.zalogowany or not self.instytucja_uuid or not self.uczelnia_id:
            raise NiegotowePolaczenie(self.status())
        powiazanie = self.powiazanie()
        if powiazanie is None or self.niezgodnosc(powiazanie):
            raise NiegotowePolaczenie(self.status())
        return powiazanie

    def niezgodnosc(self, powiazanie=None) -> str:
        """Opis niezgodności instytucji tokena z uczelnią (pusty, gdy brak):
        instytucja nie odpowiada uczelni w BPP (UUID z PBN albo nazwa) albo
        jest inna niż ta, z którą powiązano uczelnię."""
        if self.instytucja_uuid and self.uczelnia_id:
            blad = niezgodnosc_z_uczelnia(
                self.uczelnia, self.instytucja_uuid, self.instytucja_nazwa
            )
            if blad:
                return f"{blad} Pobieranie zablokowane."
        powiazanie = powiazanie or self.powiazanie()
        if powiazanie is None or powiazanie.zgodna(self):
            return ""
        return (
            f"Uczelnia {self.uczelnia} jest powiązana z instytucją POL-on "
            f"„{powiazanie.instytucja_nazwa}” ({powiazanie.instytucja_uuid}, "
            f"środowisko {powiazanie.srodowisko}), a wybrano "
            f"„{self.instytucja_nazwa}” ({self.instytucja_uuid}, środowisko "
            f"{self.srodowisko}) — pobieranie zablokowane. Wybierz właściwą "
            "instytucję albo przepnij uczelnię na wybraną (strona „POL-on”; "
            "potrzebne uprawnienie do zmiany „Uczelni w POL-on”)."
        )

    def _uczelnia_powiazana_z(self, uuid):
        """Powiązanie instytucji ``uuid`` z INNĄ uczelnią niż token."""
        return (
            PolonInstytucja.objects.select_related("uczelnia")
            .filter(instytucja_uuid=uuid)
            .exclude(uczelnia_id=self.uczelnia_id)
            .first()
        )

    def pasuje_do_uczelni(self, uuid, nazwa) -> bool:
        """Czy instytucję POL-on wolno wybrać dla uczelni tego tokena
        (por. :func:`niezgodnosc_z_uczelnia`)."""
        uuid = UUID(str(uuid))
        inna = self._uczelnia_powiazana_z(uuid)
        uczelnia = inna.uczelnia if inna is not None else self.uczelnia
        return not niezgodnosc_z_uczelnia(uczelnia, uuid, nazwa)

    def wybierz_instytucje(self, uuid, nazwa):
        """Zapisuje instytucję wybraną przez użytkownika i pilnuje powiązania
        uczelni z instytucją (:class:`PolonInstytucja`).

        * Instytucja powiązana już z inną uczelnią — token przechodzi na tę
          uczelnię (rekordy należą do uczelni powiązanej z instytucją).
        * Uczelnia bez powiązania — powstaje powiązanie z wybraną instytucją
          (pierwsze połączenie).
        * Uczelnia powiązana z INNĄ instytucją — token zostaje zapisany, ale
          pobieranie jest zablokowane (:meth:`instytucja_do_pobierania`).

        Instytucja, która nie odpowiada uczelni w BPP (UUID z PBN albo
        nazwa — :func:`niezgodnosc_z_uczelnia`), jest odrzucana wyjątkiem
        :class:`InstytucjaNiepasujaca`; nic nie zostaje zapisane.

        Zwraca listę ``(poziom, komunikat)`` dla użytkownika, poziom to
        ``"info"`` albo ``"warning"``.
        """
        nazwa = tekst_z_polon(nazwa, limit=512)  # nazwa z POL-on — do długości pola
        uuid = UUID(str(uuid))
        komunikaty = []
        with transaction.atomic():
            inna = self._uczelnia_powiazana_z(uuid)
            blad = niezgodnosc_z_uczelnia(
                inna.uczelnia if inna is not None else self.uczelnia, uuid, nazwa
            )
            if blad:
                raise InstytucjaNiepasujaca(blad)
            if inna is not None:
                self.uczelnia = inna.uczelnia
                komunikaty.append(
                    (
                        "info",
                        f"Instytucja „{nazwa}” jest powiązana z uczelnią "
                        f"{inna.uczelnia} — dane z POL-on będą zapisywane dla "
                        "tej uczelni.",
                    )
                )
            self.instytucja_uuid = uuid
            self.instytucja_nazwa = nazwa
            self.save(update_fields=["uczelnia", "instytucja_uuid", "instytucja_nazwa"])
            powiazanie, utworzono = PolonInstytucja.objects.get_or_create(
                uczelnia_id=self.uczelnia_id,
                defaults={
                    "instytucja_uuid": uuid,
                    "instytucja_nazwa": nazwa,
                    "srodowisko": self.srodowisko,
                    "powiazal": self.uzytkownik,
                },
            )
        if utworzono:
            komunikaty.append(
                (
                    "info",
                    f"Uczelnię {self.uczelnia} powiązano z instytucją POL-on "
                    f"„{nazwa}” ({uuid}).",
                )
            )
        elif not powiazanie.zgodna(self):
            komunikaty.append(("warning", self.niezgodnosc(powiazanie)))
        elif powiazanie.instytucja_nazwa != nazwa:
            powiazanie.instytucja_nazwa = nazwa
            powiazanie.save(update_fields=["instytucja_nazwa"])
        return komunikaty

    def status(self):
        """Opis stanu połączenia do wyświetlenia użytkownikowi."""
        if not self.refresh_token:
            return "Niepołączone — zaloguj się do POL-on."
        if self.wymaga_ponownego_logowania or self.token_wygasl:
            return "Token wygasł albo został unieważniony — zaloguj się ponownie."
        if not self.instytucja_uuid or not self.uczelnia_id:
            return "Zalogowano — wybierz instytucję."
        niezgodnosc = self.niezgodnosc()
        if niezgodnosc:
            return niezgodnosc
        opis = (
            f"Połączono z POL-on ({self.srodowisko}): {self.instytucja_nazwa} "
            f"→ uczelnia {self.uczelnia}."
        )
        if self.refresh_wygasa is not None and self.refresh_wygasa - timezone.now() < (
            timedelta(days=OSTRZEGAJ_DNI_PRZED_WYGASNIECIEM)
        ):
            return (
                f"{opis} Token wkrótce wygaśnie — pobierz dane albo zaloguj "
                "się ponownie."
            )
        return opis

    @property
    def gotowe(self):
        try:
            self.instytucja_do_pobierania()
        except NiegotowePolaczenie:
            return False
        return True


class KlientPolonBPP(PolonClient):
    """Klient POL-on dla tokena jednego użytkownika (:class:`PolonToken`).

    MCL OPI przy KAŻDYM odświeżeniu wydaje nowy refresh token i unieważnia
    stary, a ponowne użycie starego odwołuje całą sesję (użytkownik musi się
    zalogować od nowa z kodem OTP). Dlatego odświeżenie:

    * idzie w transakcji z ``SELECT … FOR UPDATE`` na wierszu tokena
      użytkownika — dwa procesy (zadanie Celery, widok panelu, polecenie)
      nigdy nie odświeżają tego samego tokena jednocześnie,
    * zaczyna się od ponownego odczytu tokena z bazy (mógł go już wymienić
      inny proces; wtedy odświeżamy NOWYM tokenem, nie swoją starą kopią),
    * zapisuje nowy token w tej samej transakcji, a transakcja jest
      ``durable`` — commit następuje od razu po odświeżeniu, zanim pójdzie
      jakiekolwiek kolejne zapytanie. Wywołanie wewnątrz cudzej transakcji
      to błąd programisty (``RuntimeError`` z Django), bo token mógłby
      zginąć przy jej wycofaniu.
    """

    def __init__(self, token: "PolonToken", dlawik=None, **kw):
        self.polon_token = token
        #: :class:`polon_api.dlawik.Dlawik` — gdy klient jest używany z kilku
        #: wątków naraz; ``None`` = bez ograniczeń (jeden wątek).
        self.dlawik = dlawik
        # Odświeżanie tokena z kilku wątków naraz — jedno na raz w procesie
        # (między procesami pilnuje tego blokada wiersza w bazie).
        self._blokada_tokena = threading.RLock()
        super().__init__(
            token.refresh_token,
            institution=token.instytucja_uuid,
            environment=token.srodowisko,
            **kw,
        )

    #: Ile razy ponawiamy zapytanie po błędzie sieci (np. przekroczony czas
    #: odpowiedzi) i ile sekund czekamy przed kolejną próbą. Serwery POL-on
    #: potrafią chwilowo nie odpowiadać na jedną stronę listy, a pojedynczy
    #: błąd przerywałby całe pobieranie.
    PONOWIENIA = 2
    PRZERWA_PRZED_PONOWIENIEM = 5
    #: Przeciążenie serwera (HTTP 429/503): ile razy ponawiamy i ile sekund
    #: czekamy (razy numer próby); przy okazji dławik zmniejsza liczbę
    #: równoległych zapytań.
    KODY_PRZECIAZENIA = (429, 503)
    PONOWIENIA_PRZY_PRZECIAZENIU = 5
    PRZERWA_PRZY_PRZECIAZENIU = 10

    def _miejsce(self):
        if self.dlawik is None:
            return contextlib.nullcontext()
        return self.dlawik.miejsce()

    def get(self, path, params=None, **kw):
        bledy_sieci = przeciazenia = 0
        while True:
            try:
                with self._miejsce():
                    wynik = super().get(path, params, **kw)
            except PolonConnectionError:
                bledy_sieci += 1
                if bledy_sieci > self.PONOWIENIA:
                    raise
                logger.warning(
                    "POL-on: błąd połączenia przy %s (próba %d z %d), ponawiam",
                    path,
                    bledy_sieci,
                    self.PONOWIENIA + 1,
                    exc_info=True,
                )
                time.sleep(self.PRZERWA_PRZED_PONOWIENIEM)
            except PolonHTTPError as e:
                if e.status_code not in self.KODY_PRZECIAZENIA:
                    raise
                przeciazenia += 1
                if przeciazenia > self.PONOWIENIA_PRZY_PRZECIAZENIU:
                    raise
                if self.dlawik is not None:
                    self.dlawik.przeciazenie()
                logger.warning(
                    "POL-on: serwer przeciążony (HTTP %s) przy %s — zwalniam "
                    "(równolegle: %s), próba %d z %d",
                    e.status_code,
                    path,
                    self.dlawik.limit if self.dlawik else 1,
                    przeciazenia,
                    self.PONOWIENIA_PRZY_PRZECIAZENIU + 1,
                )
                time.sleep(self.PRZERWA_PRZY_PRZECIAZENIU * przeciazenia)
            else:
                if self.dlawik is not None:
                    self.dlawik.udane_zapytanie()
                return wynik

    def _access_token(self) -> str:
        with self._blokada_tokena:
            return super()._access_token()

    def refresh(self) -> Token:
        with self._blokada_tokena:
            return self._odswiez()

    def _odswiez(self) -> Token:
        blad = None
        with transaction.atomic(durable=True):
            zablokowany = PolonToken.objects.select_for_update().get(
                pk=self.polon_token.pk
            )
            if zablokowany.refresh_token != self.refresh_token:
                # Inny proces odświeżył w międzyczasie — nasza kopia jest
                # już unieważniona; jej użycie odwołałoby sesję.
                logger.info(
                    "POL-on: token %s wymieniony przez inny proces", zablokowany.pk
                )
                self.refresh_token = zablokowany.refresh_token
            if zablokowany.wymaga_ponownego_logowania or not self.refresh_token:
                blad = PolonReloginRequired(KOMUNIKAT_PONOWNE_LOGOWANIE)
            else:
                try:
                    token = super().refresh()
                except PolonReloginRequired as e:
                    # Oznaczenie musi przetrwać — dlatego zapis tu, a wyjątek
                    # dopiero po zatwierdzeniu transakcji.
                    zablokowany.oznacz_wymaga_logowania(e)
                    blad = e
                else:
                    zablokowany.zapisz_tokeny(token)
        if blad is not None:
            self.polon_token.wymaga_ponownego_logowania = True
            raise blad
        self.polon_token.refresh_token = token.refresh_token
        self.polon_token.refresh_wygasa = zablokowany.refresh_wygasa
        self.polon_token.wymaga_ponownego_logowania = False
        return token


class PolonPobranie(models.Model):
    """Jeden przebieg pobierania danych jednego rodzaju z POL-on."""

    class Status(models.TextChoices):
        W_TOKU = "w_toku", "W toku"
        ZAKONCZONE = "zakonczone", "Zakończone"
        BLAD = "blad", "Błąd"

    uczelnia = models.ForeignKey(
        "bpp.Uczelnia", on_delete=models.CASCADE, related_name="+"
    )
    instytucja_uuid = models.UUIDField("UUID instytucji w POL-on")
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
        verbose_name="Użytkownik (czyim tokenem)",
    )
    liczba_stron = models.PositiveIntegerField(default=0)
    liczba_rekordow = models.PositiveIntegerField("Zapisane rekordy", default=0)
    liczba_nowych = models.PositiveIntegerField("Nowe rekordy", default=0)
    liczba_zmienionych = models.PositiveIntegerField(
        "Zmienione rekordy",
        default=0,
        help_text="Rekordy, których dane albo szczegóły różniły się od "
        "zapisanych — każdy dostał nową wersję w historii zmian.",
    )
    pominieto = models.PositiveIntegerField("Pominięte (bez identyfikatora)", default=0)
    liczba_szczegolow = models.PositiveIntegerField(
        "Pobrane szczegóły (pracownicy)", default=0
    )
    blad = models.TextField(blank=True, default="")
    ostrzezenia = models.TextField("Ostrzeżenia", blank=True, default="")
    #: Bieżący etap trwającego pobierania (do paska postępu na stronie
    #: POL-on), aktualizowany przy każdym zapytaniu do API, np.
    #: ``{"etap": "szczegoly", "osoba": 3, "z": 220, "zapytanie": 5,
    #: "zapytan": 11, "co": "warunki_zatrudnienia"}``.
    postep = models.JSONField("Bieżący etap", default=dict, blank=True, null=True)
    #: Ostatni realny postęp (nowe zapytanie, strona, pracownik) — po nim
    #: strażnik (:func:`polon_api.straz.straz_pobierania`) poznaje, że
    #: pobieranie wisi.
    sygnal = models.DateTimeField("Ostatni postęp", null=True, blank=True)
    #: Ustawiane przez strażnika albo przycisk „Anuluj pobieranie”; zadanie
    #: sprawdza je przy każdym zgłoszeniu postępu i kończy się.
    przerwij = models.BooleanField("Przerwać", default=False)

    class Meta:
        ordering = ["-rozpoczeto"]
        verbose_name = "pobranie z POL-on"
        verbose_name_plural = "pobrania z POL-on"

    def __str__(self):
        return (
            f"Pobranie nr {self.pk}: {self.get_rodzaj_display()} — "
            f"{timezone.localtime(self.rozpoczeto):%Y-%m-%d %H:%M}"
        )


class PolonRekord(models.Model):
    """Surowy rekord pobrany z API POL-on (JSON bez PESEL i numerów
    dokumentów — patrz :func:`polon2_client.strip_identity_data`).

    Kolejne pobranie nadpisuje rekord, a zmiany są śledzone w historii
    wersji (django-reversion, rejestracja w :mod:`polon_api.apps`): nowa
    wersja powstaje tylko wtedy, gdy :attr:`dane` albo :attr:`szczegoly`
    faktycznie się zmieniły (patrz :mod:`polon_api.pobieranie`).
    """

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


class ImportAutorowPolon(CofanieImportuMixin, LiveOperation):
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
    nazwa_url_cofniecia = "polon_api:import_autorow_cofnij"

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
    pomin_uproszczone = models.BooleanField(
        "Pomiń osoby z uproszczonymi warunkami zatrudnienia", default=False
    )
    zmiany_z_importu = GenericRelation(
        ZmianaZImportu, content_type_field="import_typ", object_id_field="import_id"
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


class _RekordyRodzaju(models.Manager):
    """Rekordy z POL-on jednego rodzaju (menedżer modeli pośredniczących)."""

    def __init__(self, rodzaj):
        super().__init__()
        self.rodzaj = rodzaj

    def get_queryset(self):
        return super().get_queryset().filter(rodzaj=self.rodzaj)


# Modele pośredniczące — osobne listy w panelu redagowania (jak dane z PBN),
# każda z kolumnami właściwymi dla swojego rodzaju danych.


class _RekordRodzaju:
    """Rekord zapisany przez model pośredniczący ma zawsze jego rodzaj."""

    RODZAJ = None

    def save(self, *args, **kwargs):
        self.rodzaj = self.RODZAJ
        super().save(*args, **kwargs)


class PolonPracownik(_RekordRodzaju, PolonRekord):
    RODZAJ = RodzajDanych.PRACOWNIK
    objects = _RekordyRodzaju(RODZAJ)

    class Meta:
        proxy = True
        verbose_name = "pracownik z POL-on"
        verbose_name_plural = "pracownicy z POL-on"


class PolonProjekt(_RekordRodzaju, PolonRekord):
    RODZAJ = RodzajDanych.PROJEKT
    objects = _RekordyRodzaju(RODZAJ)

    class Meta:
        proxy = True
        verbose_name = "projekt naukowy z POL-on"
        verbose_name_plural = "projekty naukowe z POL-on"


class PolonPatent(_RekordRodzaju, PolonRekord):
    RODZAJ = RodzajDanych.PATENT
    objects = _RekordyRodzaju(RODZAJ)

    class Meta:
        proxy = True
        verbose_name = "patent z POL-on"
        verbose_name_plural = "patenty z POL-on"


class PolonOsiagniecie(_RekordRodzaju, PolonRekord):
    RODZAJ = RodzajDanych.OSIAGNIECIE_ARTYSTYCZNE
    objects = _RekordyRodzaju(RODZAJ)

    class Meta:
        proxy = True
        verbose_name = "osiągnięcie artystyczne z POL-on"
        verbose_name_plural = "osiągnięcia artystyczne z POL-on"


class PolonJednostka(_RekordRodzaju, PolonRekord):
    RODZAJ = RodzajDanych.JEDNOSTKA
    objects = _RekordyRodzaju(RODZAJ)

    class Meta:
        proxy = True
        verbose_name = "jednostka uczelni z POL-on"
        verbose_name_plural = "struktura uczelni z POL-on (jednostki)"
