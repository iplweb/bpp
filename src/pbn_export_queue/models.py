import logging
import sys
import traceback
from enum import Enum

from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError, connection, models, transaction
from django.db.models import Exists, OuterRef, PositiveIntegerField, Q, Value
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils import timezone

from bpp.util import zaloguj_polkniety_wyjatek
from bpp.zglaszanie_bledow import capture_exception, capture_message
from django_bpp.settings.base import AUTH_USER_MODEL
from pbn_api.exceptions import (
    AccessDeniedException,
    AlreadyEnqueuedError,
    CharakterFormalnyMissingPBNUID,
    CharakterFormalnyNieobslugiwanyError,
    HttpException,
    NeedsPBNAuthorisationException,
    PKZeroExportDisabled,
    PraceSerwisoweException,
    ResourceLockedException,
    StatementsResendFailedException,
    WillNotExportError,
)

logger = logging.getLogger(__name__)


#: Nazwa częściowego unikatu z Meta.constraints — jedyny IntegrityError,
#: który wolno przetłumaczyć na domenowe „już w kolejce".
NAZWA_UNIKATU_AKTYWNEGO_WPISU = "pbn_export_queue_jeden_aktywny_wpis_na_uczelnie"

#: ``filter_rekord_do_wysylki`` bez uczelni: wpisy rekordu wszystkich uczelni.
WSZYSTKIE_UCZELNIE = object()


def _to_kolizja_aktywnego_wpisu(exc):
    """Czy ten ``IntegrityError`` NAPRAWDĘ znaczy „już w kolejce"?

    psycopg wystawia nazwę naruszonego ograniczenia w
    ``exc.__cause__.diag.constraint_name``; gdy jej nie ma (inny sterownik
    albo backend) — fallback na tekst wyjątku.

    Tłumaczenie „w ciemno" połykało naruszenie NOT NULL na ``zamowil``
    (operacja systemowa bez użytkownika) i zamieniało brak wycofania
    oświadczeń w PBN w niewinny komunikat „już w kolejce".
    """
    diag = getattr(getattr(exc, "__cause__", None), "diag", None)
    nazwa = getattr(diag, "constraint_name", None)
    if nazwa:
        return nazwa == NAZWA_UNIKATU_AKTYWNEGO_WPISU
    return NAZWA_UNIKATU_AKTYWNEGO_WPISU in str(exc)


class PBN_Export_QueueQuerySet(models.QuerySet):
    def bez_nieaktualnych(self):
        """Pomija wpisy, których rekord wysłano później pomyślnie.

        ``rodzaj_bledu`` czyści wyłącznie ``ponow_wysylke()``, więc stary błąd
        zostaje w kolejce na zawsze — nawet gdy ten sam rekord (ten sam
        ``content_type`` + ``object_id``) poszedł potem do PBN nowym wpisem.
        Taki błąd jest nieaktualny i nie wymaga już niczyjej uwagi.

        Operacja późniejszego wpisu nie ma znaczenia: udane wycofanie
        oświadczeń (rekord w koszu) też czyni stary błąd wysyłki
        bezprzedmiotowym.

        Przy więcej niż jednej uczelni sukces musi być tej samej uczelni:
        praca wspólna wysłana pomyślnie przez uczelnię A nie trafiła przez to
        na profil uczelni B, więc błąd B zostaje aktualny
        (``ta_sama_uczelnia_co_outer``).
        """
        pozniejszy_sukces = self.model.objects.filter(
            content_type=OuterRef("content_type"),
            object_id=OuterRef("object_id"),
            zakonczono_pomyslnie=True,
            wysylke_zakonczono__gt=OuterRef("wysylke_zakonczono"),
        ).ta_sama_uczelnia_co_outer()
        return self.exclude(Exists(pozniejszy_sukces))

    def ta_sama_uczelnia_co_outer(self):
        """W podzapytaniu: tylko wpisy uczelni wpisu zewnętrznego (``OuterRef``).

        - 0 lub 1 uczelnia w systemie: bez filtra — jak w ``dla_uczelni()``
          cała kolejka (także legacy ``NULL``) należy do jednej uczelni,
        - >1 uczelnia: ta sama uczelnia; ``NULL`` pasuje do ``NULL``
          (samo ``=`` w SQL nie łączy ``NULL``-i, stąd ``Coalesce``).
        """
        if not self.model._wiele_uczelni_w_systemie():
            return self
        return self.alias(_uczelnia_klucz=Coalesce("uczelnia", Value(0))).filter(
            _uczelnia_klucz=Coalesce(OuterRef("uczelnia"), Value(0))
        )

    def pola_klucza_rekordu(self):
        """Pola wyznaczające „ten sam rekord" w kolejce.

        Przy więcej niż jednej uczelni wysyłka tej samej pracy przez dwie
        uczelnie to dwie osobne sprawy (dwa profile PBN), więc klucz
        obejmuje też uczelnię.
        """
        if self.model._wiele_uczelni_w_systemie():
            return ("content_type", "object_id", "uczelnia")
        return ("content_type", "object_id")

    def bledy_techniczne(self):
        """Aktualne błędy techniczne: bez wykluczonych i bez nieaktualnych.

        Wspólna definicja dla licznika na stronie kolejki i jego odświeżania
        przez JS (``PBNExportQueueCountsView``).
        """
        return self.filter(
            zakonczono_pomyslnie=False,
            rodzaj_bledu=RodzajBledu.TECHNICZNY,
            wykluczone=False,
        ).bez_nieaktualnych()

    def liczba_rekordow(self):
        """Ile różnych rekordów (``content_type`` + ``object_id``, przy wielu
        uczelniach także ``uczelnia`` — ``pola_klucza_rekordu``) jest
        w zbiorze — ten sam rekord bywa w kolejce wiele razy.

        ``order_by()`` jest konieczne: domyślne sortowanie modelu trafiłoby
        do SELECT DISTINCT i rozbiło grupy.
        """
        return self.order_by().values(*self.pola_klucza_rekordu()).distinct().count()

    def dla_uczelni(self, uczelnia):
        """Wpisy kolejki należące do danej uczelni (multi-hosted).

        Uczelnia wysyła do PBN wyłącznie na profil własnej instytucji, więc
        wpisy innych uczelni są dla niej bezużyteczne — a ich podgląd czy
        ponowna wysyłka to wyciek między uczelniami.

        - 0 uczelni: cała kolejka (bez filtra),
        - 1 uczelnia: jej wpisy i legacy ``NULL`` — ale nie wpisy uczelni
          przeniesionej do kosza (kosz kolejki nie blokuje, a ich ponowna
          wysyłka szłaby z konfiguracją PBN usuniętej uczelni),
        - >1 uczelnia: ściśle ``uczelnia=U``; wpisy ``NULL`` nie dają się
          przypisać, więc nikt ich tu nie widzi (zostają w adminie),
        - >1 uczelnia i ``uczelnia is None`` (domena bez mapowania): pusto.
        """
        from bpp.models import Uczelnia

        inne = Uczelnia.objects.all()
        if uczelnia is not None:
            inne = inne.exclude(pk=uczelnia.pk)
        if not inne.exists():
            if uczelnia is None:
                return self.all()
            return self.filter(
                models.Q(uczelnia=uczelnia) | models.Q(uczelnia__isnull=True)
            )
        if uczelnia is None:
            return self.none()
        return self.filter(uczelnia=uczelnia)


