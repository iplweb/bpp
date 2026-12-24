"""Wiersz pliku importu pracowników wraz z logiką zapisu do bazy."""

from datetime import date

from django.core.serializers.json import DjangoJSONEncoder
from django.db import DataError, models, transaction
from django.db.models import JSONField

from bpp.models import (
    Autor,
    Autor_Jednostka,
    Funkcja_Autora,
    Grupa_Pracownicza,
    Jednostka,
    Tytul,
    Wymiar_Etatu,
)
from import_common.exceptions import BPPDatabaseError
from import_common.models import ImportRowMixin
from import_pracownikow.pewnosc import (
    CONFIDENCE_CHOICES,
    STATUS_CHOICES,
    STATUS_DISPLAY,
)

from .import_pracownikow import ImportPracownikow


class ImportPracownikowRow(ImportRowMixin, models.Model):
    parent = models.ForeignKey(
        ImportPracownikow,
        on_delete=models.CASCADE,  # related_name="row_set"
    )
    dane_z_xls = JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)
    dane_znormalizowane = JSONField(null=True, blank=True, encoder=DjangoJSONEncoder)

    autor = models.ForeignKey(Autor, on_delete=models.CASCADE, null=True, blank=True)
    jednostka = models.ForeignKey(
        Jednostka, on_delete=models.CASCADE, null=True, blank=True
    )
    jednostka_status = models.CharField(  # noqa: DJ001
        max_length=20, choices=STATUS_CHOICES, null=True, blank=True
    )
    zrodlo_jednostki = models.ForeignKey(
        "ImportPracownikowJednostka",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="wiersze",
        help_text="Decyzja o źródłowej nazwie jednostki (współdzielona przez "
        "wiersze o tej samej nazwie). Wypełniona, gdy jednostka wymaga "
        "rozstrzygnięcia (utworzenie / mapowanie / auto-dopasowanie).",
    )
    autor_jednostka = models.ForeignKey(
        Autor_Jednostka, on_delete=models.CASCADE, null=True, blank=True
    )

    podstawowe_miejsce_pracy = models.BooleanField(null=True, blank=True, default=None)
    funkcja_autora = models.ForeignKey(
        Funkcja_Autora, on_delete=models.CASCADE, null=True, blank=True
    )
    grupa_pracownicza = models.ForeignKey(
        Grupa_Pracownicza, on_delete=models.CASCADE, null=True, blank=True
    )
    wymiar_etatu = models.ForeignKey(
        Wymiar_Etatu, on_delete=models.CASCADE, null=True, blank=True
    )
    tytul = models.ForeignKey(Tytul, on_delete=models.SET_NULL, null=True)
    tytul_status = models.CharField(  # noqa: DJ001
        max_length=20, choices=STATUS_CHOICES, null=True, blank=True
    )
    zrodlo_tytulu = models.ForeignKey(
        "ImportPracownikowTytul",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="wiersze_tytul",
        help_text="Decyzja o źródłowym tytule (współdzielona przez wiersze o "
        "tej samej nazwie). Wypełniona, gdy tytuł wymaga rozstrzygnięcia "
        "(utworzenie / mapowanie / auto-dopasowanie).",
    )
    stopien = models.ForeignKey(
        "bpp.StopienSluzbowy", on_delete=models.SET_NULL, null=True, blank=True
    )
    stopien_status = models.CharField(  # noqa: DJ001
        max_length=20, choices=STATUS_CHOICES, null=True, blank=True
    )
    zrodlo_stopnia = models.ForeignKey(
        "ImportPracownikowStopien",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="wiersze_stopien",
        help_text="Decyzja o źródłowym stopniu służbowym (współdzielona przez "
        "wiersze o tej samej nazwie). Wypełniona, gdy stopień wymaga "
        "rozstrzygnięcia (utworzenie / mapowanie / auto-dopasowanie).",
    )
    stanowisko_dydaktyczne = models.ForeignKey(
        "bpp.StanowiskoDydaktyczne",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    stanowisko_dydaktyczne_status = models.CharField(  # noqa: DJ001
        max_length=20, choices=STATUS_CHOICES, null=True, blank=True
    )
    zrodlo_stanowiska_dydaktycznego = models.ForeignKey(
        "ImportPracownikowStanowisko",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="wiersze_stanowisko",
        help_text="Decyzja o źródłowym stanowisku dydaktycznym (współdzielona "
        "przez wiersze o tej samej nazwie). Wypełniona, gdy stanowisko wymaga "
        "rozstrzygnięcia (utworzenie / mapowanie / auto-dopasowanie).",
    )

    zmiany_potrzebne = models.BooleanField()

    diff_do_utworzenia = models.JSONField(default=dict, blank=True)
    pominiety_bo_nieaktualny = models.BooleanField(default=False)

    confidence = models.CharField(  # noqa: DJ001
        max_length=20, choices=CONFIDENCE_CHOICES, null=True, blank=True
    )
    korekta_uzytkownika = models.JSONField(default=dict, blank=True)
    wybrany_kandydat = models.ForeignKey(
        "bpp.Autor",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    utworz_nowego = models.BooleanField(default=False)
    przepnij_prace = models.BooleanField(default=False)

    log_zmian = JSONField(encoder=DjangoJSONEncoder, null=True, blank=True)

    # Snapshot stanów pól (POLA_ROZNIC) zamrożony przy integracji — po niej baza
    # = plik, więc live porównanie dałoby „zgodne"; filtr czyta stabilną wartość.
    stany_pol_snapshot = JSONField(null=True, blank=True)

    MAPPING_DANE_NA_AUTOR = [
        ("numer", "system_kadrowy_id"),
        ("orcid", "orcid"),
        ("pbn_uuid", "pbn_uid_id"),
    ]

    @property
    def dane_bardziej_znormalizowane(self):
        """parsuje daty w dwóch polach, bo JSON w PostgreSQL to raz, a JSONDecoder
        w Django nie ma czegos takiego jak dekoder JSON do pól JSON"""
        for fld in ["data_zatrudnienia", "data_końca_zatrudnienia"]:
            if self.dane_znormalizowane.get(fld):
                v = self.dane_znormalizowane.get(fld)
                if v is None or isinstance(v, date) or v == "":
                    continue
                self.dane_znormalizowane[fld] = date.fromisoformat(v)

        return self.dane_znormalizowane

    @property
    def confidence_badge(self):
        """(klasa Foundation label, ikona Foundation-Icons, etykieta) dla
        ``confidence`` — do szablonu podglądu. ``None`` (stare wiersze) →
        bezpieczny neutralny badge."""
        return STATUS_DISPLAY.get(
            self.confidence, ("secondary", "fi-minus", self.confidence or "—")
        )

    @property
    def do_pominiecia(self):
        """Czy wiersz zostanie PO CICHU pominięty przy zapisie osób — brak
        dopasowanego autora i bez „Utwórz nowego". JEDNO źródło prawdy z
        ``ImportPracownikow.liczba_wierszy_do_pominiecia`` (identyczny predykat
        ``autor IS NULL AND utworz_nowego=False``) — nie rozjeżdżać. Zasila
        atrybut ``data-do-pominiecia`` filtra „Rodzaj dopasowania" w podglądzie,
        żeby deep-link „do pominięcia" trafiał dokładnie w zbiór z ostrzeżenia
        finalizacji (obejmuje ``brak`` ORAZ ``wielu`` — oba mają ``autor=None``)."""
        return self.autor_id is None and not self.utworz_nowego

    @staticmethod
    def _porownaj_email(plik, baza):
        """Trójka porównania e-maila: ``{plik, baza, rozne}``. ``rozne`` = obie
        strony NIEPUSTE i różne (case-insensitive) — pole puste w pliku LUB w
        bazie NIE jest różnicą (e-mail to no-overwrite: import nie nadpisuje
        istniejącego). Pustej bazy nie podświetlamy, ale import i tak jej NIE
        uzupełnia — e-mail trafia do bazy WYŁĄCZNIE przy tworzeniu nowego autora
        (``Autor.objects.create``); ``MAPPING_DANE_NA_AUTOR`` nie zawiera
        ``email``, więc istniejący autor z pustym e-mailem tak czy inaczej go nie
        dostaje z tego importu."""
        p = str(plik or "").strip()
        b = str(baza or "").strip()
        rozne = bool(p) and bool(b) and p.casefold() != b.casefold()
        return {"plik": p, "baza": b, "rozne": rozne}

    @staticmethod
    def _porownaj_fk(plik_str, baza_obj, plik_id):
        """Trójka porównania pola FK (stopień/stanowisko): ``{plik, baza,
        rozne}``. Porównanie SEMANTYCZNE po ID — skrót w pliku vs nazwa w bazie
        NIE może decydować o różnicy. ``rozne`` = plik WSKAZUJE FK (``plik_id``
        ustawione) i baza ma inny (lub żaden) FK — overwrite-if-different
        (Plan 3), inaczej niż no-overwrite e-maila. ``plik`` = wartość z pliku
        (skrót); ``baza`` = ``str`` FK z bazy."""
        baza_id = baza_obj.pk if baza_obj else None
        return {
            "plik": str(plik_str or "").strip(),
            "baza": str(baza_obj) if baza_obj else "",
            "rozne": plik_id is not None and baza_id != plik_id,
        }

    @staticmethod
    def _porownaj_fk_obj(plik_obj, baza_obj, *, ma_baze=True):
        """Trójka porównania pola FK gdy OBIE strony to gotowe obiekty FK
        (wymiar etatu / grupa pracownicza) — odróżnia się od ``_porownaj_fk``,
        które bierze skrót+id z pliku. Porównanie SEMANTYCZNE po pk. ``rozne`` =
        plik wskazuje wartość i baza jest inna (lub pusta). ``ma_baze=False``
        (wiersz bez ``autor_jednostka`` → brak strony bazy) → ZAWSZE
        ``rozne=False`` (jak ``ma_okres`` w ``_porownaj_data``: nie ma z czym
        porównać), ale wartość z pliku nadal się renderuje."""
        plik_pk = plik_obj.pk if plik_obj else None
        baza_pk = baza_obj.pk if baza_obj else None
        rozne = ma_baze and plik_pk is not None and baza_pk != plik_pk
        return {
            "plik": str(plik_obj) if plik_obj else "",
            "baza": str(baza_obj) if baza_obj else "",
            "rozne": rozne,
        }

    @staticmethod
    def _porownaj_bool(plik_bool, baza_bool, *, ma_baze=True):
        """Trójka porównania pola bool (podstawowe miejsce pracy): ``plik`` /
        ``baza`` renderują ``Tak`` / ``Nie`` / ``""`` dla ``True`` / ``False`` /
        ``None``. ``rozne`` = plik JAWNIE mówi (``not None``) i różni się od bazy.
        ``None`` w pliku = „plik nie mówi nic" → to NIE różnica. ``ma_baze=False``
        → ``rozne=False`` (brak strony bazy do porównania)."""

        def _etykieta(v):
            return "" if v is None else ("Tak" if v else "Nie")

        rozne = ma_baze and plik_bool is not None and plik_bool != baza_bool
        return {
            "plik": _etykieta(plik_bool),
            "baza": _etykieta(baza_bool),
            "rozne": rozne,
        }

    @staticmethod
    def _porownaj_data(plik, baza, *, nowy_okres=False, ma_okres=True):
        """Trójka+ porównania daty: ``{plik, baza, rozne, nowy_okres}``. Toleruje
        ``date`` / ISO-``str`` / puste po obu stronach (porównywarka czyta surowe
        ``dane_znormalizowane``, gdzie data bywa stringiem lub obiektem). ``rozne``
        (= „zmienione") gdy: nowy okres z niepustym plikiem, LUB baza pusta a plik
        niepusty (wstawienie), LUB obie niepuste i różne (różnica pokazana bez
        nadpisania). ``ma_okres=False`` (brak autora/jednostki → brak okresu do
        rozstrzygnięcia) → ZAWSZE ``rozne=False`` (nie ma z czym porównywać)."""

        def _iso(v):
            if v is None or v == "":
                return ""
            return v.isoformat() if isinstance(v, date) else str(v)

        p = _iso(plik)
        b = _iso(baza)
        rozne = ma_okres and (bool(nowy_okres and p) or (bool(p) and p != b))
        return {"plik": p, "baza": b, "rozne": rozne, "nowy_okres": bool(nowy_okres)}

    def _plik_od(self):
        """„Data od" z pliku jako ``date | None`` (kontrakt resolvera: nigdy
        ``str`` — inaczej fałszywy „nowy okres" + duplikat AJ). Pusty/``None``
        ``dane_znormalizowane`` (stare/puste wiersze) → ``None`` (bez sięgania do
        ``dane_bardziej_znormalizowane``, które nie znosi ``None``)."""
        if not self.dane_znormalizowane:
            return None
        return self.dane_bardziej_znormalizowane.get("data_zatrudnienia") or None

    def _plik_do(self):
        """„Data do" z pliku jako ``date | None`` (guard jak w ``_plik_od``)."""
        if not self.dane_znormalizowane:
            return None
        return self.dane_bardziej_znormalizowane.get("data_końca_zatrudnienia") or None

    def nadpisze_daty(self):
        """Czy zapis osób NADPISZE niepustą datę tego wiersza (flaga
        ``nadpisuj_daty_zatrudnienia``). Liczy TYLKO realne nadpisania —
        obie strony niepuste i różne; wypełnienia NULL-i i nowe okresy to
        NIE nadpisania (spec §3.5, stan „zmienione" ze ``stany_pol`` byłby
        zawyżony). Zasila licznik ostrzeżenia finalizacji."""
        if not self.parent.nadpisuj_daty_zatrudnienia:
            return False
        if self.autor_id is None or self.jednostka_id is None:
            return False
        from import_pracownikow.okresy import rozwiaz_okres_zatrudnienia

        rodzaj, aj = rozwiaz_okres_zatrudnienia(
            self.autor, self.jednostka, self._plik_od(), aj_lista=self._aj_lista()
        )
        if rodzaj != "istniejacy":
            return False
        plik_od, plik_do = self._plik_od(), self._plik_do()
        return bool(
            plik_od and aj.rozpoczal_prace and aj.rozpoczal_prace != plik_od
        ) or bool(plik_do and aj.zakonczyl_prace and aj.zakonczyl_prace != plik_do)

    def _aj_lista(self):
        """Lista okresów ``Autor_Jednostka`` dla ``(autor, jednostka)`` wiersza —
        JEDNO zapytanie (memo na instancji), współdzielone przez resolver
        (``_okres``) i gałąź „nowy okres" w porównywarce (bez N+1)."""
        if not hasattr(self, "_aj_lista_cache"):
            if not (self.autor_id and self.jednostka_id):
                self._aj_lista_cache = []
            else:
                from bpp.models import Autor_Jednostka

                self._aj_lista_cache = list(
                    Autor_Jednostka.objects.filter(
                        autor_id=self.autor_id, jednostka_id=self.jednostka_id
                    )
                )
        return self._aj_lista_cache

    def _okres(self):
        """Decyzja resolvera okresu dla tego wiersza (memo na instancji) —
        ``None`` (brak autora/jednostki) | ``("istniejacy", aj)`` |
        ``("nowy", rozpoczal|None)``. Współdzielona przez porównywarkę i ekstraktory
        ``_stan_data_*`` → 1 zapytanie o AJ na wiersz."""
        if not hasattr(self, "_okres_cache"):
            if not (self.autor_id and self.jednostka_id):
                self._okres_cache = None
            else:
                from import_pracownikow.okresy import rozwiaz_okres_zatrudnienia

                self._okres_cache = rozwiaz_okres_zatrudnienia(
                    self.autor,
                    self.jednostka,
                    self._plik_od(),
                    aj_lista=self._aj_lista(),
                )
        return self._okres_cache

    def _zapomnij_okres(self):
        """Inwaliduje memo ``_okres``/``_aj_lista`` — wołane przy zmianie
        autora/jednostki wiersza (``odtworz_autor_jednostka`` / podłączenie
        jednostki), żeby kolejny odczyt nie podał decyzji dla nieaktualnej pary."""
        for atrybut in ("_okres_cache", "_aj_lista_cache"):
            if hasattr(self, atrybut):
                delattr(self, atrybut)

    def porownaj_z_baza(self):
        """Porównanie „plik vs baza" dla e-maila, stopnia służbowego,
        stanowiska dydaktycznego, tytułu naukowego, funkcji w jednostce,
        dat zatrudnienia oraz — display-only — wymiaru etatu, grupy
        pracowniczej i podstawowego miejsca pracy
        (§12). CZYSTY odczyt — NIC nie zapisuje ani nie nadpisuje. E-mail:
        no-overwrite (porównanie stringów). Stopień/stanowisko/tytuł/funkcja:
        overwrite-if-different, porównywane SEMANTYCZNIE po FK (skrót w pliku vs
        nazwa w bazie dałyby fałszywe „różne"); FK z pliku rozwiązuje Plan 3 na
        ``self.stopien`` / ``self.stanowisko_dydaktyczne``. Strona bazy: FK autora
        / powiązania; stanowisko i funkcja z ``autor_jednostka`` (aktualizowanego
        przez ten wiersz). Dla wiersza bez autora/AJ strona bazy jest pusta."""
        dane = self.dane_znormalizowane or {}
        autor = self.autor
        aj = self.autor_jednostka
        stopien_baza = (
            autor.stopien_sluzbowy if autor and autor.stopien_sluzbowy_id else None
        )
        stanowisko_baza = aj.stanowisko if aj and aj.stanowisko_id else None
        tytul_baza = autor.tytul if autor and autor.tytul_id else None
        funkcja_baza = aj.funkcja if aj and aj.funkcja_id else None
        # Daty zatrudnienia: strona bazy z DECYZJI resolvera (§9.2) — to samo
        # źródło prawdy co integracja. „istniejacy" → daty docelowego okresu;
        # „nowy" → baza `data od` = okres-referencyjny (stara → nowa), `data do`
        # pusta (nowy okres nie ma jeszcze końca); brak autora/jednostki → puste.
        okres = self._okres()
        nowy_okres = bool(okres and okres[0] == "nowy")
        if okres and okres[0] == "istniejacy":
            baza_od = okres[1].rozpoczal_prace
            baza_do = okres[1].zakonczyl_prace
        elif nowy_okres:
            from import_pracownikow.okresy import _wybierz_aktywny_najswiezszy

            referencyjny = _wybierz_aktywny_najswiezszy(self._aj_lista())
            baza_od = referencyjny.rozpoczal_prace if referencyjny else None
            baza_do = None
        else:
            baza_od = baza_do = None
        return {
            "email": self._porownaj_email(
                dane.get("email"), autor.email if autor else ""
            ),
            "stopien": self._porownaj_fk(
                dane.get("stopień_służbowy"), stopien_baza, self.stopien_id
            ),
            "stanowisko": self._porownaj_fk(
                dane.get("stanowisko_dydaktyczne"),
                stanowisko_baza,
                self.stanowisko_dydaktyczne_id,
            ),
            # tytuł / funkcja: gdy brak autora/AJ → plik_id=None → rozne=False
            # (niuans: bez dopasowania nie podświetlamy różnicy).
            "tytul": self._porownaj_fk(
                dane.get("tytuł_stopień"),
                tytul_baza,
                self.tytul_id if autor else None,
            ),
            # UWAGA: klucz DANYCH „stanowisko" = „Funkcja w jednostce"
            # (mapping.py: kolumna funkcja → wewn. „stanowisko" → funkcja_autora),
            # a klucz WYNIKU „funkcja" ≠ „stanowisko" (to StanowiskoDydaktyczne).
            "funkcja": self._porownaj_fk(
                dane.get("stanowisko"),
                funkcja_baza,
                self.funkcja_autora_id if aj else None,
            ),
            "data_od": self._porownaj_data(
                self._plik_od(),
                baza_od,
                nowy_okres=nowy_okres,
                ma_okres=okres is not None,
            ),
            "data_do": self._porownaj_data(
                self._plik_do(),
                baza_do,
                nowy_okres=nowy_okres,
                ma_okres=okres is not None,
            ),
            # Pola zatrudnienia AJ (wymiar / grupa / podstawowe miejsce pracy):
            # strona pliku = własne FK/bool wiersza, strona bazy = z AJ. Bez AJ
            # (wiersz niedopasowany/odroczony) → ma_baze=False, brak fałszywego
            # podświetlenia. DISPLAY-ONLY: NIE wpięte w POLA_ROZNIC / filtr stanu.
            "wymiar": self._porownaj_fk_obj(
                self.wymiar_etatu,
                aj.wymiar_etatu if aj else None,
                ma_baze=aj is not None,
            ),
            "grupa": self._porownaj_fk_obj(
                self.grupa_pracownicza,
                aj.grupa_pracownicza if aj else None,
                ma_baze=aj is not None,
            ),
            "podstawowe": self._porownaj_bool(
                self.podstawowe_miejsce_pracy,
                aj.podstawowe_miejsce_pracy if aj else None,
                ma_baze=aj is not None,
            ),
        }

    def stany_pol_live(self):
        """Stan każdego pola policzony ekstraktorami ``POLA_ROZNIC`` — ZAWSZE
        świeżo, z pominięciem ``stany_pol_snapshot``.

        To jest metoda LICZĄCA; ``stany_pol()`` niżej jest metodą CZYTAJĄCĄ.
        Rozdział jest konieczny, odkąd snapshot bywa wypełniony także przed
        integracją: ``self.stany_pol_snapshot = self.stany_pol()`` byłoby wtedy
        kopiowaniem pola w samo siebie, czyli cichym no-opem. Każde
        „przelicz i zapisz" (odświeżanie, backfill, zamrożenie w potoku
        integracji) MUSI iść przez tę metodę.
        """
        from import_pracownikow.roznice import POLA_ROZNIC

        return {klucz: ekstraktor(self) for klucz, _et, ekstraktor in POLA_ROZNIC}

    def odswiez_stany_pol(self):
        """Przelicza i zapisuje ``stany_pol_snapshot``.

        Wołane wszędzie tam, gdzie zmieniło się pole czytane przez ekstraktory
        (``autor`` w widokach dopasowania, ``jednostka``/``tytul``/``stopien``/
        ``stanowisko_dydaktyczne`` w potoku integracji strukturalnej) — filtr
        stanu pól działa na tym polu w SQL, więc nieświeża wartość oznacza
        po cichu kłamiący filtr.
        """
        self.stany_pol_snapshot = self.stany_pol_live()
        self.save(update_fields=["stany_pol_snapshot"])

    def stany_pol(self):
        """Stan każdego pola różnic: ``{klucz: "zmienione"|"zgodne"|"brak"}``.
        Zwraca zamrożony ``stany_pol_snapshot`` gdy istnieje (po integracji baza
        = plik, więc live dałoby „zgodne"), inaczej live wyliczenie z
        ``POLA_ROZNIC`` (jednostka / email / tytuł / stopień / funkcja /
        stanowisko). Zasila filtr stanu pól i atrybuty ``data-diff-*``."""
        # Snapshoty sprzed dodania `data_od`/`data_do` nie mają tych kluczy —
        # dopełniamy je neutralnym „brak", żeby rekord nie znikał pod filtrem
        # nowego pola (≠ „wszystkie"). Import PRZED gałęzią (używany w obu).
        from import_pracownikow.roznice import POLA_ROZNIC

        if self.stany_pol_snapshot is not None:
            baza = {klucz: "brak" for klucz, _et, _ekstraktor in POLA_ROZNIC}
            return {**baza, **self.stany_pol_snapshot}

        return self.stany_pol_live()

    @property
    def ostrzezenie_email(self):
        """Komunikat o odrzuconym adresie e-mail (z
        ``dane_znormalizowane["ostrzeżenia"]``) albo ``None`` — renderowany w
        komórce e-mail porównywarki jako ``label alert``."""
        for o in (self.dane_znormalizowane or {}).get("ostrzeżenia") or []:
            if "e-mail" in o.lower():
                return o
        return None

    def _check_autor_needs_update(self, dane):
        """Sprawdza czy autor wymaga aktualizacji."""
        a = self.autor
        for klucz_danych, atrybut_autora in self.MAPPING_DANE_NA_AUTOR:
            v = dane.get(klucz_danych)
            if v is not None and str(v) != "" and getattr(a, atrybut_autora) != v:
                return True
        # Import USTAWIA tytuł, nigdy go nie kasuje (spójne z ``_integrate_autor``,
        # który ustawia ``a.tytul_id`` tylko przy ``self.tytul_id is not None``).
        # Bez tego guardu utytułowany autor z pustym/niedopasowanym tytułem dawał
        # ``zmiany_potrzebne=True`` + puste ``integrate()``.
        if self.tytul_id is not None and self.tytul_id != a.tytul_id:
            return True
        # Stopień służbowy — overwrite-if-different (mirror tytuł, spec §11.2).
        if self.stopien_id is not None and self.stopien_id != a.stopien_sluzbowy_id:
            return True
        return False

    def _check_autor_jednostka_needs_update(self, dane):
        """Sprawdza czy powiązanie autor-jednostka wymaga aktualizacji."""
        aj = self.autor_jednostka
        if aj is None:
            # Wiersz z odroczoną jednostką (jednostka=None) nie ma AJ do
            # zaktualizowania — nie ma też czego ustawić jako podstawowe miejsce
            # pracy. Guard przed dostępem do atrybutów None (checki niżej łapią
            # None dopiero przez short-circuit dane.get(...), a #4 primary nie).
            return False
        # §3.3a specu nadpisywania dat: przy fladze „nadpisuj daty" różnica
        # wobec ISTNIEJĄCEJ (niepustej) daty też wymaga integracji — bez
        # flagi liczy się, jak dotąd, wyłącznie wypełnienie NULL-a.
        nadpisywanie = self.parent.nadpisuj_daty_zatrudnienia
        plik_od, plik_do = self._plik_od(), self._plik_do()
        checks = [
            # #4: rozpoczęcie stemplujemy TYLKO gdy puste (data z pliku / importu)
            # — integracja potrzebna, gdy plik niesie datę, a AJ jej nie ma.
            dane.get("data_zatrudnienia") is not None and aj.rozpoczal_prace is None,
            # „data do" wstaw-tylko-gdy-pusta (§3): integracja potrzebna, gdy plik
            # niesie datę końca, a AJ jej nie ma. Różnicy wobec istniejącej NIE
            # nadpisujemy (pokazuje ją tylko porównywarka), więc tu jej nie liczymy.
            dane.get("data_końca_zatrudnienia") is not None
            and aj.zakonczyl_prace is None,
            self.funkcja_autora is not None and aj.funkcja != self.funkcja_autora,
            self.grupa_pracownicza is not None
            and aj.grupa_pracownicza != self.grupa_pracownicza,
            self.wymiar_etatu is not None and aj.wymiar_etatu != self.wymiar_etatu,
            self.podstawowe_miejsce_pracy is not None
            and self.podstawowe_miejsce_pracy != aj.podstawowe_miejsce_pracy,
            # #4: domyślnie import ustawia jednostkę autora jako podstawowe miejsce
            # pracy — integracja potrzebna, gdy AJ jeszcze nim nie jest, a plik nie
            # mówi jawnie „Podstawowe miejsce pracy"=NIE.
            self.podstawowe_miejsce_pracy is not False
            and not aj.podstawowe_miejsce_pracy,
            # Stanowisko dydaktyczne — overwrite-if-different (mirror funkcja).
            self.stanowisko_dydaktyczne_id is not None
            and aj.stanowisko_id != self.stanowisko_dydaktyczne_id,
            nadpisywanie
            and plik_od is not None
            and aj.rozpoczal_prace is not None
            and aj.rozpoczal_prace != plik_od,
            nadpisywanie
            and plik_do is not None
            and aj.zakonczyl_prace is not None
            and aj.zakonczyl_prace != plik_do,
        ]
        return any(checks)

    def check_if_integration_needed(self):
        dane = self.dane_bardziej_znormalizowane
        return self._check_autor_needs_update(
            dane
        ) or self._check_autor_jednostka_needs_update(dane)

    def _integrate_autor(self):
        dane = self.dane_znormalizowane
        a = self.autor

        def _spr(klucz_danych, atrybut_autora):
            v = dane.get(klucz_danych)
            if v is None or (str(v) == ""):
                return

            if getattr(a, atrybut_autora) != v:
                return True

        for klucz_danych, atrybut_autora in self.MAPPING_DANE_NA_AUTOR:
            if _spr(klucz_danych, atrybut_autora):
                self.log_zmian["autor"].append(
                    f"{atrybut_autora} -> {dane.get(klucz_danych)}"
                )
                setattr(a, atrybut_autora, dane.get(klucz_danych))

        self._ustaw_tytul_i_stopien_autora(a)

        try:
            a.save()
        except DataError as e:
            raise BPPDatabaseError(self.dane_z_xls, self, f"DataError {e}") from e

    def _ustaw_tytul_i_stopien_autora(self, a):
        """Ustawia tytuł naukowy i stopień służbowy na autorze
        (overwrite-if-different, spec §11.2) i loguje zmiany. Import USTAWIA,
        nigdy nie kasuje (guard is-not-None — spójne z ``_check_autor_needs_update``,
        które te same pola liczy do ``zmiany_potrzebne``)."""
        if self.tytul_id is not None and a.tytul_id != self.tytul_id:
            a.tytul_id = self.tytul_id
            self.log_zmian["autor"].append(
                f"tytuł naukowy -> {self.tytul.skrot if self.tytul_id else 'brak'}"
            )
        if self.stopien_id is not None and a.stopien_sluzbowy_id != self.stopien_id:
            a.stopien_sluzbowy_id = self.stopien_id
            self.log_zmian["autor"].append(
                "stopień służbowy -> "
                f"{self.stopien.skrot if self.stopien_id else 'brak'}"
            )

    def _integruj_daty_aj(self, aj, dane):
        """Ustawia daty zatrudnienia na powiązaniu z danych wiersza.

        Bez flagi „nadpisuj daty": „data od"/„data do" na ISTNIEJĄCYM AJ
        wypełniamy TYLKO gdy baza ma ``NULL`` a plik NIESIE datę (§3:
        „wypełnienie NULL") — istniejącej daty nie ruszamy; pusty plik →
        nic nie zmieniaj (§5). Fallback ``data zmian → dziś`` dla NOWEGO
        okresu stempluje materializacja (``integrate._materializuj_diff``).

        Z flagą ``parent.nadpisuj_daty_zatrudnienia`` (spec §3.3): datę
        różną od niepustej wartości w bazie NADPISUJEMY wartością z pliku
        (osobno „od" i „do"); puste komórki nadal niczego nie kasują.

        Zwraca ``True`` TYLKO gdy nadpisano niepustą wartość — sygnał dla
        pre-checku nakładania okresów; wypełnienia NULL-i zwracają
        ``False`` (idą dzisiejszą ścieżką, bez pre-checku)."""
        nadpisywanie = self.parent.nadpisuj_daty_zatrudnienia
        nadpisano = False

        plik_od = dane.get("data_zatrudnienia")
        if plik_od:
            if aj.rozpoczal_prace is None:
                aj.rozpoczal_prace = plik_od
                self.log_zmian["autor_jednostka"].append(
                    f"data rozpoczęcia pracy na {aj.rozpoczal_prace}"
                )
            elif nadpisywanie and aj.rozpoczal_prace != plik_od:
                self.log_zmian["autor_jednostka"].append(
                    f"data rozpoczęcia pracy: {aj.rozpoczal_prace} → "
                    f"{plik_od} (nadpisano z pliku)"
                )
                aj.rozpoczal_prace = plik_od
                nadpisano = True

        data_konca = dane.get("data_końca_zatrudnienia")
        if data_konca:
            if aj.zakonczyl_prace is None:
                aj.zakonczyl_prace = data_konca
                self.log_zmian["autor_jednostka"].append(
                    f"data końca zatrudnienia na {data_konca}"
                )
            elif nadpisywanie and aj.zakonczyl_prace != data_konca:
                self.log_zmian["autor_jednostka"].append(
                    f"data końca zatrudnienia: {aj.zakonczyl_prace} → "
                    f"{data_konca} (nadpisano z pliku)"
                )
                aj.zakonczyl_prace = data_konca
                nadpisano = True

        return nadpisano

    def _sprawdz_nakladanie_okresow(self, aj):
        """Pythonowe lustro constraintu
        ``bpp_autor_jednostka_okresy_bez_nakladan`` (bpp/models/autor.py):
        przedziały DOMKNIĘTE ``[od, do]``, ``zakonczyl_prace IS NULL`` =
        otwarty w prawo ``[od, ∞)``. Wołane TYLKO po nadpisaniu niepustej
        daty (flaga „nadpisuj daty") — naruszenie constraintu w bazie
        zatruwa transakcję i psuje izolację wiersza, więc kolizję łapiemy
        PRZED save (jak niezmiennik od<do wyżej)."""
        from bpp.models import Autor_Jednostka

        if aj.rozpoczal_prace is None:
            return
        od = aj.rozpoczal_prace
        do = aj.zakonczyl_prace or date.max
        koliduje = (
            Autor_Jednostka.objects.filter(
                autor_id=aj.autor_id,
                jednostka_id=aj.jednostka_id,
                rozpoczal_prace__isnull=False,
            )
            .exclude(pk=aj.pk)
            .filter(rozpoczal_prace__lte=do)
        )
        for inny in koliduje:
            if od <= (inny.zakonczyl_prace or date.max):
                raise BPPDatabaseError(
                    self.dane_z_xls,
                    self,
                    f"nadpisane daty ({od} – "
                    f"{aj.zakonczyl_prace or 'obecnie'}) nakładają się na "
                    f"inny okres zatrudnienia w tej jednostce "
                    f"({inny.rozpoczal_prace} – "
                    f"{inny.zakonczyl_prace or 'obecnie'})",
                )

    def _waliduj_daty_aj(self, aj, nadpisano_daty):
        """Walidacja dat AJ PRZED jakimkolwiek zapisem (wydzielona z
        ``_integrate_autor_jednostka``, żeby nie przekraczać limitu
        złożoności cyklomatycznej — obie walidacje i tak są ze sobą
        związane: obie muszą paść przed ``aj.save()`` niżej).

        Niezmiennik rozpoczal < zakonczyl walidujemy PRZED jakimkolwiek
        zapisem. Model.save() nie woła clean(), a
        ustaw_podstawowe_miejsce_pracy() w wołającej metodzie już utrwala
        aj (i zdejmuje flagę „podstawowe" z innych powiązań autora).
        Odwrócony zakres z XLS musi zostać odrzucony (BPPDatabaseError →
        izolacja wiersza) zanim cokolwiek trafi do bazy — inaczej
        przedwczesny save zderza się z DB-owym CHECK
        `poczatek_przed_koncem` (mig 0469) i daje nieizolowany
        CheckViolation. Reguły „koniec < dziś" celowo NIE egzekwujemy:
        import może nieść przyszłe (planowane) daty końca.

        Pre-check nakładania okresów (lustro ExclusionConstraint) wołamy
        TYLKO gdy nadpisano niepustą datę — patrz
        ``_sprawdz_nakladanie_okresow``."""
        if (
            aj.rozpoczal_prace is not None
            and aj.zakonczyl_prace is not None
            and aj.rozpoczal_prace >= aj.zakonczyl_prace
        ):
            raise BPPDatabaseError(
                self.dane_z_xls,
                self,
                f"data rozpoczęcia pracy ({aj.rozpoczal_prace}) jest późniejsza "
                f"lub równa dacie zakończenia ({aj.zakonczyl_prace})",
            )

        if nadpisano_daty:
            self._sprawdz_nakladanie_okresow(aj)

    def _integrate_autor_jednostka(self):
        aj = self.autor_jednostka
        if aj is None:
            # Ochrona: świeży okres mógł zostać scalony przez defragmentację i
            # bez ocalałego AJ (`_przepnij_aj_po_defragmentacji`). Dane zatrudnienia
            # niesie już scalony rekord — nie ma czego zapisywać.
            return
        dane = self.dane_bardziej_znormalizowane

        nadpisano_daty = self._integruj_daty_aj(aj, dane)
        self._waliduj_daty_aj(aj, nadpisano_daty)

        if self.funkcja_autora is not None and aj.funkcja != self.funkcja_autora:
            aj.funkcja = self.funkcja_autora
            self.log_zmian["autor_jednostka"].append(
                f"funkcja na {self.funkcja_autora}"
            )

        if (
            self.stanowisko_dydaktyczne_id is not None
            and aj.stanowisko_id != self.stanowisko_dydaktyczne_id
        ):
            aj.stanowisko_id = self.stanowisko_dydaktyczne_id
            self.log_zmian["autor_jednostka"].append(
                f"stanowisko dydaktyczne na {self.stanowisko_dydaktyczne}"
            )

        if (
            self.grupa_pracownicza is not None
            and aj.grupa_pracownicza != self.grupa_pracownicza
        ):
            aj.grupa_pracownicza = self.grupa_pracownicza
            self.log_zmian["autor_jednostka"].append(
                f"grupa_pracownicza na {self.grupa_pracownicza}"
            )

        if self.wymiar_etatu is not None and aj.wymiar_etatu != self.wymiar_etatu:
            aj.wymiar_etatu = self.wymiar_etatu
            self.log_zmian["autor_jednostka"].append(
                f"wymiar_etatu na {self.wymiar_etatu}"
            )

        # #4: domyślnie KAŻDY zaimportowany wiersz ustawia swoją jednostkę jako
        # podstawowe miejsce pracy autora — ustaw_podstawowe_miejsce_pracy()
        # (+ trigger) zdejmuje flagę z pozostałych AJ tego autora. Kolumna
        # „Podstawowe miejsce pracy"=NIE w pliku (self.podstawowe_miejsce_pracy is
        # False) wyłącza to dla danego wiersza; brak kolumny (None) = domyślnie TAK.
        if self.podstawowe_miejsce_pracy is False:
            if aj.podstawowe_miejsce_pracy is not False:
                aj.podstawowe_miejsce_pracy = False
                self.log_zmian["autor_jednostka"].append(
                    "podstawowe_miejsce_pracy -> nie"
                )
        elif not aj.podstawowe_miejsce_pracy:
            aj.ustaw_podstawowe_miejsce_pracy()
            self.log_zmian["autor_jednostka"].append("podstawowe_miejsce_pracy -> tak")

        aj.save()

    @transaction.atomic
    def integrate(self):
        assert self.zmiany_potrzebne
        # Zamroź stan pól ZANIM zmienimy bazę (potem live = „zgodne"). Tylko gdy
        # jeszcze nie zamrożony — pipeline `_integruj_wiersz` robi to PRZED
        # materializacją diffu (odroczone create'y), więc tu byłoby za późno.
        if self.stany_pol_snapshot is None:
            self.stany_pol_snapshot = self.stany_pol()
        self.log_zmian = {"autor": [], "autor_jednostka": []}
        # Historia autora w adminie (LogEntry + wersja). Autor wpisu:
        # właściciel importu (``jako_uzytkownik`` w ``run``) albo konto
        # systemowe.
        from bpp.wersjonowanie import zmiana_rekordu

        with zmiana_rekordu(None, self.autor, "") as zmiana:
            self._integrate_autor()
            self._przepnij_aj_po_defragmentacji()
            self._integrate_autor_jednostka()
            zmiany = self.log_zmian["autor"] + [
                f"zatrudnienie: {z}" for z in self.log_zmian["autor_jednostka"]
            ]
            zmiana.pomin = not zmiany
            zmiana.komentarz = (
                f"Import pracowników nr {self.parent_id}: {'; '.join(zmiany)}."
            )
        self.save()

    def _przepnij_aj_po_defragmentacji(self):
        """``_integrate_autor`` woła ``Autor.save()``, który defragmentuje okresy
        (``defragmentuj_jednostke`` scala nakładające/sąsiadujące/otwarte AJ).
        Świeżo utworzony okres, który okazał się sąsiadować z zamkniętym (edge:
        dzień po końcu poprzedniego), mógł zostać scalony i USUNIĘTY — dalszy
        ``aj.save()`` w ``_integrate_autor_jednostka`` rzuciłby wtedy
        ``DoesNotExist`` (easyaudit, PROPAGATE_EXCEPTIONS). Celujemy w ocalały
        aktywny/najświeższy AJ zamiast zapisywać skasowany rekord.

        Guard aktywny WYŁĄCZNIE dla wierszy, które utworzyły nowy okres
        (``_okres_swiezo_utworzony`` ustawia pipeline) — reszta nie płaci za
        dodatkowe zapytanie."""
        if not getattr(self, "_okres_swiezo_utworzony", False):
            return
        if self.autor_jednostka_id is None:
            return
        from bpp.models import Autor_Jednostka
        from import_pracownikow.okresy import _wybierz_aktywny_najswiezszy

        if Autor_Jednostka.objects.filter(pk=self.autor_jednostka_id).exists():
            return
        # Świeży okres scalony przez defragmentację — przepnij na ocalały AJ.
        # Netto NIE powstał nowy okres (dwa sąsiadujące zlały się w jeden), więc
        # sygnalizujemy to, by licznik `utworzono_nowych_okresow` nie skłamał
        # (audyt #3). Dane z pliku (funkcja/stanowisko) i tak trafią na ocalały,
        # ciągły okres — to spójne z semantyką defragmentacji.
        self._okres_scalony_po_defragmentacji = True
        self.autor_jednostka = _wybierz_aktywny_najswiezszy(
            list(
                Autor_Jednostka.objects.filter(
                    autor_id=self.autor_id, jednostka_id=self.jednostka_id
                )
            )
        )

    def sformatowany_log_zmian(self):
        # Renderuje WSZYSTKIE klucze audytu (#513 F1 / #508 M4). Faza integracji
        # zapisuje obok `autor`/`autor_jednostka` także `utworzono` (m.in. „nowy
        # autor: …"), `przepiecie` (raport przepięcia prac) i
        # `przepiecie_pominiete` — bez ich renderu utworzenie autora i
        # przepięcie dorobku były niewidoczne w jedynym widoku log_zmian po
        # integracji. `.get()` bo starsze rekordy mogą nie mieć niektórych kluczy.
        if self.log_zmian is None:
            return
        log = self.log_zmian

        if log.get("autor"):
            yield "Zmiany obiektu Autor: " + ", ".join(log["autor"])

        if log.get("autor_jednostka"):
            yield "Zmiany obiektu Autor_Jednostka: " + ", ".join(log["autor_jednostka"])

        if log.get("utworzono"):
            yield "Utworzono: " + ", ".join(log["utworzono"])

        if log.get("blad"):
            yield "Wiersz pominięty (błąd): " + ", ".join(log["blad"])

        przepiecie = log.get("przepiecie")
        if przepiecie:
            yield (
                f"Przepięto prace: {przepiecie.get('prace_ciagle', 0)} ciągłych, "
                f"{przepiecie.get('prace_zwarte', 0)} zwartych "
                f"z „{przepiecie.get('z', '?')}” do „{przepiecie.get('do', '?')}”."
            )

        if log.get("przepiecie_pominiete"):
            yield "Przepięcie pominięte: " + log["przepiecie_pominiete"]

    @property
    def log_zmian_lista(self):
        """Zmaterializowana lista opisów zmian (``sformatowany_log_zmian``) — do
        ekranu audytu (item 6). Pusta lista = wiersz nic nie zmienił (nie
        pokazujemy go w audycie)."""
        return list(self.sformatowany_log_zmian())
