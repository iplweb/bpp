"""Główny model operacji importu pracowników.

Modele wierszy i decyzji mają klucze obce do ``ImportPracownikow``, więc ich
moduły importują ten; w drugą stronę importujemy je lokalnie, w metodach.
"""

import os

from django.db import models, transaction
from django.db.models import Count, Q
from django.db.models.expressions import RawSQL
from django.urls import reverse
from django.utils import timezone
from liveops.models import LiveOperation

from bpp.models import Autor_Jednostka, Jednostka
from import_pracownikow.pewnosc import (
    STATUS_BRAK,
    STATUS_RECZNY,
    STATUS_TWARDY,
    STATUS_WIELU,
    STATUS_ZGADYWANIE,
)


class ImportPracownikow(LiveOperation):
    STAN_UTWORZONY = "utworzony"
    STAN_ZMAPOWANY = "zmapowany"
    STAN_PRZEANALIZOWANY = "przeanalizowany"
    STAN_ZATWIERDZONY = "zatwierdzony"
    # Struktura (jednostki [+ tytuły]) zapisana, osoby JESZCZE nie — faza osób
    # (Krok 2). Wymuszamy „najpierw struktura, potem osoby": w podglądzie
    # (przeanalizowany) import osób jest zablokowany i szczegóły autorów ukryte,
    # dopóki jednostki nie zostaną rozstrzygnięte i zapisane (Krok 1).
    STAN_STRUKTURA_ZINTEGROWANA = "struktura_zintegrowana"
    STAN_ZINTEGROWANY = "zintegrowany"
    STAN_PORZUCONY = "porzucony"
    STAN_CHOICES = [
        (STAN_UTWORZONY, "utworzony"),
        (STAN_ZMAPOWANY, "zmapowany (kolumny określone)"),
        (STAN_PRZEANALIZOWANY, "przeanalizowany (dry-run gotowy)"),
        (STAN_ZATWIERDZONY, "zatwierdzony do zapisu"),
        (STAN_STRUKTURA_ZINTEGROWANA, "struktura zapisana (osoby czekają)"),
        (STAN_ZINTEGROWANY, "zintegrowany"),
        (STAN_PORZUCONY, "porzucony"),
    ]

    # Zakres integracji (co „Zapisz do bazy" faktycznie tworzy):
    # - PELNY: struktura + osoby (domyślne, pełny import),
    # - JEDNOSTKI: same jednostki (bez tytułów i bez osób),
    # - STRUKTURA: jednostki + tytuły (bez osób).
    ZAKRES_PELNY = "pelny"
    ZAKRES_JEDNOSTKI = "jednostki"
    ZAKRES_STRUKTURA = "struktura"
    ZAKRES_CHOICES = [
        (ZAKRES_PELNY, "pełny import (struktura + osoby)"),
        (ZAKRES_JEDNOSTKI, "tylko jednostki"),
        (ZAKRES_STRUKTURA, "jednostki + tytuły + stopnie + stanowiska (bez osób)"),
    ]

    plik_xls = models.FileField(upload_to="protected/import_pracownikow/")
    plik_po_imporcie = models.FileField(
        upload_to="protected/import_pracownikow/",
        null=True,
        blank=True,
        help_text="Zamrożony, skorygowany plik „po imporcie” wygenerowany przy "
        "finalizacji — trwały rekord tego, co trafiło do BPP (niezależny od "
        "późniejszych edycji). Housekeeping go NIE kasuje.",
    )
    stan = models.CharField(max_length=32, choices=STAN_CHOICES, default=STAN_UTWORZONY)
    mapowanie_kolumn = models.JSONField(default=dict, blank=True)
    tworz_brakujace_jednostki = models.BooleanField(
        "Twórz brakujące jednostki",
        default=True,
        help_text="Gdy zaznaczone, jednostki nieobecne w bazie (i bez bliskiego "
        "dopasowania) trafiają na ekran weryfikacji do utworzenia. Gdy "
        "odznaczone — wiersze bez dopasowanej jednostki są pomijane.",
    )
    tworz_brakujace_tytuly = models.BooleanField(
        "Twórz brakujące tytuły",
        default=True,
        help_text="Gdy zaznaczone, tytuły nieobecne w bazie (i bez bliskiego "
        "dopasowania) trafiają na ekran weryfikacji do utworzenia. Gdy "
        "odznaczone — wiersze z niedopasowanym tytułem zostają bez tytułu.",
    )
    tworz_brakujace_stopnie = models.BooleanField(
        "Twórz brakujące stopnie służbowe",
        default=True,
        help_text="Gdy zaznaczone, stopnie służbowe nieobecne w bazie (i bez "
        "bliskiego dopasowania) trafiają na ekran weryfikacji do utworzenia. "
        "Gdy odznaczone — wiersze z niedopasowanym stopniem zostają bez stopnia.",
    )
    tworz_brakujace_stanowiska = models.BooleanField(
        "Twórz brakujące stanowiska dydaktyczne",
        default=True,
        help_text="Gdy zaznaczone, stanowiska dydaktyczne nieobecne w bazie (i "
        "bez bliskiego dopasowania) trafiają na ekran weryfikacji do utworzenia. "
        "Gdy odznaczone — wiersze z niedopasowanym stanowiskiem zostają bez "
        "stanowiska.",
    )
    data_zmian_personalnych = models.DateField(
        "Data zmian personalnych",
        null=True,
        blank=True,
        help_text="Data, na którą obowiązuje ten wykaz zmian personalnych. "
        "Zostanie użyta jako data początku pracy przy DOPISYWANIU autora do "
        "jednostki (nowe powiązanie), gdy wiersz w pliku nie podaje własnej "
        "daty zatrudnienia. Nie nadpisuje dat z pliku ani dat istniejących "
        "powiązań.",
    )
    przepnij_wszystkie_prace = models.BooleanField(
        "Zaznacz wszystkie prace do przepięcia na nowe jednostki",
        default=False,
        # HTML (crispy renderuje help_text przez |safe) — świadomie łamiemy tekst
        # na linie <br> i podbijamy CAPS-ami <strong>, bo to opcja groźna na
        # dojrzałej bazie. Ten sam string dosłownie w migracji 0021 (inaczej
        # makemigrations wygeneruje AlterField).
        help_text="Gdy zaznaczone, <strong>WSZYSTKIE prace autorów</strong> "
        "zostaną domyślnie oznaczone do przepięcia na jednostki z pliku.<br>"
        "<strong>ZAZNACZ</strong> przy imporcie struktury autorów do "
        "<strong>ŚWIEŻEJ</strong> bazy (np. tuż po imporcie do PBN).<br>"
        "Na <strong>DOJRZAŁEJ</strong> bazie produkcyjnej <strong>NA PEWNO "
        "zostaw ODZNACZONE</strong> — przepięłoby to historyczne afiliacje.<br>"
        "Można korygować per wiersz przed zapisem osób.",
    )
    nadpisuj_daty_zatrudnienia = models.BooleanField(
        "Nadpisuj daty zatrudnienia (od/do) wartościami z pliku",
        default=False,
        # HTML w help_text (crispy renderuje przez |safe) — wzorzec jak w
        # przepnij_wszystkie_prace. Ten sam string dosłownie w migracji 0028.
        help_text="Gdy zaznaczone, daty rozpoczęcia i zakończenia pracy "
        "<strong>ISTNIEJĄCYCH</strong> okresów zatrudnienia zostaną "
        "<strong>NADPISANE</strong> wartościami z pliku — tam, gdzie plik "
        "niesie datę różną od bazy.<br>"
        "Użyj do KOREKTY dat (np. po wcześniejszym imporcie pliku bez "
        "dat, który ostemplował wszystkich datą importu).<br>"
        "Puste komórki pliku niczego nie kasują. Dotyczy wyłącznie osób "
        "obecnych w pliku.",
    )
    zakres_integracji = models.CharField(
        "Zakres integracji",
        max_length=20,
        choices=ZAKRES_CHOICES,
        default=ZAKRES_PELNY,
        help_text="Co „Zapisz do bazy” faktycznie tworzy: pełny import "
        "(struktura + osoby), same jednostki, albo jednostki + tytuły + stopnie "
        "+ stanowiska (bez osób). Ustawiane przez przycisk zatwierdzenia na "
        "hubie.",
    )
    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="uczelnia",
        help_text="Uczelnia, do której należy ten import — ustalana z requestu "
        "(host → Site → Uczelnia) w chwili utworzenia importu. Integracja biegnie "
        "w tle (bez requestu), więc uczelnię trzeba złapać w widoku i tu utrwalić. "
        "W instalacji multi-hosted (>1 uczelnia) to JEDYNE wiarygodne źródło "
        "uczelni do tworzenia jednostek — bez tego "
        "``get_single_uczelnia_or_none()`` zwróciłoby ``None`` i nowe jednostki "
        "nie powstałyby. ``NULL`` dla starych importów i instalacji "
        "single-tenant (fallback: jedyna uczelnia w systemie).",
    )

    stages = ["Wczytywanie", "Integracja"]

    @property
    def nazwa_pliku(self):
        """Sama nazwa pliku do pokazania użytkownikowi — bez wewnętrznej
        ścieżki w storage (``protected/import_pracownikow/…``)."""
        return os.path.basename(self.plik_xls.name or "")

    @property
    def faza_struktury(self):
        """Krok 1: podgląd po analizie — rozstrzygamy jednostki (i tytuły) oraz
        zapisujemy strukturę. Import osób i szczegóły autorów są tu ZABLOKOWANE."""
        return self.stan == self.STAN_PRZEANALIZOWANY

    @property
    def faza_osob(self):
        """Krok 2: struktura zapisana — dopiero teraz odsłaniamy i pozwalamy
        edytować dopasowania autorów, przepięcia i odpięcia oraz zaimportować
        osoby (pełny commit)."""
        return self.stan == self.STAN_STRUKTURA_ZINTEGROWANA

    @property
    def edytowalny_podglad(self):
        """Stany, w których wolno EDYTOWAĆ decyzje o osobach (dopasowanie autora,
        przepięcie, odpięcie) — podgląd (Krok 1) oraz faza osób (Krok 2). W
        podglądzie edycja jest technicznie dozwolona, ale hub jej nie odsłania
        (najpierw struktura); pełną kontrolę operator dostaje w fazie osób."""
        return self.stan in (
            self.STAN_PRZEANALIZOWANY,
            self.STAN_STRUKTURA_ZINTEGROWANA,
        )

    def get_success_url(self):
        """URL, na który ``liveops.js`` przenosi po zakończonym runie
        (FINISHED_OK). ``progress.py`` woła to w ``transaction.on_commit``, więc
        ``self.stan`` jest już finalny (analyze/integrate ustawiają go na tej
        samej instancji ``self``).

        Auto-przejście: po analizie (dry-run) → hub „szczegóły importu"
        (Krok 1); po zapisaniu struktury (``struktura_zintegrowana``) → hub
        (Krok 2, import osób) z query-paramem ``?zapisano=struktura``, który
        na fresh-GET wyzwala jednorazowy flash (``messages`` nie działa z
        celery ``on_commit``, więc komunikat ustawia dopiero widok huba).
        Po PEŁNEJ integracji osób (``zintegrowany``) zwracamy ``None`` —
        zostajemy na panelu wyniku liveops z podsumowaniem
        (zintegrowano/utworzono/pominięto) i linkiem do logu zmian. Zastępuje
        martwy inline-``<script>`` z ``import_pracownikow_result.html``, który
        nigdy się nie wykonywał: liveops wstrzykuje wynik przez
        ``DOMParser``+``replaceWith``, a tak wstawiony ``<script>`` przeglądarka
        oznacza „already started"."""
        if self.stan == self.STAN_PRZEANALIZOWANY:
            return reverse("import_pracownikow:przeglad", kwargs={"pk": self.pk})
        if self.stan == self.STAN_STRUKTURA_ZINTEGROWANA:
            return (
                reverse("import_pracownikow:przeglad", kwargs={"pk": self.pk})
                + "?zapisano=struktura"
            )
        return None

    def run(self, p):
        # liveops.runner._handle_error zapisuje traceback WYŁĄCZNIE do bazy (pole
        # `traceback`) — bez śladu na konsoli workera i bez zgłoszenia do
        # rollbara. Owijamy właściwy przebieg, żeby błąd był WIDOCZNY: surowy
        # traceback na stderr (konsola celery/run-site) + monitoring błędów (konwencja
        # bg-tasków w projekcie), po czym re-raise — liveops i tak zapisze
        # traceback do bazy i pokaże błąd w UI/adminie.
        try:
            self._wykonaj(p)
        except Exception:
            import sys
            import traceback as _traceback

            from bpp.zglaszanie_bledow import capture_exception

            _traceback.print_exc()
            capture_exception(sys.exc_info())
            raise

    def _wykonaj(self, p):
        if self.stan == self.STAN_ZMAPOWANY:
            from import_pracownikow.pipeline.analyze import analizuj

            # Etap „Wczytywanie" (analiza/dry-run). `p.stage()` ustawia
            # stage_states[name]=active→done, dzięki czemu klocki etapów w
            # liveops podświetlają się na żywo (bez tego zostają „pending").
            with p.stage("Wczytywanie"):
                analizuj(self, p)
        elif self.stan == self.STAN_ZATWIERDZONY:
            from bpp.wersjonowanie import jako_uzytkownik
            from import_pracownikow.pipeline.integrate import integruj

            # Etap „Integracja" (zapis do bazy). Utworzone rekordy mają
            # w historii (admin „Historia") właściciela importu.
            with p.stage("Integracja"), jako_uzytkownik(self.owner):
                integruj(self, p)
        else:
            p.log(f"run() w nieoczekiwanym stanie: {self.stan!r} — pomijam")

    def on_restart(self):
        # kasujemy wiersze przy (ponownej) analizie: świeży upload czeka w
        # utworzony (bez wierszy), ponowna analiza cofa do zmapowany.
        if self.stan in (self.STAN_UTWORZONY, self.STAN_ZMAPOWANY):
            self.importpracownikowrow_set.all().delete()
            # Odpięcia (§9) materializuje faza analizy — przy cofnięciu do
            # zmapowany kasujemy je razem z wierszami, żeby ponowna analiza
            # nie zduplikowała zbioru.
            self.odpiecia.all().delete()
            # Po strukturalnym imporcie (zakres jednostki / struktura) ponowna
            # analiza wraca do pełnego zakresu — inaczej kolejne „Zapisz do
            # bazy" po re-analizie po cichu pominęłoby osoby. Zapisujemy
            # od razu (własny update_fields), bo wołający — RestartView oraz
            # MapowanieView — składają save z listą pól nieobejmującą tego pola.
            if self.zakres_integracji != self.ZAKRES_PELNY:
                self.zakres_integracji = self.ZAKRES_PELNY
                self.save(update_fields=["zakres_integracji"])

    # Pola operacji liveops zerowane przed (po)ponownym enqueue. Zwierciadło
    # ``RestartView.post`` (liveops inline'uje ten reset, nie wystawia go jako
    # metody) — jedyne miejsce w naszym kodzie, gdzie ta lista żyje, więc
    # ``MapowanieView`` (FormView, nie może dziedziczyć po RestartView) nie
    # trzyma własnej kopii i nie zdryfuje.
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

    def reset_liveops_state(self):
        """Zeruje pola stanu operacji liveops (jak ``RestartView.post``), tak
        by kolejny ``enqueue()`` wystartował z czystym przebiegiem — inaczej
        ``cancel_requested=True`` po anulowanym runie natychmiast ubiłby nowy.
        NIE zapisuje (caller składa ``update_fields``) i NIE woła ``enqueue``.
        Zwraca listę ustawionych pól — do doklejenia w ``save(update_fields=)``."""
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
        return list(self._POLA_LIVEOPS_RESET)

    def waliduj_liczbe_arkuszy(self):
        """Egzekwuje „jeden arkusz = jeden import": otwiera plik i podnosi
        ``BadNoOfSheetsException``, gdy ma > 1 arkusz z danymi. Dla widoków
        ruszających analizę z pominięciem ekranu mapowania (RestartAnalizaView) —
        ``naglowki_i_probka`` robi tę samą kontrolę na ścieżce mapowania."""
        from import_common.sources import otworz_zrodlo
        from import_pracownikow.mapping import (
            MIN_POINTS,
            TRY_NAMES,
            sprawdz_pojedynczy_arkusz,
        )

        zrodlo = otworz_zrodlo(
            self.plik_xls.path, try_names=TRY_NAMES, min_points=MIN_POINTS
        )
        sprawdz_pojedynczy_arkusz(zrodlo)

    def naglowki_i_probka(self, limit=10):
        """Synchronicznie (bez liveops) czyta znormalizowane nagłówki i do
        ``limit`` wierszy próbki — na ekran mapowania. Nagłówki = klucze
        wiersza bez kluczy lokalizacyjnych. Używa ``TRY_NAMES``/``MIN_POINTS``
        z ``mapping`` (rozpoznaje przemianowane kolumny — patrz T2). Może
        rzucić ``HeaderNotFoundException`` (plik bez rozpoznawalnego
        nagłówka) — widok (T8) łapie to i pokazuje komunikat, nie 500."""
        from import_common.sources import otworz_zrodlo
        from import_pracownikow.mapping import (
            MIN_POINTS,
            TRY_NAMES,
            sprawdz_pojedynczy_arkusz,
        )

        zrodlo = otworz_zrodlo(
            self.plik_xls.path, try_names=TRY_NAMES, min_points=MIN_POINTS
        )
        # „Jeden arkusz = jeden import" — plik wieloarkuszowy odrzucamy zanim
        # użytkownik zacznie mapować (mieszałby dwa rozłączne zbiory). Widok
        # łapie BadNoOfSheetsException i pokazuje komunikat.
        sprawdz_pojedynczy_arkusz(zrodlo)
        probka = []
        naglowki = []
        for i, wiersz in enumerate(zrodlo.data()):
            if i == 0:
                naglowki = [
                    k
                    for k in wiersz.keys()
                    if k not in ("__xls_loc_sheet__", "__xls_loc_row__")
                ]
            if i >= limit:
                break
            probka.append(wiersz)
        return naglowki, probka

    @property
    def zmiany_potrzebne_set(self):
        return self.importpracownikowrow_set.filter(zmiany_potrzebne=True)

    def get_details_set(self):
        return (
            self.importpracownikowrow_set.all()
            .annotate(
                nr_wiersza=RawSQL("(dane_z_xls->>'__xls_loc_row__')::int+1", []),
                nr_arkusza=RawSQL("(dane_z_xls->>'__xls_loc_sheet__')::int+1", []),
            )
            .order_by("nr_arkusza", "nr_wiersza")
            .select_related(
                "autor",
                "autor__aktualna_jednostka",
                "jednostka",
                "jednostka__wydzial",
                "autor__tytul",
                "grupa_pracownicza",
                "funkcja_autora",
                "wymiar_etatu",
                # Porównywarka „plik vs baza" (§12) czyta FK bazy — bez N+1.
                "autor__stopien_sluzbowy",
                "autor_jednostka__stanowisko",
                "autor_jednostka__funkcja",
                # Strona bazy dla wierszy zatrudnienia (wymiar/grupa) — bez N+1
                # na nieostronicowanej tabeli setek wierszy.
                "autor_jednostka__wymiar_etatu",
                "autor_jednostka__grupa_pracownicza",
            )
        )

    def autorzy_spoza_pliku_set(self, uczelnia=None, today=None):
        """Powiązania Autor+Jednostka do odpięcia: pary ``(autor, jednostka)``
        OBECNE w bazie, ale NIEOBECNE w tym imporcie.

        Porównanie po parach ``(autor_id, jednostka_id)`` z wierszy (znane
        nawet gdy ``autor_jednostka`` jest NULL — odroczone AJ / statusy
        brak/wielu), z jawnym odfiltrowaniem NULL-i. NIE po pk
        ``Autor_Jednostka``: subquery z NULL-em daje SQL ``NOT IN (…, NULL)``
        → pusty zbiór (regresja §9). Kryteria wykluczeń: jednostka zarządzana
        automatycznie, nie-obca, powiązanie aktywne, autor ma aktualną
        jednostkę i nie leży w koszu. „Nie-obca” działa dwuwarstwowo: wykluczamy autorów, których
        aktualna (podstawowa) jednostka to obca, ORAZ pojedyncze powiązania
        wskazujące NA obcą jednostkę (np. zagraniczna współafiliacja publikacji
        u autora zatrudnionego w realnej jednostce) — takich afiliacji nie
        proponujemy do odpięcia, nawet gdy autora nie ma w pliku.
        """
        if today is None:
            today = timezone.now().date()

        pary_z_pliku = self.pary_z_pliku()

        qry = (
            # Autor w koszu nie jest „osobą spoza pliku" — nie proponujemy
            # odpięcia jego zatrudnień (integracja i tak by je pominęła).
            Autor_Jednostka.objects.filter(autor__deleted_at__isnull=True)
            .exclude(autor__aktualna_jednostka=None)
            .exclude(jednostka__zarzadzaj_automatycznie=False)
            .exclude(zakonczyl_prace__lte=today)
        )

        if uczelnia is not None:
            # FD 729: w instalacji z kilkoma uczelniami plik dotyczy pracowników
            # JEDNEJ uczelni — powiązań z jednostkami innych uczelni nie wolno
            # proponować do odpięcia (zakończyłoby to zatrudnienie ludziom,
            # których plik w ogóle nie obejmuje). ``None`` (uczelnia nieustalona)
            # — bez zawężenia, jak dotąd.
            qry = qry.filter(jednostka__uczelnia=uczelnia)

        if uczelnia is not None and uczelnia.obca_jednostka_id is not None:
            qry = qry.exclude(
                autor__aktualna_jednostka_id=uczelnia.obca_jednostka_id
            ).exclude(jednostka_id=uczelnia.obca_jednostka_id)

        if pary_z_pliku:
            wyklucz = Q()
            for autor_id, jednostka_id in pary_z_pliku:
                wyklucz |= Q(autor_id=autor_id, jednostka_id=jednostka_id)
            qry = qry.exclude(wyklucz)

        return qry

    def odswiez_stany_pol_wierszy(self, tylko_puste=False):
        """Przelicza ``stany_pol_snapshot`` wierszy importu jednym przebiegiem.

        Filtr stanu pól na liście wyników działa na tym polu w SQL, więc musi być
        świeże wszędzie tam, gdzie zmieniły się pola czytane przez ekstraktory:
        po analizie oraz po integracji strukturalnej (przypisanie
        ``jednostka``/``tytul``/``stopien``/``stanowisko_dydaktyczne`` wierszom).

        ``tylko_puste=True`` — tryb backfillu dla importów sprzed materializacji.
        Zawężenie do wierszy z ``NULL`` jest tam WARUNKIEM POPRAWNOŚCI, nie
        optymalizacją: snapshot niepusty bywa zamrożonym zapisem audytowym
        (stan sprzed integracji), a przeliczenie nadpisałoby go stanem po
        integracji, czyli „zgodne" zamiast „zmienione". Snapshot dostają dziś
        tylko wiersze z worklisty integracji, więc importy zintegrowane mają
        mieszankę wypełnionych i pustych — sam fakt istnienia ``NULL``-i nie
        znaczy, że import jest sprzed zmiany.

        Zwraca liczbę zaktualizowanych wierszy.
        """
        from import_pracownikow.okresy import wstepnie_zaladuj_okresy

        from .wiersz import ImportPracownikowRow

        qs = self.importpracownikowrow_set.all()
        if tylko_puste:
            qs = qs.filter(stany_pol_snapshot__isnull=True)
        # Te same ścieżki, których potrzebują ekstraktory (`porownaj_z_baza`
        # czyta FK autora i powiązania) — bez tego przeliczenie samo byłoby N+1.
        rows = list(
            qs.select_related(
                "autor",
                "autor__aktualna_jednostka",
                "autor__tytul",
                "autor__stopien_sluzbowy",
                "jednostka",
                "autor_jednostka__stanowisko",
                "autor_jednostka__funkcja",
                "autor_jednostka__wymiar_etatu",
                "autor_jednostka__grupa_pracownicza",
            )
        )
        if not rows:
            return 0
        wstepnie_zaladuj_okresy(rows)
        for row in rows:
            row.stany_pol_snapshot = row.stany_pol_live()
        with transaction.atomic():
            ImportPracownikowRow.objects.bulk_update(
                rows, ["stany_pol_snapshot"], batch_size=500
            )
        return len(rows)

    def pary_z_pliku(self):
        """Zbiór par ``(autor_id, jednostka_id)`` OBECNYCH w wierszach importu
        (autor i jednostka ustawione) — „para z pliku”, tj. potwierdzony etat.

        Wspólne źródło dla guardu „para z pliku” w przepięciach (F1) i dla
        definicji „spoza pliku” w odpięciach (§9). Semantyka identyczna z
        per-wierszowym ``.filter(autor_id=, jednostka_id=).exists()`` guardu G1.
        """
        return set(
            self.importpracownikowrow_set.filter(
                autor__isnull=False, jednostka__isnull=False
            )
            .values_list("autor_id", "jednostka_id")
            .distinct()
        )

    def jednostki_innej_uczelni(self, jednostka_ids):
        """Podzbiór ``jednostka_ids`` należący do INNEJ uczelni niż uczelnia
        importu (FD 730, federacja: wiele uczelni w jednej bazie).

        Przepięcie prac wolno robić tylko z jednostek uczelni importu — autor
        zatrudniony w dwóch uczelniach (np. UAFM i Vizja) może mieć aktualną
        jednostkę w tej drugiej, a jej afiliacji import nie może ruszać. Gdy
        uczelni importu nie da się ustalić (``uczelnia_do_integracji`` →
        ``None``) — pusty zbiór, czyli zachowanie jak dotąd. Jedno zapytanie
        dla całego zbioru (bez N+1)."""
        uczelnia = self.uczelnia_do_integracji()
        ids = {j for j in jednostka_ids if j is not None}
        if uczelnia is None or not ids:
            return set()
        return set(
            Jednostka.objects.filter(pk__in=ids)
            .exclude(uczelnia=uczelnia)
            .values_list("pk", flat=True)
        )

    def liczniki_ludzi_z_xls(self):
        """Rozkład wierszy importu po statusie dopasowania autora
        (``confidence``) — dane kafelka „Ludzie z XLS" na hubie.

        Zwraca ``{"twardy","zgadywanie","wielu","brak"}``. **Koalescencja
        ``confidence=None`` → ``"brak"``**: pole jest ``null=True`` i stare
        wiersze (sprzed migracji 0013) mają ``None``; bez tego suma kafelka nie
        równałaby się liczbie wierszy. Jeden ``values('confidence')`` +
        ``Count`` — bez N+1."""
        liczniki = {
            STATUS_TWARDY: 0,
            STATUS_RECZNY: 0,
            STATUS_ZGADYWANIE: 0,
            STATUS_WIELU: 0,
            STATUS_BRAK: 0,
        }
        for wiersz in self.importpracownikowrow_set.values("confidence").annotate(
            n=Count("id")
        ):
            klucz = wiersz["confidence"] or STATUS_BRAK
            liczniki[klucz] = liczniki.get(klucz, 0) + wiersz["n"]
        return liczniki

    def liczba_wierszy_do_pominiecia(self):
        """Ile wierszy zostanie PO CICHU pominiętych przy zapisie osób z powodu
        braku DECYZJI: brak dopasowanego autora (``autor IS NULL``) i BEZ
        „Utwórz nowego" (``utworz_nowego=False``). Zasila ostrzeżenie
        finalizacji na hubie — ostrzega, NIE blokuje (świadoma decyzja usera).

        Liczy WYŁĄCZNIE „brak decyzji" (indecyzja operatora). Wiersze z
        ``utworz_nowego=True`` ale odroczoną jednostką są bramkowane osobnym
        krokiem weryfikacji jednostek — nie dubluj ich tutaj."""
        return self.importpracownikowrow_set.filter(
            autor__isnull=True, utworz_nowego=False
        ).count()

    def liczba_nadpisan_dat(self):
        """Ile wierszy przy zapisie osób NADPISZE istniejącą datę
        zatrudnienia (flaga ``nadpisuj_daty_zatrudnienia``) — do calloutu
        i confirmu finalizacji. Liczone LIVE (``stany_pol_snapshot`` bywa
        NULL do backfillu i miesza wypełnienia NULL-i z nadpisaniami);
        ``wstepnie_zaladuj_okresy`` + przypięcie ``parent`` chronią przed
        N+1.

        Liczba jest orientacyjna i może być zawyżona: ``nadpisze_daty()``
        porównuje wyłącznie daty, nie woła pre-checku nakładania okresów
        (``_sprawdz_nakladanie_okresow``) — wiersz policzony tu jako
        „nadpisanie" może przy faktycznej integracji zostać odrzucony
        (kolizja z innym okresem) i mimo to zostać wliczony."""
        if not self.nadpisuj_daty_zatrudnienia:
            return 0
        from import_pracownikow.okresy import wstepnie_zaladuj_okresy

        rows = list(
            self.importpracownikowrow_set.filter(
                autor__isnull=False, jednostka__isnull=False
            ).select_related("autor", "jednostka")
        )
        for row in rows:
            row.parent = self
        wstepnie_zaladuj_okresy(rows)
        return sum(1 for row in rows if row.nadpisze_daty())

    @staticmethod
    def _liczniki_decyzji(queryset, tryb_brak, tryb_zgadywanie):
        """Rozkład NIEROZSTRZYGNIĘTYCH decyzji (jednostek/tytułów) po ``tryb``:
        ``brak`` → ``do_utworzenia``, ``zgadywanie`` → ``do_sprawdzenia``.
        Wspólny rdzeń ``liczniki_jednostek``/``liczniki_tytulow`` (identyczny
        kształt, różnią się tylko modelem i stałymi trybu)."""
        liczniki = {"do_utworzenia": 0, "do_sprawdzenia": 0}
        for wiersz in queryset.values("tryb").annotate(n=Count("id")):
            if wiersz["tryb"] == tryb_brak:
                liczniki["do_utworzenia"] += wiersz["n"]
            elif wiersz["tryb"] == tryb_zgadywanie:
                liczniki["do_sprawdzenia"] += wiersz["n"]
        return liczniki

    def liczniki_jednostek(self):
        """``{"do_utworzenia","do_sprawdzenia"}`` z nierozstrzygniętych decyzji
        o jednostkach (``utworzona__isnull=True``) — dane kafelka „Jednostki"."""
        from .decyzje import ImportPracownikowJednostka

        return self._liczniki_decyzji(
            self.jednostki_do_decyzji.filter(utworzona__isnull=True),
            ImportPracownikowJednostka.TRYB_BRAK,
            ImportPracownikowJednostka.TRYB_ZGADYWANIE,
        )

    def liczniki_tytulow(self):
        """``{"do_utworzenia","do_sprawdzenia"}`` z nierozstrzygniętych decyzji
        o tytułach (``utworzony__isnull=True``) — dane kafelka „Tytuły"."""
        from .decyzje import ImportPracownikowTytul

        return self._liczniki_decyzji(
            self.tytuly_do_decyzji.filter(utworzony__isnull=True),
            ImportPracownikowTytul.TRYB_BRAK,
            ImportPracownikowTytul.TRYB_ZGADYWANIE,
        )

    @property
    def ma_tytuly(self):
        """Czy import w ogóle dotyka tytułów (kolumna tytułu w pliku) — decyduje
        o pokazaniu afordancji „Zobacz tytuły" na hubie (item 2). Prawda, gdy są
        decyzje o tytułach ALBO któryś wiersz ma dopasowany tytuł."""
        return (
            self.tytuly_do_decyzji.exists()
            or self.importpracownikowrow_set.filter(tytul__isnull=False).exists()
        )

    @property
    def ma_kolumne_stopnia(self):
        """Czy plik importu MA kolumnę stopnia służbowego (zmapowaną na
        ``stopień_służbowy``). Źródło prawdy: wartości ``mapowanie_kolumn``
        (kształt ``{nagłówek: pole_docelowe}``). Steruje pokazaniem pola
        „Stopień sł." w karcie wyników i w pasku filtrów — bez kolumny w pliku
        nie ma czego pokazywać ani po czym filtrować (dane i tak by się nie
        zmieniły)."""
        return "stopień_służbowy" in (self.mapowanie_kolumn or {}).values()

    @property
    def ma_kolumne_stanowiska(self):
        """Mirror ``ma_kolumne_stopnia`` dla stanowiska dydaktycznego
        (kolumna zmapowana na ``stanowisko_dydaktyczne``)."""
        return "stanowisko_dydaktyczne" in (self.mapowanie_kolumn or {}).values()

    @property
    def ma_kolumne_wymiaru(self):
        """Czy plik ma kolumnę wymiaru etatu (zmapowaną na ``wymiar_etatu_tekst``
        LUB ``wymiar_etatu_ulamek`` — mapping.py rozbija wymiar na dwa cele).
        Steruje pokazaniem wiersza „Wymiar etatu" w karcie porównań."""
        cele = set((self.mapowanie_kolumn or {}).values())
        return bool(cele & {"wymiar_etatu_tekst", "wymiar_etatu_ulamek"})

    @property
    def ma_kolumne_grupy(self):
        """Mirror ``ma_kolumne_wymiaru`` dla grupy pracowniczej."""
        return "grupa_pracownicza" in (self.mapowanie_kolumn or {}).values()

    @property
    def ma_kolumne_podstawowego(self):
        """Mirror ``ma_kolumne_wymiaru`` dla podstawowego miejsca pracy."""
        return "podstawowe_miejsce_pracy" in (self.mapowanie_kolumn or {}).values()

    @property
    def tytuly_wymagaja_rozstrzygniecia(self):
        """Czy są tytuły z pliku, które import osób UTWORZYŁBY/USTAWIŁ, a które
        NIE zostały jeszcze zmaterializowane (``utworzony=None``) i nie są
        świadomie pominięte (``decyzja != pomin``).

        Bramka item 3: import osób (zakres pełny) nie może po cichu tworzyć
        tytułów — najpierw trzeba je rozstrzygnąć/utworzyć. „Zapisz tylko
        jednostki" odkłada tytuły → po tej ścieżce ta właściwość jest prawdą i
        import osób pozostaje zablokowany, dopóki tytuły nie trafią do bazy
        (przycisk „Utwórz brakujące tytuły" w Kroku 2 albo „Zapisz jednostki +
        tytuły" w Kroku 1). ``pomin`` liczymy jako rozstrzygnięte (świadoma
        decyzja: nie ustawiaj tytułu)."""
        from .decyzje import ImportPracownikowTytul

        return (
            self.tytuly_do_decyzji.filter(utworzony__isnull=True)
            .exclude(decyzja=ImportPracownikowTytul.DECYZJA_POMIN)
            .exists()
        )

    @property
    def stopnie_wymagaja_rozstrzygniecia(self):
        """Mirror ``tytuly_wymagaja_rozstrzygniecia`` — bramka: import osób
        (zakres pełny) nie może po cichu tworzyć stopni służbowych. ``pomin``
        liczymy jako rozstrzygnięte."""
        from .decyzje import ImportPracownikowStopien

        return (
            self.stopnie_do_decyzji.filter(utworzony__isnull=True)
            .exclude(decyzja=ImportPracownikowStopien.DECYZJA_POMIN)
            .exists()
        )

    @property
    def stanowiska_wymagaja_rozstrzygniecia(self):
        """Mirror ``tytuly_wymagaja_rozstrzygniecia`` dla stanowisk
        dydaktycznych (pole rozstrzygnięcia: ``utworzone``)."""
        from .decyzje import ImportPracownikowStanowisko

        return (
            self.stanowiska_do_decyzji.filter(utworzone__isnull=True)
            .exclude(decyzja=ImportPracownikowStanowisko.DECYZJA_POMIN)
            .exists()
        )

    def liczniki_stopni(self):
        """``{"do_utworzenia","do_sprawdzenia"}`` z nierozstrzygniętych decyzji
        o stopniach służbowych (``utworzony__isnull=True``)."""
        from .decyzje import ImportPracownikowStopien

        return self._liczniki_decyzji(
            self.stopnie_do_decyzji.filter(utworzony__isnull=True),
            ImportPracownikowStopien.TRYB_BRAK,
            ImportPracownikowStopien.TRYB_ZGADYWANIE,
        )

    def liczniki_stanowisk(self):
        """``{"do_utworzenia","do_sprawdzenia"}`` z nierozstrzygniętych decyzji
        o stanowiskach dydaktycznych (``utworzone__isnull=True``)."""
        from .decyzje import ImportPracownikowStanowisko

        return self._liczniki_decyzji(
            self.stanowiska_do_decyzji.filter(utworzone__isnull=True),
            ImportPracownikowStanowisko.TRYB_BRAK,
            ImportPracownikowStanowisko.TRYB_ZGADYWANIE,
        )

    @property
    def nic_do_utworzenia(self):
        """True gdy zapis struktury (Krok 1) nie UTWORZY żadnego nowego rekordu —
        wszystkie nierozstrzygnięte decyzje (jednostki / tytuły / stopnie /
        stanowiska) to auto-dopasowania do ISTNIEJĄCYCH rekordów (tryb
        ``ZGADYWANIE``), zero ``BRAK`` (= „do utworzenia"). Guessy trzeba jeszcze
        zmaterializować (integracja podłącza wiersze), ale nic nowego nie powstaje.

        Odpowiada dokładnie komunikatowi „nic nowego nie powstanie": steruje
        etykietą przycisku Kroku 1 („Przejdź do kolejnego kroku" zamiast „Zapisz
        tylko jednostki") oraz skrótem synchronicznym do Kroku 2 (pominięcie
        strony live — nie ma czego oglądać). Liczą się TYLKO nierozstrzygnięte
        decyzje (``utworzon*`` NULL) — już zmaterializowany ``BRAK`` nic nie doda."""
        from .decyzje import (
            ImportPracownikowJednostka,
            ImportPracownikowStanowisko,
            ImportPracownikowStopien,
            ImportPracownikowTytul,
        )

        return not (
            self.jednostki_do_decyzji.filter(
                utworzona__isnull=True, tryb=ImportPracownikowJednostka.TRYB_BRAK
            ).exists()
            or self.tytuly_do_decyzji.filter(
                utworzony__isnull=True, tryb=ImportPracownikowTytul.TRYB_BRAK
            ).exists()
            or self.stopnie_do_decyzji.filter(
                utworzony__isnull=True, tryb=ImportPracownikowStopien.TRYB_BRAK
            ).exists()
            or self.stanowiska_do_decyzji.filter(
                utworzone__isnull=True, tryb=ImportPracownikowStanowisko.TRYB_BRAK
            ).exists()
        )

    def uczelnia_do_integracji(self):
        """Uczelnia użyta przez pipeline w tle (analiza + integracja) — JEDNO
        źródło prawdy dla tworzenia jednostek i wykluczeń „obcej jednostki".

        Kolejność: (1) ``self.uczelnia`` złapana z requestu przy tworzeniu
        importu — jedyne wiarygodne źródło w multi-hosted (>1 uczelnia);
        (2) fallback ``get_single_uczelnia_or_none()`` dla instalacji
        single-tenant i starych importów sprzed pola ``uczelnia`` (przy 0 lub
        >1 uczelni bez ustawionego ``self.uczelnia`` → ``None`` i łagodna
        degradacja jak dotąd, BEZ zgadywania pierwszej-z-brzegu). Świadomie NIE
        woła ``get_for_request`` — tło nie ma requestu; uczelnię ustala widok."""
        from bpp.models import Uczelnia

        if self.uczelnia_id is not None:
            return self.uczelnia
        return Uczelnia.objects.get_single_uczelnia_or_none()

    @classmethod
    def widoczne_dla_uczelni(cls, uczelnia):
        """Importy należące do danej uczelni — ORM-owy odpowiednik
        ``uczelnia_do_integracji``. Multi-tenant: ściśle ``uczelnia=U``.
        Single-tenant: także legacy ``NULL`` (należy do jedynej uczelni)."""
        from bpp.models import Uczelnia

        if Uczelnia.objects.exclude(pk=uczelnia.pk).exists():
            return cls.objects.filter(uczelnia=uczelnia)
        return cls.objects.filter(Q(uczelnia=uczelnia) | Q(uczelnia__isnull=True))

    @property
    def uczelnia_nieokreslona_a_potrzebna(self):
        """True gdy są jednostki „do utworzenia" (nierozstrzygnięty ``BRAK``),
        ale uczelni NIE da się ustalić jednoznacznie (``uczelnia_do_integracji``
        = ``None``) — wtedy integracja NIE utworzy tych jednostek.

        Steruje WIDOCZNYM ostrzeżeniem nad listą jednostek (ekran ``/jednostki/``
        + hub) zamiast cichego pominięcia: operator ma wiedzieć, że jednostki nie
        powstaną i dlaczego (domena → Site → Uczelnia nierozstrzygnięta lub >1
        uczelnia bez ustalonej uczelni importu), ZANIM kliknie import. Gdy uczelnia
        jest ustalona (typowy multi-hosted po złapaniu z requestu) → ``False``,
        ostrzeżenie się nie pokazuje."""
        from .decyzje import ImportPracownikowJednostka

        if self.uczelnia_do_integracji() is not None:
            return False
        return self.jednostki_do_decyzji.filter(
            utworzona__isnull=True, tryb=ImportPracownikowJednostka.TRYB_BRAK
        ).exists()