class PBN_Export_QueueManager(models.Manager.from_queryset(PBN_Export_QueueQuerySet)):
    def filter_rekord_do_wysylki(self, rekord, uczelnia=WSZYSTKIE_UCZELNIE):
        """Niezakończone wpisy kolejki rekordu.

        Bez ``uczelnia`` — wpisy wszystkich uczelni (kosz: rekord z jakimkolwiek
        wpisem nie trafia do kosza). Z ``uczelnia`` przy więcej niż jednej
        uczelni w systemie — tylko wpisy tej uczelni (``None`` = wpisy bez
        uczelni): praca współautorska idzie do PBN osobno z każdej uczelni,
        na jej profil instytucji. Przy jednej uczelni ``uczelnia`` nie zawęża
        — cała kolejka należy do niej (także legacy ``NULL``).
        """
        qs = self.filter(
            content_type=ContentType.objects.get_for_model(rekord),
            object_id=rekord.pk,
            wysylke_zakonczono=None,
        )
        if uczelnia is WSZYSTKIE_UCZELNIE or not self.model._wiele_uczelni_w_systemie():
            return qs
        if uczelnia is None:
            return qs.filter(uczelnia__isnull=True)
        return qs.filter(uczelnia=uczelnia)

    def zablokuj_rekord(self, rekord):
        """Transakcyjna blokada doradcza rekordu, wspólna dla WSZYSTKICH
        ścieżek kolejkowania i dla kosza/przywrócenia (``operacje.py``).

        Blokująca (krótkie sekcje). Wołać w ``transaction.atomic()`` —
        w autocommicie blokada puściłaby od razu. Klucz z nazwy
        (``advisory_lock_id``) — rozłączny z sesyjną blokadą workera
        i z dwuargumentowymi blokadami triggerów cache.
        """
        from django_bpp.db_locks import advisory_lock_id

        ct = ContentType.objects.get_for_model(rekord)
        klucz = advisory_lock_id(f"pbn_export_queue.rekord:{ct.pk}:{rekord.pk}")
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s)", [klucz])

    def sprawdz_czy_nie_w_koszu(self, rekord):
        """Pod ``zablokuj_rekord``: rekordu z kosza nie wysyłamy do PBN
        (stan czytany z bazy, nie z instancji)."""
        model = type(rekord)
        if not hasattr(model, "deleted_objects"):
            return
        w_koszu = model._base_manager.filter(
            pk=rekord.pk, deleted_at__isnull=False
        ).exists()
        if w_koszu:
            raise RekordWKoszuPBN(
                f"Rekord „{rekord}” jest w koszu — nie wysyła się go do PBN."
            )

    def uczelnie_wysylki(self, rekord, uczelnia):
        """Uczelnie, z których praca idzie do PBN przy jednym zleceniu.

        Przy jednej uczelni (albo bez uczelni zlecającej) — tylko
        ``uczelnia``. Przy kilku — uczelnia zlecająca i każda uczelnia
        współautorów z włączoną wysyłką do PBN (integracja i „aktualizuj na
        bieżąco”): praca współautorska idzie na profil każdej z nich, każda
        z oświadczeniami swoich autorów (``uczelnia_oswiadczen``).
        """
        from bpp.models import Uczelnia

        if uczelnia is None or not self.model._wiele_uczelni_w_systemie():
            return [uczelnia]
        wspolautorzy = Uczelnia.objects.filter(
            pk__in=_id_uczelni_autorstw(rekord),
            pbn_integracja=True,
            pbn_aktualizuj_na_biezaco=True,
        ).exclude(pk=uczelnia.pk)
        return [uczelnia, *wspolautorzy.order_by("pk")]

    def uczelnie_pominiete(self, rekord, uczelnia):
        """Uczelnie współautorów, na których profil praca NIE pójdzie, bo
        mają wyłączoną wysyłkę do PBN (integrację albo „aktualizuj na
        bieżąco”). Wysyłający dostaje o nich ostrzeżenie; ustawień innej
        uczelni nie zmieniamy i jej wyłączenie nie blokuje wysyłki."""
        from bpp.models import Uczelnia

        if uczelnia is None or not self.model._wiele_uczelni_w_systemie():
            return []
        wysylane = [u.pk for u in self.uczelnie_wysylki(rekord, uczelnia)]
        return list(
            Uczelnia.objects.filter(pk__in=_id_uczelni_autorstw(rekord))
            .exclude(pk__in=wysylane)
            .order_by("pk")
        )

    def sprobuj_utworzyc_wpisy(self, user, rekord, uczelnia=None):
        """Wpisy WYSYŁKI dla każdej z ``uczelnie_wysylki``. Zwraca listę
        utworzonych (pierwszy — uczelni zlecającej, jeśli powstał).

        Wpis uczelni, w której zlecający nie jest zalogowany do PBN, czeka
        w kolejce, aż ktoś się tam zaloguje
        (``kolejka_ponow_wysylke_prac_po_zalogowaniu``).

        :raises AlreadyEnqueuedError: gdy nie powstał żaden wpis (wszystkie
            już czekają w kolejce).
        :raises RekordWKoszuPBN: rekord w koszu.
        """
        utworzone = []
        for u in self.uczelnie_wysylki(rekord, uczelnia):
            try:
                utworzone.append(self.sprobuj_utowrzyc_wpis(user, rekord, uczelnia=u))
            except RekordWKoszuPBN:
                raise
            except AlreadyEnqueuedError:
                continue  # ta uczelnia już ma wpis — idempotencja
        if not utworzone:
            raise AlreadyEnqueuedError("ten rekord jest już w kolejce do wysyłki")
        return utworzone

    def sprobuj_utowrzyc_wpis(self, user, rekord, uczelnia=None, operacja=None):
        with transaction.atomic():
            self.zablokuj_rekord(rekord)
            if operacja != PBN_Export_Queue.Operacja.WYCOFANIE:
                # Wycofanie zleca sam kosz — rekord jest wtedy w koszu.
                self.sprawdz_czy_nie_w_koszu(rekord)
            return self._utworz_wpis(user, rekord, uczelnia, operacja)

    def _utworz_wpis(self, user, rekord, uczelnia, operacja):
        # Szybka ścieżka (przyjazny błąd bez trafiania w constraint bazy).
        # Pod ``zablokuj_rekord`` to sprawdzenie jest wiążące; unikat w bazie
        # jest ostatnią linią obrony.
        if self.filter_rekord_do_wysylki(rekord, uczelnia).exists():
            raise AlreadyEnqueuedError("ten rekord jest już w kolejce do wysyłki")

        kwargs = {
            "rekord_do_wysylki": rekord,
            "zamowil": user,
            "uczelnia": uczelnia,
        }
        if operacja is not None:
            # Pominięcie zostawia default modelu (WYSYLKA), więc wszystkie
            # dotychczasowe wywołania działają bez zmian.
            kwargs["operacja"] = operacja

        # Właściwe zabezpieczenie przed wyścigiem: między exists() a create()
        # inny proces mógł dodać aktywny wpis. Częściowy unikat
        # (content_type, object_id, uczelnia) WHERE wysylke_zakonczono IS NULL
        # zamienia
        # ten TOCTOU w twardy IntegrityError, który tłumaczymy na domenowy
        # AlreadyEnqueuedError. savepoint (atomic) izoluje błąd, żeby nie
        # unieważnić ewentualnej otaczającej transakcji.
        try:
            with transaction.atomic():
                return self.create(**kwargs)
        except IntegrityError as e:
            # Tylko kolizja częściowego unikatu znaczy „już w kolejce".
            # Każde inne naruszenie (NOT NULL na `zamowil` przy operacji
            # systemowej, zerwany FK) MUSI polecieć w górę — inaczej
            # zniknęłoby pod komunikatem sugerującym, że wszystko gra.
            if not _to_kolizja_aktywnego_wpisu(e):
                raise
            raise AlreadyEnqueuedError(
                "ten rekord jest już w kolejce do wysyłki"
            ) from e


