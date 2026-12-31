from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext, gettext_lazy

from bpp import const

# Domyślny próg watchdoga sesji (sekundy). Sesja w stanie in-flight
# (FETCHING/CREATING) dłużej niż tyle jest uznawana za martwą — patrz
# ImportSession.is_stalled(). Nadpisywalny ustawieniem IMPORTER_STALL_TIMEOUT.
DEFAULT_STALL_TIMEOUT = 180


#: ``ImportSession.matched_data``: redaktor przeszedł krok 2 „Sprawdź
#: w innych źródłach” (bez tego sesja ``FETCHED`` wraca do kroku 2).
KLUCZ_ZRODLA_SPRAWDZONE = "zrodla_sprawdzone"


class ImportSession(models.Model):
    """Stan sesji importu publikacji."""

    class RodzajRekordu(models.TextChoices):
        """Docelowy model rekordu tworzonego przez ``_create_publication``.

        Trzecia wartość (``PATENT``) rozszerza dawny binarny wybór
        (``jest_wydawnictwem_zwartym``) o ``bpp.Patent`` — model, który NIE
        jest ani ``Wydawnictwo_Ciagle`` ani ``Wydawnictwo_Zwarte`` (brak
        ``typ_kbn``, ``charakter_formalny``/``jezyk`` zahardkodowane).
        Domyślnie ``CIAGLE`` — back-compat: dla sesji, które nigdy nie
        ustawiły tego pola, dispatch nadal idzie po
        ``jest_wydawnictwem_zwartym`` (patrz ``_create_publication``).
        """

        CIAGLE = "ciagle", gettext_lazy("Wydawnictwo ciągłe")
        ZWARTE = "zwarte", gettext_lazy("Wydawnictwo zwarte")
        PATENT = "patent", gettext_lazy("Patent")

    class Status(models.TextChoices):
        FETCHED = "fetched", gettext_lazy("Pobrano dane")
        FETCHING = "fetching", gettext_lazy("Trwa pobieranie")
        CREATING = "creating", gettext_lazy("Trwa tworzenie rekordu")
        IMPORT_FAILED = "import_failed", gettext_lazy("Błąd importu")
        VERIFIED = "verified", gettext_lazy("Zweryfikowano")
        SOURCE_MATCHED = "source_matched", gettext_lazy("Dopasowano źródło")
        AUTHORS_MATCHED = (
            "authors_matched",
            gettext_lazy("Dopasowano autorów"),
        )
        PUNKTACJA = "punktacja", gettext_lazy("Punktacja")
        PBN_CHECK = "pbn_check", gettext_lazy("Sprawdzenie w PBN")
        REVIEW = "review", gettext_lazy("Do przeglądu")
        COMPLETED = "completed", gettext_lazy("Zakończono")
        CANCELLED = "cancelled", gettext_lazy("Anulowano")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="importer_publikacji_sessions",
        verbose_name="utworzył",
    )
    modified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="importer_modified_sessions",
        verbose_name="ostatnio zmodyfikował",
    )
    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="importer_publikacji_sessions",
        verbose_name="uczelnia",
        help_text=(
            "Uczelnia hosta, z którego utworzono sesję (multi-hosted). "
            "Steruje konfiguracją PBN użytą do sprawdzenia/eksportu."
        ),
    )
    provider_name = models.CharField(
        "dostawca danych",
        max_length=50,
    )
    identifier = models.TextField(
        "identyfikator",
    )
    status = models.CharField(
        "status",
        max_length=20,
        choices=Status.choices,
        default=Status.FETCHED,
    )
    raw_data = models.JSONField(
        "dane surowe",
        help_text="Pełna odpowiedź API dostawcy",
    )
    normalized_data = models.JSONField(
        "dane znormalizowane",
        help_text="Dane FetchedPublication jako dict",
    )
    matched_data = models.JSONField(
        "dane dopasowane",
        default=dict,
        blank=True,
        help_text="Wybory użytkownika na poszczególnych etapach",
    )

    charakter_formalny = models.ForeignKey(
        "bpp.Charakter_Formalny",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="charakter formalny",
    )
    typ_kbn = models.ForeignKey(
        "bpp.Typ_KBN",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="typ MNiSW",
    )
    zrodlo = models.ForeignKey(
        "bpp.Zrodlo",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="źródło",
    )
    wydawca = models.ForeignKey(
        "bpp.Wydawca",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="wydawca",
    )
    wydawnictwo_nadrzedne = models.ForeignKey(
        "bpp.Wydawnictwo_Zwarte",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="wydawnictwo nadrzędne",
    )
    wydawnictwo_nadrzedne_w_pbn = models.ForeignKey(
        "pbn_api.Publication",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="wydawnictwo nadrzędne w PBN",
    )
    jezyk = models.ForeignKey(
        "bpp.Jezyk",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="język",
    )
    jest_wydawnictwem_zwartym = models.BooleanField(
        "jest wydawnictwem zwartym",
        default=False,
    )
    rodzaj_rekordu = models.CharField(
        "rodzaj rekordu",
        max_length=10,
        choices=RodzajRekordu.choices,
        default=RodzajRekordu.CIAGLE,
        help_text=(
            "Docelowy model rekordu. Dla wartości innej niż „Patent” "
            "dispatch nadal kieruje się polem „jest wydawnictwem zwartym” "
            "(zgodność wsteczna)."
        ),
    )

    created_record_content_type = models.ForeignKey(
        ContentType,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="typ utworzonego rekordu",
    )
    created_record_id = models.BigIntegerField(
        "ID utworzonego rekordu",
        null=True,
        blank=True,
    )
    created_record = GenericForeignKey(
        "created_record_content_type",
        "created_record_id",
    )

    zgloszenie = models.ForeignKey(
        "zglos_publikacje.Zgloszenie_Publikacji",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sesje_importu",
        verbose_name="Zgłoszenie publikacji",
        help_text=(
            "Zgłoszenie publikacji, które ten import domyka. Ustawiane "
            "jawnie (przycisk „Użyj importera”) albo automatycznie po DOI. "
            "Zadanie Celery dostaje wyłącznie id sesji — bez tego pola nie "
            "miałoby jak ustalić, które zgłoszenie oznaczyć."
        ),
    )
    zgloszenie_odrzucone_przez_operatora = models.BooleanField(
        "Operator odrzucił propozycje zgłoszeń",
        default=False,
        help_text=(
            "Operator kliknął „żadne z nich” na banerze kandydatów — "
            "baner nie pokazuje się już dla tej sesji."
        ),
    )
    # NULL i "" znaczą tu co innego (patrz help_text) — stąd null=True.
    powrot_do_zgloszen = models.CharField(  # noqa: DJ001
        "Powrót do listy zgłoszeń",
        max_length=2000,
        null=True,
        blank=True,
        help_text=(
            "NULL — import nie zaczął się w module zgłoszeń. Pusty ciąg albo "
            "querystring filtrów listy — zaczął się tam (przycisk „Użyj "
            "importera”); ekran końcowy pokazuje wtedy „Wróć do zgłoszeń” "
            "(FD#482). Osobno od pola zgłoszenia: wiązanie po DOI nie znaczy, "
            "że operator był w zgłoszeniach, a „Odepnij” nie zmienia tego, "
            "skąd przyszedł."
        ),
    )

    created = models.DateTimeField("utworzono", auto_now_add=True)
    modified = models.DateTimeField("zmodyfikowano", auto_now=True)

    celery_task_id = models.CharField(
        "Celery task ID",
        max_length=64,
        blank=True,
        default="",
    )

    last_error_message = models.CharField(
        "Ostatni komunikat błędu",
        max_length=255,
        blank=True,
        default="",
    )

    last_error_traceback = models.TextField(
        "Pełny traceback ostatniego błędu",
        blank=True,
        default="",
    )

    last_failed_stage = models.CharField(
        "Etap który padł",
        max_length=16,
        blank=True,
        default="",
        help_text="'fetch' lub 'create'",
    )

    class RodzajBledu(models.TextChoices):
        INNY = "", gettext_lazy("inny")
        POLACZENIE = "polaczenie", gettext_lazy("brak połączenia ze źródłem")
        NIEZNANY = "nieznany", gettext_lazy("źródło nie zna identyfikatora")

    last_error_kind = models.CharField(
        "Rodzaj ostatniego błędu",
        max_length=16,
        blank=True,
        default=RodzajBledu.INNY,
        choices=RodzajBledu.choices,
        help_text="„brak połączenia ze źródłem” — identyfikator jest dobry, "
        "serwer źródła nie odpowiadał; wystarczy spróbować ponownie. "
        "„źródło nie zna identyfikatora” — źródło odpowiedziało, ale takiej "
        "pracy w nim nie ma; to nie awaria importu.",
    )

    class Meta:
        verbose_name = "sesja importu"
        verbose_name_plural = "sesje importu"
        ordering = ["-created"]

    def __str__(self):
        return f"{self.provider_name}: {self.identifier} ({self.get_status_display()})"

    #: Statusy, na które zwykły zapis (``save()``) może zmienić sesję, gdy
    #: w bazie ma już status z klucza. Zakończona sesja zostaje zakończona,
    #: tworzona kończy się sukcesem albo błędem. Ponowne utworzenie pracy
    #: (COMPLETED → CREATING) idzie wyłącznie warunkowym UPDATE-em po
    #: potwierdzeniu redaktora (``CreateView``), nie przez ``save()``.
    _DOZWOLONE_PO_STATUSIE = {
        Status.COMPLETED: frozenset({Status.COMPLETED}),
        Status.CREATING: frozenset(
            {Status.CREATING, Status.COMPLETED, Status.IMPORT_FAILED}
        ),
    }

    def save(self, *args, **kwargs):
        """Zapis, który nie cofa statusu zakończonej ani tworzonej sesji.

        Formularz kroku wczytuje sesję, a zapisuje ją chwilę później. Gdy
        w międzyczasie ruszyło tworzenie pracy (albo już się skończyło),
        pełny ``save()`` nadpisałby status (np. na „Zweryfikowano”) i wyzerował
        wskazanie na utworzoną pracę — a „Utwórz pracę” stałoby otworem.
        Status w bazie sprawdzamy pod blokadą wiersza, w tej samej transakcji
        co zapis, więc sprawdzenie i zapis są atomowe.
        """
        update_fields = kwargs.get("update_fields")
        if (
            self._state.adding
            or self.pk is None
            or (update_fields is not None and "status" not in update_fields)
        ):
            return super().save(*args, **kwargs)

        from django.db import transaction

        with transaction.atomic():
            w_bazie = (
                type(self)
                .objects.select_for_update()
                .filter(pk=self.pk)
                .values_list("status", flat=True)
                .first()
            )
            dozwolone = self._DOZWOLONE_PO_STATUSIE.get(w_bazie)
            if dozwolone is not None and self.status not in dozwolone:
                from .permissions import SesjaZakonczona

                raise SesjaZakonczona(self)
            return super().save(*args, **kwargs)

    @property
    def ukryty_jezyk(self):
        """Język sesji, jeśli jest ukryty na listach wyboru (FD#513)."""
        if self.jezyk_id and not self.jezyk.widoczny:
            return self.jezyk
        return None

    @property
    def kandydaci_zgloszen(self):
        """Zgłoszenia publikacji, które ta sesja importu mogłaby domknąć.

        Wyliczane przy każdym odczycie (nie cache'owane w polu) — DOI jest
        stabilne, a dzięki temu lista nie starzeje się względem stanu bazy.

        Pusty queryset (nigdy ``None``) w dwóch przypadkach, w których i tak
        nie ma czego wybierać, a zbudowanie właściwego zapytania kosztowałoby
        ``Uczelnia.objects.count()`` przy KAŻDYM renderze kroku Verify
        (``kandydaci_dla_sesji`` → ``tylko_jedna_uczelnia``, wywoływane
        natychmiast, nie leniwie):

        * operator odrzucił propozycje („żadne z nich”),
        * sesja ma już wiązanie — baner pokazuje wtedy wersję potwierdzającą
          (gałąź ``session.zgloszenie_id`` w ``_baner_zgloszenia.html``),
          a listy kandydatów nawet nie dotyka.

        Importy lokalne: ``zgloszenia`` importuje modele, więc import na
        poziomie modułu zamknąłby cykl.
        """
        if self.zgloszenie_odrzucone_przez_operatora or self.zgloszenie_id:
            from zglos_publikacje.models import Zgloszenie_Publikacji

            return Zgloszenie_Publikacji.objects.none()

        from .zgloszenia import kandydaci_dla_sesji

        return kandydaci_dla_sesji(self)

    @property
    def tylko_do_odczytu(self) -> bool:
        """Praca już utworzona: kroki kreatora pokazują wtedy tylko podgląd
        tego, co zaimportowano (bez przycisków zmieniających dane)."""
        return self.status == self.Status.COMPLETED

    #: Stan pracy utworzonej przez sesję (``stan_utworzonej_pracy``).
    PRACA_ISTNIEJE = "istnieje"
    PRACA_W_KOSZU = "kosz"
    PRACA_NIE_ISTNIEJE = "brak"

    def stan_utworzonej_pracy(self):
        """``(rekord, stan)`` pracy utworzonej przez tę sesję.

        ``stan``: ``PRACA_ISTNIEJE``, ``PRACA_W_KOSZU`` (rekord jest w koszu
        — ``rekord`` to wtedy ten rekord), ``PRACA_NIE_ISTNIEJE`` (usunięty
        na dobre albo model zniknął; ``rekord`` to ``None``) albo ``None``,
        gdy sesja nie utworzyła jeszcze pracy."""
        if not self.created_record_id or self.created_record_content_type is None:
            return None, None
        from bpp.models.soft_delete import manager_z_koszem

        model = self.created_record_content_type.model_class()
        if model is None:
            return None, self.PRACA_NIE_ISTNIEJE
        rekord = manager_z_koszem(model).filter(pk=self.created_record_id).first()
        if rekord is None:
            return None, self.PRACA_NIE_ISTNIEJE
        if getattr(rekord, "deleted_at", None) is not None:
            return rekord, self.PRACA_W_KOSZU
        return rekord, self.PRACA_ISTNIEJE

    def nazwa_kroku_do_kontynuacji(self):
        """Nazwa adresu (``importer_publikacji:<nazwa>``) kroku, od którego
        sesja ma być kontynuowana, albo ``None`` (np. sesja anulowana)."""
        status_url_map = {
            # Krok 2 „Sprawdź w innych źródłach”, potem weryfikacja.
            self.Status.FETCHED: (
                "verify"
                if (self.matched_data or {}).get(KLUCZ_ZRODLA_SPRAWDZONE)
                else "zrodla"
            ),
            self.Status.FETCHING: "task-status",
            self.Status.CREATING: "task-status",
            self.Status.IMPORT_FAILED: "task-status",
            self.Status.VERIFIED: "source",
            self.Status.SOURCE_MATCHED: "authors",
            self.Status.AUTHORS_MATCHED: "punktacja",
            # Odpowiednik w PBN wybiera się w kroku 2 — po punktacji przegląd.
            self.Status.PUNKTACJA: "review",
            # Status starego kroku „Sprawdź w PBN” (sesje sprzed zmiany).
            self.Status.PBN_CHECK: "review",
            self.Status.REVIEW: "review",
            self.Status.COMPLETED: "done",
        }
        # Patent pomija kroki Source i PBN — wznowienie z listy/paczki nie może
        # kierować w te kroki (SourceView.post skorumpowałby sesję patentową).
        if self.rodzaj_rekordu == self.RodzajRekordu.PATENT:
            status_url_map[self.Status.FETCHED] = "verify"
            status_url_map[self.Status.VERIFIED] = "authors"
            status_url_map[self.Status.PUNKTACJA] = "review"
        return status_url_map.get(self.status)

    def get_continue_url(self):
        from django.urls import reverse

        name = self.nazwa_kroku_do_kontynuacji()
        if name is None:
            return None
        return reverse(
            f"importer_publikacji:{name}",
            kwargs={"session_id": self.pk},
        )

    @property
    def nie_znaleziono_w_zrodle(self) -> bool:
        """Źródło odpowiedziało, ale nie zna identyfikatora. Sesja ma wtedy
        status ``IMPORT_FAILED`` (da się ją ponowić i poprawić numer), ale
        to nie awaria — nie pokazujemy jej na czerwono jako błędu importu."""
        return (
            self.status == self.Status.IMPORT_FAILED
            and self.last_failed_stage == "fetch"
            and self.last_error_kind == self.RodzajBledu.NIEZNANY
        )

    @property
    def etykieta_statusu(self) -> str:
        """Status sesji do pokazania redaktorowi (lista sesji)."""
        if self.nie_znaleziono_w_zrodle:
            return gettext("Nie znaleziono w źródle")
        return self.get_status_display()

    @property
    def status_badge_class(self) -> str:
        """Klasa koloru Foundation dla etykiety statusu na liście sesji.

        Semantyka kolorów (żeby operator nie brał stanów w toku za sukces):
        - ``success`` (zielony) — TYLKO ``COMPLETED`` („Zakończono"),
        - ``alert`` (czerwony) — ``IMPORT_FAILED`` (błąd, wymaga akcji),
          poza „źródło nie zna identyfikatora” (szary — to nie awaria),
        - ``warning`` (pomarańcz) — aktywne przetwarzanie (FETCHING/CREATING),
        - ``secondary`` (szary) — pozostałe stany w toku (dane pobrane, ale
          wizard niedokończony: czeka na operatora).
        """
        if self.status == self.Status.COMPLETED:
            return "success"
        if self.nie_znaleziono_w_zrodle:
            return "secondary"
        if self.status == self.Status.IMPORT_FAILED:
            return "alert"
        if self.status in (self.Status.FETCHING, self.Status.CREATING):
            return "warning"
        return "secondary"

    # Statusy "w locie": task Celery jeszcze pracuje (albo powinien). Tylko
    # dla nich watchdog może orzec zawieszenie — stan terminalny nigdy nie
    # jest "zawieszony".
    _INFLIGHT_STATUSES = (Status.FETCHING, Status.CREATING)

    def is_stalled(self, *, now=None):
        """Czy sesja tkwi w stanie in-flight (FETCHING/CREATING) dłużej niż
        próg watchdoga.

        Rozwiązuje realny defekt: gdy worker Celery zginie (SIGABRT/OOM/
        deploy) albo task nigdy nie zostanie podniesiony, blok ``except`` w
        ``fetch_session_task``/``create_publication_task`` się NIE wykona,
        więc ``status`` zostaje na zawsze w FETCHING/CREATING, a frontend
        (HTMX ``every 3s``) w kółko pokazuje "Pobieram dane od dostawcy...".
        Taki task nie rzuca łapalnego wyjątku i nie trafia do Rollbara.

        Próg liczony od ``modified`` — każdy zapis postępu odsuwa go, więc
        legalnie długi (ale żywy) import nie jest fałszywie ubijany.

        Args:
            now: bieżący czas (wstrzykiwalny w testach). Domyślnie
                ``timezone.now()``.
        """
        if self.status not in self._INFLIGHT_STATUSES:
            return False
        timeout = getattr(settings, "IMPORTER_STALL_TIMEOUT", DEFAULT_STALL_TIMEOUT)
        now = now or timezone.now()
        return (now - self.modified).total_seconds() > timeout

    @classmethod
    def stalled_q(cls, *, now=None):
        """Warunek ``Q`` odpowiadający :meth:`is_stalled` — do filtrowania
        listy sesji po pseudo-statusie „utknięte” (FD#615)."""
        from datetime import timedelta

        timeout = getattr(settings, "IMPORTER_STALL_TIMEOUT", DEFAULT_STALL_TIMEOUT)
        now = now or timezone.now()
        return models.Q(
            status__in=cls._INFLIGHT_STATUSES,
            modified__lt=now - timedelta(seconds=timeout),
        )

    @property
    def created_record_admin_url(self):
        """Adres edycji rekordu wynikowego w module redagowania albo ``None``.

        Liczony z typu zawartości (bez pobierania samego rekordu), więc na
        liście sesji wystarczy ``select_related`` na typie."""
        if not self.created_record_id or self.created_record_content_type is None:
            return None
        from django.urls import NoReverseMatch, reverse

        ct = self.created_record_content_type
        try:
            return reverse(
                f"admin:{ct.app_label}_{ct.model}_change",
                args=[self.created_record_id],
            )
        except NoReverseMatch:
            return None  # model bez admina — zostaje sam link „Pokaż”

    def mark_stalled(self):
        """Przełącz zawieszoną sesję na IMPORT_FAILED z user-safe komunikatem.

        Ustawia ``last_failed_stage`` zgodnie z etapem in-flight (fetch/create),
        żeby istniejący ``ImportTaskRetryView`` ponowił WŁAŚCIWY task. Czyści
        ``celery_task_id`` — tak samo jak wszystkie terminalne ścieżki tasków.
        """
        stage = "fetch" if self.status == self.Status.FETCHING else "create"
        self.status = self.Status.IMPORT_FAILED
        self.last_failed_stage = stage
        self.last_error_message = (
            "Problem: operacja trwała zbyt długo lub została przerwana. "
            "Spróbuj ponownie."
        )
        self.last_error_traceback = ""
        self.last_error_kind = self.RodzajBledu.INNY
        self.celery_task_id = ""
        self.save()


class ImportedAuthor(models.Model):
    """Stan dopasowania autora w sesji importu."""

    class MatchStatus(models.TextChoices):
        AUTO_EXACT = "auto_exact", gettext_lazy("Automatyczne dokładne")
        AUTO_LOOSE = "auto_loose", gettext_lazy("Automatyczne luźne")
        MANUAL = "manual", gettext_lazy("Ręczne")
        UNMATCHED = "unmatched", gettext_lazy("Niedopasowany")

    class DyscyplinaSource(models.TextChoices):
        AUTO_JEDYNA = (
            "auto_jedyna",
            gettext_lazy("Jedyna dyscyplina autora"),
        )
        ZGLOSZENIE = (
            "zgloszenie",
            gettext_lazy("Z aplikacji zgłoszeń publikacji"),
        )
        # FD#512: dyscyplina z oświadczenia autora w profilu instytucji w PBN.
        PBN_PROFIL = (
            "pbn_profil",
            gettext_lazy("Z oświadczenia w profilu instytucji w PBN"),
        )
        MANUAL = "manual", gettext_lazy("Wybór użytkownika")

    session = models.ForeignKey(
        ImportSession,
        on_delete=models.CASCADE,
        related_name="authors",
        verbose_name="sesja",
        # Auto-indeks FK redundantny: pokrywa go unique_together
        # [session, order] (session jest kolumną wiodącą).
        db_index=False,
    )
    order = models.PositiveIntegerField("kolejność")

    family_name = models.CharField("nazwisko", max_length=255, blank=True, default="")
    given_name = models.CharField("imiona", max_length=255, blank=True, default="")
    orcid = models.CharField("ORCID", max_length=50, blank=True, default="")
    # Identyfikator osoby w PBN podany przez dostawcę (dziś tylko import
    # z PBN) — najmocniejszy klucz dopasowania i źródło ``Autor.pbn_uid``
    # dla nowo tworzonego autora (FD#510).
    pbn_uid = models.CharField(
        "identyfikator osoby w PBN", max_length=32, blank=True, default=""
    )
    # Dlaczego autor utworzony w tej sesji nie dostał odpowiednika w PBN
    # (np. „pasuje kilka osób”) — pokazywane w kroku „Autorzy”.
    pbn_uwagi = models.CharField(
        "uwagi o odpowiedniku w PBN", max_length=512, blank=True, default=""
    )
    # Skąd przyszły wartości dociągnięte z drugiego źródła (FD#512):
    # ``{"pbn_uid": <id pracy w PBN>, "orcid": <id pracy w PBN albo
    # "CrossRef">, "dyscyplina": <id pracy w PBN>}``. Gdy redaktor zmieni
    # lub usunie odpowiednik pracy w PBN, wartości pochodzące z poprzedniej
    # pracy są wycofywane — inaczej zostałyby w rekordzie dane z pracy,
    # którą redaktor odrzucił.
    pochodzenie = models.JSONField(
        "pochodzenie wartości z innych źródeł", default=dict, blank=True
    )
    # Pełen zapis "tak jak ma figurować w publikacji" — domyślnie
    # tworzony z family_name+given_name dostawcy, ale edytowalny w UI
    # (autor mógł podpisać się inaczej, np. panieńskim). Przy tworzeniu
    # rekordu publikacji trafia do ``Wydawnictwo_*_Autor.zapisany_jako``.
    zapisany_jako = models.CharField(
        "zapisane nazwisko", max_length=512, blank=True, default=""
    )

    match_status = models.CharField(
        "status dopasowania",
        max_length=20,
        choices=MatchStatus.choices,
        default=MatchStatus.UNMATCHED,
    )
    matched_autor = models.ForeignKey(
        "bpp.Autor",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="dopasowany autor",
    )
    matched_jednostka = models.ForeignKey(
        "bpp.Jednostka",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="jednostka",
    )
    matched_dyscyplina = models.ForeignKey(
        "bpp.Dyscyplina_Naukowa",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="dyscyplina",
    )
    typ_ogolny = models.SmallIntegerField(
        "typ autora",
        choices=[
            (const.TO_AUTOR, gettext_lazy("autor")),
            (const.TO_REDAKTOR, gettext_lazy("redaktor")),
        ],
        default=const.TO_AUTOR,
    )
    dyscyplina_source = models.CharField(
        "źródło dyscypliny",
        max_length=20,
        choices=DyscyplinaSource.choices,
        default="",
        blank=True,
    )

    class Meta:
        verbose_name = "importowany autor"
        verbose_name_plural = "importowani autorzy"
        ordering = ["order"]
        unique_together = [("session", "order")]

    def __str__(self):
        return f"{self.family_name} {self.given_name}"

    @property
    def display_name(self):
        parts = [self.family_name, self.given_name]
        return " ".join(p for p in parts if p)