def _id_uczelni_autorstw(rekord):
    """Zbiór ``pk`` uczelni z autorstw rekordu."""
    autorzy = getattr(rekord, "autorzy_set", None)
    # Praca_Doktorska / Praca_Habilitacyjna mają ``autorzy_set`` jako zwykłą
    # listę (bez ``values_list``) — jednostka jest na samej pracy.
    if hasattr(autorzy, "values_list"):
        ids = set(autorzy.values_list("jednostka__uczelnia_id", flat=True))
    elif getattr(rekord, "jednostka_id", None) is not None:
        ids = {rekord.jednostka.uczelnia_id}
    else:
        ids = set()
    ids.discard(None)
    return ids


#: Przestrzeń kluczy blokad doradczych kolejki PBN: JEDNOARGUMENTOWY klucz
#: ``bigint`` (w ``pg_locks``: ``objsubid = 1``) — rozłączny z dwuargumentowym
#: ``pg_advisory_xact_lock(ct, id)`` triggerów cache (``objsubid = 2``), więc
#: wysyłka do PBN nie blokuje edycji rekordu.
def klucz_blokady_rekordu(content_type_id, object_id):
    return (int(content_type_id) << 32) | int(object_id)


class RekordWKoszuPBN(AlreadyEnqueuedError):
    """Rekordu z kosza nie kolejkuje się do wysyłki do PBN."""


class OperacjaNaWpisieZablokowana(AlreadyEnqueuedError):
    """Ręczna operacja na wpisie kolejki niedozwolona."""


class WycofanieZablokowane(OperacjaNaWpisieZablokowana):
    """Na zleceniach WYCOFANIA nie ma żadnych ręcznych operacji (usunięcie,
    ponowna wysyłka, „spróbuj wysłać") — także po zakończeniu: to historia.
    Kolejka obsługuje je sama, aż do skutku."""


class WpisWTrakcieWysylki(OperacjaNaWpisieZablokowana):
    """Wpisu, który worker właśnie wysyła, nie można usunąć."""


class SendStatus(Enum):
    RETRY_SOON = 0  # few seconds, 423 Locked
    RETRY_LATER = 1  # few minutes
    RETRY_MUCH_LATER = 2  # few hours, PraceSerwisoweExecption

    RETRY_AFTER_USER_AUTHORISED = 3  # when user logs in + authorizes

    WYKLUCZONE = 4  # intentionally excluded from export (design reasons, not errors)

    FINISHED_OKAY = 5
    FINISHED_ERROR = 6

    # Inny worker trzyma wiersz (select_for_update skip_locked) — on go
    # obsłuży; bieżące zadanie kończy bez ponawiania.
    LOCKED_ELSEWHERE = 7