# Mapowanie technicznej etykiety strategii dopasowania na user-friendly
# tekst pokazywany w UI. Trzymane w models.py, nie w autor.py, żeby
# template-y (które importują tylko model) nie musiały sięgać do
# import_common.core.
POWOD_DISPLAY = {
    "iexact": gettext_lazy("dokładne"),
    "iexact_pierwsze_imie": gettext_lazy("pierwsze imię"),
    "polish_english": gettext_lazy("wariant PL/EN"),
    "orcid": gettext_lazy("ten sam ORCID"),
}


class ImportedAuthor_Candidate(models.Model):
    """Kandydat na dopasowanie dla ``ImportedAuthor`` zwrócony przez
    ``znajdz_kandydatow_autora``.

    Materializuje listę z metadanymi (pewność, powód strategii, liczba
    publikacji) żeby UI wizardu mógł wyświetlić użytkownikowi pełny
    kontekst — który autor ma więcej publikacji, ORCID, jaką strategią
    został znaleziony.
    """

    imported_author = models.ForeignKey(
        ImportedAuthor,
        on_delete=models.CASCADE,
        related_name="candidates",
        verbose_name="importowany autor",
    )
    autor = models.ForeignKey(
        "bpp.Autor",
        on_delete=models.CASCADE,
        verbose_name="autor BPP",
    )
    pewnosc = models.FloatField("pewność")
    powod = models.CharField("powód dopasowania", max_length=32)
    publikacji_count = models.PositiveIntegerField("liczba publikacji", default=0)

    class Meta:
        verbose_name = "kandydat na autora"
        verbose_name_plural = "kandydaci na autora"
        ordering = ["-pewnosc", "-publikacji_count"]
        unique_together = [("imported_author", "autor")]

    def __str__(self):
        return f"{self.autor} ({self.pewnosc_procent}% / {self.powod_display})"

    @property
    def pewnosc_procent(self) -> int:
        return int(round(self.pewnosc * 100))

    @property
    def powod_display(self) -> str:
        return POWOD_DISPLAY.get(self.powod, self.powod)