class RodzajBledu(models.TextChoices):
    TECHNICZNY = "TECH", "Techniczny"
    MERYTORYCZNY = "MERYT", "Merytoryczny"


def model_table_exists(model):
    """Check if a model's table exists"""
    from django.db import connection

    table_name = model._meta.db_table
    return table_name in connection.introspection.table_names()


class PBN_Export_Queue(models.Model):
    object_id = PositiveIntegerField()
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    rekord_do_wysylki = GenericForeignKey()

    # PROTECT: konta z wpisami kolejki nie da się usunąć (dezaktywuje się
    # je) — kto zlecił wysyłkę/wycofanie w PBN jest śladem audytu.
    zamowil = models.ForeignKey(AUTH_USER_MODEL, on_delete=models.PROTECT)

    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="pbn_export_queue",
    )

    zamowiono = models.DateTimeField(auto_now_add=True, db_index=True)

    wysylke_podjeto = models.DateTimeField(null=True, blank=True)
    wysylke_zakonczono = models.DateTimeField(null=True, blank=True, db_index=True)

    ilosc_prob = models.PositiveSmallIntegerField(default=0)
    zakonczono_pomyslnie = models.BooleanField(null=True, default=None, db_index=True)
    komunikat = models.TextField(null=True, blank=True)  # noqa: DJ001

    retry_after_user_authorised = models.BooleanField(
        null=True, default=None, db_index=True
    )

    rodzaj_bledu = models.CharField(  # noqa: DJ001
        max_length=5,
        choices=RodzajBledu.choices,
        null=True,
        blank=True,
        db_index=True,
        verbose_name="Rodzaj błędu",
    )

    wykluczone = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name="Wykluczone z eksportu",
        help_text="Publikacja wykluczona z eksportu z przyczyn projektowych (nie błąd)",
    )

    class Operacja(models.TextChoices):
        WYSYLKA = "wysylka", "Wysyłka"
        WYCOFANIE = "wycofanie", "Wycofanie oświadczeń"

    operacja = models.CharField(
        max_length=16,
        choices=Operacja.choices,
        default=Operacja.WYSYLKA,
        db_index=True,
        verbose_name="Operacja",
        help_text="Wycofanie usuwa oświadczenia dyscyplin publikacji z profilu "
        "instytucji w PBN (soft-delete rekordu). Nie kasuje samego obiektu "
        "publikacji w PBN — ten jest współdzielony między instytucjami.",
    )

    objects = PBN_Export_QueueManager()

    class Meta:
        verbose_name = "Kolejka eksportu do PBN"
        verbose_name_plural = "Kolejka eksportu do PBN"
        ordering = ("-zamowiono", "zamowil")
        constraints = [
            # Co najwyżej JEDEN aktywny (niezakończony) wpis na rekord
            # i uczelnię: praca współautorska kilku uczelni idzie do PBN
            # osobno z każdej z nich (każda na swój profil instytucji).
            # Brak uczelni (legacy NULL) liczy się jak jedna „uczelnia 0" —
            # samo ``uczelnia`` w unikacie nie łączyłoby NULL-i. Warunek
            # pokrywa się z filter_rekord_do_wysylki().
            models.UniqueConstraint(
                "content_type",
                "object_id",
                Coalesce("uczelnia", Value(0)),
                condition=Q(wysylke_zakonczono__isnull=True),
                name=NAZWA_UNIKATU_AKTYWNEGO_WPISU,
            ),
        ]

    def __str__(self):
        return f"Zlecenie wysyłki do PBN dla {self.rekord_do_wysylki}"

    def delete(self, *args, **kwargs):
        """Usuwać wolno wyłącznie wpis WYSYŁKI, którego worker akurat nie
        wysyła (np. wiszący w ponawianiu). Zlecenia wycofania nie są
        usuwalne nigdy — to historia (``WycofanieZablokowane``)."""
        self.zablokuj_reczna_operacje()
        with transaction.atomic():
            klucz = klucz_blokady_rekordu(self.content_type_id, self.object_id)
            with connection.cursor() as cur:
                # Ta sama blokada, którą worker trzyma przez całą wysyłkę.
                cur.execute("SELECT pg_try_advisory_xact_lock(%s)", [klucz])
                if not cur.fetchone()[0]:
                    raise WpisWTrakcieWysylki(
                        "Ten wpis jest właśnie wysyłany do PBN — spróbuj za chwilę."
                    )
            return super().delete(*args, **kwargs)

    def zablokuj_reczna_operacje(self):
        """Żadnych ręcznych operacji na zleceniach wycofania."""
        if self.operacja == self.Operacja.WYCOFANIE:
            raise WycofanieZablokowane(
                "Zleceń wycofania z PBN nie usuwa się ani nie wysyła ręcznie "
                "— kolejka obsługuje je sama, aż do skutku."
            )

    def rekord_istnieje_w_bazie(self):
        """Czy wiersz rekordu FIZYCZNIE istnieje (także w koszu)."""
        model = self.content_type.model_class() if self.content_type_id else None
        if model is None or not model_table_exists(model):
            return False
        return model._base_manager.filter(pk=self.object_id).exists()

    @property
    def ostatnia_aktualizacja(self):
        """Returns the most recent update timestamp"""
        if self.wysylke_zakonczono:
            return self.wysylke_zakonczono
        elif self.wysylke_podjeto:
            return self.wysylke_podjeto
        else:
            return self.zamowiono

    def check_if_record_still_exists(self):
        if not self.content_type_id:
            return False

        try:
            # Check iftable exists for that model...
            if not model_table_exists(self.content_type.model_class()):
                return False

            try:
                obiekt = self.content_type.get_object_for_this_type(pk=self.object_id)
            except ObjectDoesNotExist:
                return False

            # ⚠️ `get_object_for_this_type` pyta `_base_manager`, który z
            # definicji NIE filtruje (Django wymaga, żeby zwracał wszystkie
            # wiersze). Rekord soft-skasowany jest więc tą drogą nadal
            # znajdowany, mimo że `objects` go nie pokazuje. Dla WYSYŁKI
            # „w koszu" ma znaczyć „nie ma go" — inaczej wysyłalibyśmy do PBN
            # publikację, którą operator usunął.
            #
            # Dla WYCOFANIA ta sama przesłanka prowadzi do wniosku
            # przeciwnego: oświadczenia wycofujemy WŁAŚNIE dlatego, że rekord
            # trafił do kosza, więc soft-delete jest tu stanem oczekiwanym,
            # a nie powodem przerwania. Bez tego warunku gałąź WYCOFANIE
            # w `send_to_pbn()` byłaby martwym kodem, a sprzątaczka kolejki
            # (`kolejka_wyczysc_wpisy_bez_rekordow`) po cichu kasowałaby
            # zlecenia wycofania, zostawiając oświadczenia w PBN.
            #
            # Rekord skasowany TWARDO (wiersza nie ma) nadal daje False dla
            # obu operacji — bez wiersza nie odczytamy `pbn_uid`, więc nie ma
            # czego wycofywać. To świadoma, głośna porażka.
            if (
                self.operacja != self.Operacja.WYCOFANIE
                and getattr(obiekt, "deleted_at", None) is not None
            ):
                return False

            if obiekt:
                return True
        except self.content_type.model_class().DoesNotExist:
            return False

    def prepare_for_resend(self, user=None, message_suffix=""):
        """Przygotowuje obiekt do ponownej wysyłki.

        Pod tą samą blokadą rekordu co kosz (``zablokuj_rekord``): rekordu
        z kosza nie wysyłamy ponownie (``RekordWKoszuPBN``).

        :raises AlreadyEnqueuedError: gdy wpis jest już zakończony, a dla tego
            samego rekordu i uczelni istnieje INNY aktywny wpis — uaktywnienie
            tego złamałoby częściowy unikat (jeden aktywny wpis na rekord
            i uczelnię). Rekord
            i tak czeka w kolejce, więc nie dublujemy.
        """
        self.refresh_from_db()

        self.zablokuj_reczna_operacje()

        with transaction.atomic():
            rekord = self.rekord_do_wysylki
            if rekord is not None:
                type(self).objects.zablokuj_rekord(rekord)
                type(self).objects.sprawdz_czy_nie_w_koszu(rekord)
            if self.wysylke_zakonczono is not None:
                istnieje_inny_aktywny = (
                    type(self)
                    .objects.filter_rekord_do_wysylki(
                        rekord,
                        # Wpis bez uczelni (legacy) przy kilku uczelniach
                        # nie wie, na czyj profil — blokuje go wpis dowolnej.
                        self.uczelnia
                        if self.uczelnia_id is not None
                        else WSZYSTKIE_UCZELNIE,
                    )
                    .exclude(pk=self.pk)
                    .exists()
                )
                if istnieje_inny_aktywny:
                    raise AlreadyEnqueuedError(
                        "dla tego rekordu istnieje już aktywny wpis w kolejce"
                    )

            self.wysylke_zakonczono = None
            self.zakonczono_pomyslnie = None
            self.retry_after_user_authorised = None
            self.rodzaj_bledu = None
            self.wykluczone = False

            msg = "Ponownie wysłano"
            if user is not None:
                self.zamowil = user
                msg += f" przez użytkownika: {user}"
            if message_suffix is not None:
                msg += f"{message_suffix}"
            msg += ". "
            self.dopisz_komunikat(msg)

            self.save()

    def sprobuj_wyslac_do_pbn(self):
        from pbn_export_queue.tasks import task_sprobuj_wyslac_do_pbn

        task_sprobuj_wyslac_do_pbn.delay(self.pk)

    def dopisz_komunikat(self, msg):
        res = str(timezone.now())
        res += "\n" + "==============================================================="
        res += "\n" + msg + "\n"
        if self.komunikat:
            self.komunikat = "\n" + res + "\n" + self.komunikat
        else:
            self.komunikat = res

    def error(self, msg, rodzaj=None):
        self.wysylke_zakonczono = timezone.now()
        self.zakonczono_pomyslnie = False
        self.rodzaj_bledu = rodzaj
        self.dopisz_komunikat(msg)
        self.save()
        return SendStatus.FINISHED_ERROR

    def exclude(self, msg):
        """Oznacza element jako wykluczone z eksportu (WYKLUCZONE).

        Używane dla publikacji, które z przyczyn projektowych nie mogą być eksportowane
        (np. nieobsługiwany charakter formalny, wyłączony eksport PK=0).
        To nie jest błąd - to zamierzone zachowanie systemu.
        """
        self.wysylke_zakonczono = timezone.now()
        self.zakonczono_pomyslnie = False
        self.wykluczone = True
        self.rodzaj_bledu = None  # To nie jest błąd
        self.dopisz_komunikat(msg)
        self.save()
        return SendStatus.WYKLUCZONE

    def _is_pbn_validation_error(self, exc):
        """Sprawdza czy HttpException zawiera błąd walidacji z PBN."""
        if not exc.json:
            return False

        # Format 1: {"details": {...}} - obiekt z niepustym details
        if isinstance(exc.json, dict) and "details" in exc.json and exc.json["details"]:
            return True

        # Format 2: [{"code": "NOT_UNIQUE_PUBLICATION", ...}] - tablica z kodem błędu
        if (
            isinstance(exc.json, list)
            and exc.json
            and isinstance(exc.json[0], dict)
            and "code" in exc.json[0]
        ):
            return True

        return False

    def _handle_retry_exception(self, exc):
        """Obsługuje wyjątki wymagające ponowienia. Zwraca SendStatus lub None."""
        if isinstance(exc, PraceSerwisoweException):
            self.dopisz_komunikat("Prace serwisowe w PBN, spróbuję za kilka godzin")
            self.save()
            return SendStatus.RETRY_MUCH_LATER

        if isinstance(exc, NeedsPBNAuthorisationException):
            self.dopisz_komunikat(
                "Użytkownik bez autoryzacji w PBN, spróbuję po zalogowaniu do PBN."
            )
            self.retry_after_user_authorised = True
            self.save()
            return SendStatus.RETRY_AFTER_USER_AUTHORISED

        if isinstance(exc, ResourceLockedException):
            self.dopisz_komunikat(f"{exc}, ponowiam wysyłkę za kilka minut...")
            self.save()
            return SendStatus.RETRY_LATER

        if isinstance(exc, HttpException) and exc.status_code == 423:
            # 423 = Locked (RFC 4918), blokada przejściowa — zawsze ponawiamy.
            # Pas bezpieczeństwa na wypadek, gdy pbn-client nie rozpozna
            # kształtu odpowiedzi i nie podniesie ResourceLockedException.
            self.dopisz_komunikat(
                "Zasób zablokowany w PBN (HTTP 423), ponawiam wysyłkę za kilka minut..."
            )
            self.save()
            return SendStatus.RETRY_LATER

        if isinstance(exc, StatementsResendFailedException):
            # Publikacja została wysłana do PBN (POST /repositorium OK),
            # ale synchronizacja oświadczeń (GET/DELETE/POST /v2) wyczerpała
            # retry w sync_publication. Ponawiamy po kilku minutach —
            # zwykle chwilowa niedostępność PBN.
            self.dopisz_komunikat(
                f"Synchronizacja oświadczeń nie powiodła się po wyczerpaniu prób "
                f"(PBN UID={exc.pbn_uid}): {exc.last_error}. "
                f"Ponowię wysyłkę za kilka minut..."
            )
            self.save()
            return SendStatus.RETRY_LATER

        return None

    def _handle_exclude_exception(self, exc):
        """Obsługuje wyjątki prowadzące do wykluczenia. Zwraca SendStatus lub None."""
        if isinstance(exc, CharakterFormalnyNieobslugiwanyError):
            return self.exclude(
                "Wykluczone: Charakter formalny tego rekordu nie jest ustawiony jako "
                "wysyłany do PBN. Zmień konfigurację bazy BPP, Redagowanie -> Dane "
                "systemowe -> Charaktery formalne"
            )

        if isinstance(exc, PKZeroExportDisabled):
            return self.exclude(
                "Wykluczone: Eksport prac bez punktów PK wyłączony w konfiguracji."
            )

        # CharakterFormalnyMissingPBNUID - wykluczone (brak mapowania PBN dla typu)
        if isinstance(exc, CharakterFormalnyMissingPBNUID):
            return self.exclude(
                f"Wykluczone: Charakter formalny nie ma przypisanego rodzaju PBN. {exc}"
            )

        return None

    def _handle_pbn_exception(self, exc):
        """Obsługuje wyjątki z wysyłki do PBN. Zwraca SendStatus lub None."""
        # Sprawdź wyjątki wymagające ponowienia
        result = self._handle_retry_exception(exc)
        if result is not None:
            return result

        # Sprawdź wyjątki prowadzące do wykluczenia
        result = self._handle_exclude_exception(exc)
        if result is not None:
            return result

        if isinstance(exc, AccessDeniedException):
            return self.error(
                "Brak uprawnień, załączam traceback:\n" + traceback.format_exc(),
                rodzaj=RodzajBledu.TECHNICZNY,
            )

        # WillNotExportError i podklasy (DOIorWWWMissing, LanguageMissingPBNUID, etc.)
        # PKZeroExportDisabled i CharakterFormalnyMissingPBNUID są obsłużone wcześniej
        if isinstance(exc, WillNotExportError):
            return self.error(
                f"Rekord nie może być wysłany do PBN: {exc}\n\n"
                + traceback.format_exc(),
                rodzaj=RodzajBledu.MERYTORYCZNY,
            )

        # HttpException - sprawdź czy to błąd walidacji (MERYTORYCZNY) czy techniczny
        if isinstance(exc, HttpException):
            if self._is_pbn_validation_error(exc):
                return self.error(
                    "Błąd walidacji po stronie PBN, załączam traceback:\n"
                    + traceback.format_exc(),
                    rodzaj=RodzajBledu.MERYTORYCZNY,
                )

            # Inny HttpException bez walidacji - błąd techniczny
            return self.error(
                "Wystąpił błąd HTTP z PBN, załączam traceback:\n"
                + traceback.format_exc(),
                rodzaj=RodzajBledu.TECHNICZNY,
            )

        # Nieobsługiwany wyjątek
        capture_exception(sys.exc_info())
        return self.error(
            "Wystąpił nieobsługiwany błąd, załączam traceback:\n"
            + traceback.format_exc(),
            rodzaj=RodzajBledu.TECHNICZNY,
        )

    def _handle_successful_send(self, sent_data, notificator):
        """Obsługuje pomyślną wysyłkę do PBN."""
        msg = (
            "Wysłano poprawnie. Link do wysłanego kodu JSON <a href="
            + reverse("admin:pbn_api_sentdata_change", args=[sent_data.pk])
            + ">tutaj</a>. "
        )
        extra_info = "\n".join(notificator)
        if extra_info:
            msg += "\n\nDodatkowe informacje:\n" + extra_info

        self.wysylke_zakonczono = timezone.now()
        self.dopisz_komunikat(msg)
        self.zakonczono_pomyslnie = True
        self.save()
        return SendStatus.FINISHED_OKAY

    def _pozyskaj_klienta_pbn(self):
        """Buduje klienta PBN dla TEGO wpisu kolejki.

        Uczelnia z FK wpisu (``self.uczelnia``) — nigdy „pierwsza z brzegu":
        dawne API uczelni domyślnej zostało trwale usunięte i jest pilnowane
        guardem ``bpp/tests/test_multihosted_get_default_guard.py``. Dla
        wpisów legacy (``uczelnia_id is None``, sprzed migracji ``0009``)
        jedyny dozwolony fallback to „jedyna-albo-głośny-błąd".

        Token: z konta PBN zamawiającego — ``get_pbn_user()`` respektuje
        ``przedstawiaj_w_pbn_jako``, więc konto techniczne (operacje
        systemowe) można podpiąć pod konto z ważnym tokenem bez zmiany kodu.
        """
        from bpp.models import Uczelnia

        pbn_user = self.zamowil.get_pbn_user()
        uczelnia = self.uczelnia or Uczelnia.objects.get_single_uczelnia_or_fail()
        # Token konta dla aplikacji PBN TEJ uczelni (każda ma własną).
        return uczelnia.pbn_client(pbn_user.pbn_token_dla(uczelnia))

    def withdraw_from_pbn(self):
        """Gałąź WYCOFANIE — cienkie wywołanie prymitywu.

        NIE woła klienta PBN bezpośrednio i NIE dotyka ``SentData`` — robi
        to ``wycofaj_oswiadczenia()``, wspólne z wejściem synchronicznym.
        Tu wyłącznie: pozyskanie klienta, wywołanie prymitywu i tłumaczenie
        wyniku/wyjątku na ``SendStatus``. Wycofanie NIGDY nie kończy się
        błędem — patrz ``_obsluz_blad_wycofania``.

        :return: SendStatus
        """
        from pbn_api.wycofanie import wycofaj_oswiadczenia

        try:
            client = self._pozyskaj_klienta_pbn()
        except Exception as exc:
            zaloguj_polkniety_wyjatek(
                "Nie udało się zbudować klienta PBN do wycofania oświadczeń "
                f"(PBN_Export_Queue pk={self.pk})",
                logger=logger,
                do_monitoringu=False,  # zgłoszenie w _obsluz_blad_wycofania
            )
            return self._obsluz_blad_wycofania(exc)

        try:
            wynik = wycofaj_oswiadczenia(
                self.rekord_do_wysylki, client, uczelnia=self.uczelnia
            )
        except Exception as exc:
            zaloguj_polkniety_wyjatek(
                "Błąd podczas wycofywania oświadczeń z PBN z kolejki eksportu "
                f"(PBN_Export_Queue pk={self.pk})",
                logger=logger,
                do_monitoringu=False,  # zgłoszenie w _obsluz_blad_wycofania
            )
            return self._obsluz_blad_wycofania(exc)

        # POMINIETO (rekord bez PBN UID) też kończy wpis sukcesem: nic nie
        # poszło do PBN, więc stan docelowy jest osiągnięty. To gate
        # obronny — `zakolejkuj_wycofanie` takich wpisów w ogóle nie tworzy.
        self.wysylke_zakonczono = timezone.now()
        self.zakonczono_pomyslnie = True
        self.dopisz_komunikat(wynik.komunikat)
        self.save()
        return SendStatus.FINISHED_OKAY

    def _obsluz_blad_wycofania(self, exc):
        """Wycofanie zostaje w kolejce, aż się uda (decyzja właściciela).

        Rekord stoi wtedy w koszu, a jego oświadczenia w PBN — dopóki wpis
        nie wyjdzie z kolejki (i dopóki trwa, rekordu nie da się przywrócić).
        Problemy z autoryzacją (wygasły token, konto bez tokenu — np.
        techniczne ``bpp-system``) → czekamy na zalogowanie do PBN;
        wszystko inne → ponowienie z rosnącym odstępem. „Nie ma czego
        wycofać" kończy się sukcesem w ``wycofaj_oswiadczenia``.
        """
        status = self._handle_retry_exception(exc)
        if status is not None:
            return status

        if isinstance(exc, (AccessDeniedException, WillNotExportError)):
            self.dopisz_komunikat(
                f"Brak ważnej autoryzacji w PBN ({exc}). Wycofanie czeka "
                f"w kolejce na zalogowanie do PBN (zaktualizowanie tokenu)."
            )
            self.retry_after_user_authorised = True
            self.save()
            return SendStatus.RETRY_AFTER_USER_AUTHORISED

        if not isinstance(exc, HttpException):
            capture_exception(sys.exc_info())
        self.dopisz_komunikat(
            f"Błąd przy wycofaniu z PBN ({exc}). Wycofanie zostaje w kolejce "
            f"— ponowię później."
        )
        self.save()
        return SendStatus.RETRY_LATER

    def odstep_ponowienia(self, bazowy):
        """Odstęp (s) przed ponowieniem RETRY_LATER. Wycofanie ponawia się
        bez końca, więc z rosnącym odstępem (do 6 h); wysyłka — stały."""
        if self.operacja != self.Operacja.WYCOFANIE:
            return bazowy
        return min(bazowy * 2 ** max(self.ilosc_prob - 1, 0), 6 * 60 * 60)

    def _zajmij_atomowo(self):
        """Atomowo zajmij wpis do wysyłki (zabezpieczenie przed dwoma workerami).

        ``select_for_update(skip_locked=True)`` blokuje wiersz na czas
        krótkiej transakcji (sama zmiana statusu, NIE długi request HTTP do
        PBN). Gdy inny worker już trzyma wiersz — pomijamy (``skip_locked``),
        zwracając ``False``. To działa niezależnie od backendu cache (w prod
        Redis-owy ``cache.add`` już serializuje po pk, ale na testach cache to
        no-op DummyCache — wtedy to jedyny realny zamek).

        :return: True gdy zajęto wpis, False gdy trzyma go ktoś inny albo
            został w międzyczasie zakończony.
        """
        with transaction.atomic():
            zablokowany = (
                type(self)
                .objects.select_for_update(skip_locked=True)
                .filter(pk=self.pk, wysylke_zakonczono__isnull=True)
                .first()
            )
            if zablokowany is None:
                return False

            zablokowany.wysylke_podjeto = timezone.now()
            if zablokowany.retry_after_user_authorised:
                zablokowany.retry_after_user_authorised = None
            zablokowany.ilosc_prob += 1
            zablokowany.save(
                update_fields=[
                    "wysylke_podjeto",
                    "retry_after_user_authorised",
                    "ilosc_prob",
                ]
            )
        self.refresh_from_db()
        return True

    @staticmethod
    def _wiele_uczelni_w_systemie():
        from bpp.models import Uczelnia

        return Uczelnia.objects.all()[:2].count() > 1

    def send_to_pbn(self):
        """:return: SendStatus

        Cała próba idzie pod SESYJNĄ blokadą doradczą rekordu
        (``klucz_blokady_rekordu``) — dwa workery nie wyślą tego samego
        rekordu naraz. Blokada znika sama, gdy worker padnie (koniec sesji
        bazy).
        """
        self.refresh_from_db()

        if self.wysylke_zakonczono is not None:
            return SendStatus.FINISHED_OKAY

        klucz = klucz_blokady_rekordu(self.content_type_id, self.object_id)
        zablokowano = False
        try:
            with connection.cursor() as cur:
                cur.execute("SELECT pg_try_advisory_lock(%s)", [klucz])
                zablokowano = cur.fetchone()[0]
            if not zablokowano:
                # Inny worker wysyła ten rekord — spróbujemy za chwilę.
                return SendStatus.RETRY_SOON
            return self._send_to_pbn_pod_blokada()
        finally:
            if zablokowano:
                with connection.cursor() as cur:
                    cur.execute("SELECT pg_advisory_unlock(%s)", [klucz])
                    if not cur.fetchone()[0]:
                        logger.error(
                            "pg_advisory_unlock(%s) zwrócił false — blokada "
                            "rekordu kolejki PBN (wpis pk=%s) nie była "
                            "trzymana przez tę sesję",
                            klucz,
                            self.pk,
                        )

    def _stan_rekordu_wyklucza(self):
        """Stan rekordu czytany od nowa pod blokadą, tuż przed wysyłką.

        WYSYŁKA rekordu z kosza i WYCOFANIE rekordu żywego (przywróconego)
        nie mają sensu — wpis kończymy bez rozmowy z PBN. Obsługuje też
        wyścigi masowego kolejkowania i ręczne „wyślij ponownie".
        """
        model = self.content_type.model_class()
        if model is None or not hasattr(model, "deleted_objects"):
            return None
        deleted_at = (
            model._base_manager.filter(pk=self.object_id)
            .values_list("deleted_at", flat=True)
            .first()
        )
        istnieje = model._base_manager.filter(pk=self.object_id).exists()
        if not istnieje:
            return None  # obsłuży check_if_record_still_exists
        if self.operacja == self.Operacja.WYSYLKA and deleted_at is not None:
            self.exclude("Nie wysłano: rekord w koszu. ")
            return SendStatus.WYKLUCZONE
        if self.operacja == self.Operacja.WYCOFANIE and deleted_at is None:
            self.exclude("Nie wycofano: rekord przywrócony z kosza. ")
            return SendStatus.WYKLUCZONE
        return None

    def _send_to_pbn_pod_blokada(self):
        self.refresh_from_db()
        if self.wysylke_zakonczono is not None:
            return SendStatus.FINISHED_OKAY

        status = self._stan_rekordu_wyklucza()
        if status is not None:
            return status

        if not self.check_if_record_still_exists():
            return self.error(
                "Rekord został usunięty nim wysyłka była możliwa.",
                rodzaj=RodzajBledu.TECHNICZNY,
            )

        if self.uczelnia_id is None and self._wiele_uczelni_w_systemie():
            # Wpis sprzed przekazywania uczelni (np. ze scalania autorów,
            # Rollbar #5359). Przy >1 uczelni nie ma jednoznacznego,
            # bezpiecznego sposobu ustalenia docelowego PBN-a (zgadnięcie
            # wysłałoby rekord na profil innej instytucji) — kończymy wpis
            # czytelnym błędem zamiast MultipleObjectsReturned z warstwy niżej.
            logger.error(
                "PBN_Export_Queue pk=%s bez uczelni w instalacji "
                "wielouczelnianej — nie wysyłam",
                self.pk,
            )
            # Jeden zgrupowany, czytelny item zamiast tracebacku.
            capture_message(
                "Wpis kolejki PBN bez uczelni w instalacji wielouczelnianej",
                level="warning",
                extra={"pbn_export_queue_pk": self.pk},
            )
            return self.error(
                "Wpis kolejki nie ma przypisanej uczelni, a w systemie jest "
                "kilka uczelni — nie wiadomo, do którego PBN wysłać rekord. "
                "Zleć wysyłkę ponownie z panelu właściwej uczelni (np. "
                "przyciskiem wysyłki do PBN przy rekordzie).",
                rodzaj=RodzajBledu.TECHNICZNY,
            )

        if not self._zajmij_atomowo():
            # Inny worker zdążył zająć ten wiersz (row lock) albo go zakończył.
            # On dokończy — bieżące zadanie kończymy bez ponawiania.
            return SendStatus.LOCKED_ELSEWHERE

        return self._wyslij_zajety()

    def _wyslij_zajety(self):
        """Właściwa wysyłka/wycofanie wpisu już zajętego przez tego workera."""

        # Rozgałęzienie PO zajęciu wiersza: wycofanie dziedziczy za darmo
        # licznik `ilosc_prob`, znacznik `wysylke_podjeto` i ochronę przed
        # dwoma workerami. Ścieżka WYSYLKA niżej — bez zmian.
        if self.operacja == self.Operacja.WYCOFANIE:
            return self.withdraw_from_pbn()

        from bpp.admin.helpers.pbn_api.cli import sprobuj_wyslac_do_pbn_celery

        try:
            sent_data, notificator = sprobuj_wyslac_do_pbn_celery(
                user=self.zamowil.get_pbn_user(),
                obj=self.rekord_do_wysylki,
                force_upload=True,
                uczelnia=self.uczelnia,
            )
        except Exception as exc:
            zaloguj_polkniety_wyjatek(
                "Błąd podczas wysyłki rekordu do PBN z kolejki eksportu "
                f"(PBN_Export_Queue pk={self.pk})",
                logger=logger,
                do_monitoringu=False,  # zgłoszenie nieobsłużonych w _handle_pbn_exception
            )
            return self._handle_pbn_exception(exc)

        if sent_data is None:
            return self.error(
                "Wystąpił błąd, dane nie zostały wysłane, wyjaśnienie poniżej.\n\n"
                + "\n".join(notificator),
                rodzaj=RodzajBledu.MERYTORYCZNY,
            )

        return self._handle_successful_send(sent_data, notificator)