class EntryStatus(models.TextChoices):
    PENDING = "pending", gettext_lazy("Oczekuje")
    IN_PROGRESS = "in_progress", gettext_lazy("W toku")
    IMPORTED = "imported", gettext_lazy("Zaimportowano")
    FAILED = "failed", gettext_lazy("Błąd")
    SKIPPED = "skipped", gettext_lazy("Pominięty")
    MALFORMED = "malformed", gettext_lazy("Uszkodzony")


class MultipleWorksImport(models.Model):
    """Paczka wielu prac wklejonych naraz (stager) — np. wielo-wpisowy BibTeX.

    Trzyma surowy wsad i N dzieci (``entries``); pojedyncza ``ImportSession``
    powstaje leniwie dopiero na żądanie importu konkretnego wpisu.
    """

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="importer_publikacji_batches",
        verbose_name="utworzył",
    )
    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="importer_publikacji_batches",
        verbose_name="uczelnia",
        help_text=(
            "Uczelnia hosta, z którego utworzono paczkę (multi-hosted). "
            "Steruje izolacją widoczności paczki i jej wpisów."
        ),
    )
    provider_name = models.CharField("dostawca danych", max_length=50)
    raw_input = models.TextField("surowy wsad")
    created = models.DateTimeField("utworzono", auto_now_add=True)
    modified = models.DateTimeField("zmodyfikowano", auto_now=True)

    class Meta:
        verbose_name = "import wielu prac"
        verbose_name_plural = "importy wielu prac"
        ordering = ["-created"]

    def __str__(self):
        return f"{self.provider_name}: paczka #{self.pk}"

    @property
    def jest_lista_doi(self) -> bool:
        """Paczka z ekranu „Import wielu DOI” (FD#483): wpisy to numery DOI,
        a dane pobiera zadanie w tle. Paczki BibTeX mają dostawcę „BibTeX”
        i import każdego wpisu startuje ręcznie."""
        return self.provider_name == "CrossRef"

    @property
    def progress(self) -> dict:
        entries = list(self.entries.select_related("session"))
        imported = sum(1 for e in entries if e.status == EntryStatus.IMPORTED)
        skipped = sum(1 for e in entries if e.status == EntryStatus.SKIPPED)
        total = len(entries)
        done = all(
            e.status in (EntryStatus.IMPORTED, EntryStatus.SKIPPED) for e in entries
        )
        return {
            "imported": imported,
            "skipped": skipped,
            "total": total,
            "done": done if total else False,
        }


class MultipleWorksImportEntry(models.Model):
    """Pojedynczy wpis paczki. Status jest WYLICZANY z ``session`` +
    ``skipped`` + ``parse_error`` — nie przechowujemy go, żeby nie rozjeżdżał
    się z ``ImportSession.status``."""

    parent = models.ForeignKey(
        MultipleWorksImport,
        on_delete=models.CASCADE,
        related_name="entries",
        verbose_name="paczka",
    )
    order = models.PositiveIntegerField("kolejność", default=0)
    # Dla paczek z listy DOI (FD#483) pole trzyma numer DOI — to po prostu
    # identyfikator przekazywany dostawcy przy tworzeniu sesji importu.
    raw_bibtex = models.TextField("pojedynczy wpis BibTeX")
    title = models.TextField("tytuł (podgląd)", blank=True, default="")
    parse_error = models.TextField("błąd parsowania", blank=True, default="")
    skipped = models.BooleanField("pominięty", default=False)
    session = models.OneToOneField(
        ImportSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="batch_entry",
        verbose_name="sesja importu",
    )
    sprawdzenie = models.JSONField(
        "wynik sprawdzenia w BPP i PBN",
        default=dict,
        blank=True,
        help_text=(
            "Wypełniane przy imporcie wielu DOI: rekordy BPP wyglądające na "
            "tę samą pracę (klucz „bpp”) i wynik zapytania PBN o DOI "
            "(klucz „pbn”). Stan z chwili pobrania danych."
        ),
    )

    class Meta:
        verbose_name = "wpis paczki"
        verbose_name_plural = "wpisy paczki"
        ordering = ["order"]

    def __str__(self):
        return f"#{self.order}: {self.title or '(bez tytułu)'}"

    @property
    def status(self) -> str:
        session = self.session
        if session is not None and session.status == ImportSession.Status.COMPLETED:
            return EntryStatus.IMPORTED
        if self.skipped:
            return EntryStatus.SKIPPED
        if self.parse_error:
            return EntryStatus.MALFORMED
        if session is None:
            return EntryStatus.PENDING
        if session.status == ImportSession.Status.IMPORT_FAILED or session.is_stalled():
            return EntryStatus.FAILED
        if session.status == ImportSession.Status.CANCELLED:
            return EntryStatus.PENDING
        return EntryStatus.IN_PROGRESS

    @property
    def status_label(self) -> str:
        return EntryStatus(self.status).label
