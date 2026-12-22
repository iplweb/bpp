"""Dane demonstracyjne z kreatora pierwszego uruchomienia.

Kreator uruchamia ten sam generator co ``manage.py create_demo_data``
(``bpp.demo_data.orchestrator.run_create``), ale:

* tylko na PUSTEJ bazie (brak uczelni, autorów i publikacji) i tylko przed
  zakończeniem kreatora — to zastępuje podwójne potwierdzenie
  (``--yes-i-am-sure`` + ``--confirm-db``), które w konsoli chroni bazę
  produkcyjną. Warunek sprawdza i widok (pod blokadą wiersza, patrz
  ``rozpocznij_generowanie``), i worker tuż przed generowaniem;
* w tle — jako operacja liveops (worker Celery), bo generowanie trwa kilka
  minut; postęp ląduje w polach operacji, a strona kreatora go odpytuje;
* w skali instalatorów bpp-wsl/bpp-vm (200 autorów, 1000 + 500 prac), bez
  metryk ewaluacyjnych (generuje się je przyciskiem na ekranie metryk),
  z prefiksem „Demo — ” w nazwach i z opisami bibliograficznymi
  (``przelicz_opisy`` — odpowiednik ``denorm_flush`` z postępem) na końcu;
* po błędzie próbuje usunąć częściowo wygenerowane dane (manifest), żeby
  kreator mógł wrócić do pytania o dane demo.
"""

from __future__ import annotations

import io
import logging
import tempfile
import time
from datetime import timedelta
from pathlib import Path

from denorm import denorms
from denorm.conf import settings as denorm_settings
from denorm.models import DirtyInstance
from django.db import connection, transaction
from django.utils import timezone

from bpp.demo_data.themes.registry import THEMES
from bpp_setup_wizard.models import GenerowanieDanychDemo, KreatorDanychDemo

logger = logging.getLogger(__name__)

# Krótki opis każdego motywu ``create_demo_data --motyw`` dla ekranu wyboru.
# Test pilnuje, żeby każdy motyw z rejestru miał tu opis.
OPISY_MOTYWOW: dict[str, str] = {
    "realistyczny": (
        "Polska uczelnia z realistycznymi nazwiskami, czasopismami "
        "i tytułami prac. Najlepszy do pokazów i szkoleń."
    ),
    "mitologia": (
        "Bogowie, herosi i stwory mitologii greckiej, rzymskiej, "
        "słowiańskiej i nordyckiej."
    ),
    "trylogia": (
        "Trylogia Henryka Sienkiewicza — Ogniem i mieczem, Potop, Pan Wołodyjowski."
    ),
    "lalka": (
        "Lalka Bolesława Prusa — Wokulski, Rzecki, Łęccy i Warszawa epoki pozytywizmu."
    ),
    "pan-tadeusz": (
        "Pan Tadeusz Adama Mickiewicza — Soplicowo, zaścianek dobrzyński "
        "i ostatni zajazd na Litwie."
    ),
    "andersen": (
        "Baśnie Hansa Christiana Andersena — Królowa Śniegu, brzydkie kaczątko, "
        "nowe szaty cesarza."
    ),
    "dostojewski": (
        "Powieści Fiodora Dostojewskiego — Zbrodnia i kara, Bracia Karamazow, "
        "Idiota, Biesy."
    ),
    "guliwer": (
        "Podróże Guliwera Jonathana Swifta — Wielka Akademia w Lagado, Lilliput, "
        "Laputa i Brobdingnag."
    ),
    "verne": (
        "Powieści Juliusza Verne'a — Nautilus, podróż na Księżyc, wnętrze Ziemi "
        "i 80 dni dookoła świata."
    ),
    "fredro": (
        "Komedie Aleksandra Fredry — Zemsta, Śluby panieńskie, Pan Jowialski, "
        "Damy i huzary."
    ),
    "legendy": (
        "Legendy polskie — smok wawelski, Popiel, bazyliszek, Pan Twardowski "
        "i śpiący rycerze."
    ),
    "alicja": ("Alicja w Krainie Czarów i Po drugiej stronie lustra Lewisa Carrolla."),
    "miks": (
        "Wszystkie motywy fabularne naraz — największa różnorodność nazw i tytułów."
    ),
}

MOTYW_DOMYSLNY = "realistyczny"

# Skala jak w instalatorach bpp-wsl / bpp-vm (``bpp-ctl demo``: 200 autorów,
# 1000 + 500 prac) — kilka minut generowania. Pozostałe parametry =
# domyślne ``create_demo_data``.
PARAMETRY_GENERATORA: dict[str, int] = {
    "wydzialow": 10,
    "jednostek_na_wydzial": 5,
    "autorow": 200,
    "ile_ciaglych": 1000,
    "ile_zwartych": 500,
    "od_roku": 2020,
    "do_roku": 2026,
    "procent_z_dyscyplina": 80,
    "procent_z_subdyscyplina": 20,
    "procent_zmiana_dyscypliny": 10,
    "zrodel": 50,
    "wydawcow": 20,
    "batch_size": 500,
}

# Brak zmiany postępu przez tyle czasu = prawdopodobnie zatrzymany worker.
PROG_ZAWIESZENIA = timedelta(minutes=30)


class GenerowanieNiedozwolone(Exception):
    """Generowanie danych demo nie może wystartować (baza nie jest pusta,
    kreator zakończony)."""


class BladGenerowaniaDanychDemo(Exception):
    """Generator danych demo zakończył się błędem."""


def motywy() -> list[tuple[str, str, str]]:
    """(klucz, nazwa, opis) dla wszystkich motywów ``create_demo_data``,
    w kolejności jak ``--motyw`` (``sorted(THEMES)``), domyślny na początku."""
    klucze = sorted(THEMES)
    klucze.remove(MOTYW_DOMYSLNY)
    klucze.insert(0, MOTYW_DOMYSLNY)
    return [(k, THEMES[k].label, OPISY_MOTYWOW.get(k, "")) for k in klucze]


def baza_pusta() -> bool:
    """Czy w bazie nie ma jeszcze danych bibliograficznych.

    Słowniki (języki, typy, dyscypliny) i konta nie przeszkadzają — są na
    każdej świeżej instalacji.
    """
    from bpp.models import Autor, Uczelnia, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte

    return not any(
        model.objects.exists()
        for model in (Uczelnia, Autor, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte)
    )


def ostatnie_generowanie() -> GenerowanieDanychDemo | None:
    return GenerowanieDanychDemo.objects.order_by("-created_on").first()


def rozpocznij_generowanie(user, motyw: str) -> GenerowanieDanychDemo:
    """Utwórz operację generowania i zakolejkuj ją po commicie.

    Idempotentne wobec podwójnego kliknięcia, przeładowania i dwóch kart:
    pod blokadą wiersza ``KreatorDanychDemo`` sprawdzamy, czy generowanie
    już trwa — jeśli tak, zwracamy trwającą operację zamiast nowej.

    :raises GenerowanieNiedozwolone: kreator zakończony albo baza niepusta.
    """
    from first_run_wizard.models import FirstRunWizardState

    if motyw not in THEMES:
        raise GenerowanieNiedozwolone(f"Nieznany motyw danych demo: {motyw!r}.")

    with transaction.atomic():
        KreatorDanychDemo.zablokuj()
        ostatnie = ostatnie_generowanie()
        if ostatnie is not None and ostatnie.w_toku:
            return ostatnie
        if FirstRunWizardState.is_completed():
            raise GenerowanieNiedozwolone(
                "Kreator pierwszego uruchomienia został już zakończony."
            )
        if not baza_pusta():
            raise GenerowanieNiedozwolone(
                "W bazie są już dane (uczelnia, autorzy albo publikacje). "
                "Dane demo można wygenerować tylko na pustej bazie."
            )
        operacja = GenerowanieDanychDemo.objects.create(
            owner=user,
            motyw=motyw,
            status_text="Oczekiwanie na uruchomienie…",
        )
        transaction.on_commit(operacja.enqueue)
    return operacja


# --------------------------------------------------------------------------
# Postęp
# --------------------------------------------------------------------------

# Etapy generatora rozpoznawane po początku opisu paska (``desc`` w
# ``make_progress``), w kolejności wykonywania: (prefiksy, etykieta, waga).
# Wagi z grubsza odpowiadają czasowi etapu w skali kreatora (pomiar na świeżej
# bazie: 593 s, z tego punkty 506 s, liczba N i historia 73 s).
ETAPY_GENERATORA: list[tuple[tuple[str, ...], str, int]] = [
    (("Wydziały", "Jednostki"), "Struktura uczelni", 1),
    (("Autor",), "Autorzy", 1),
    (
        ("Źródła", "Wydawcy", "Punktacja", "Dyscypliny źródeł", "Poziomy"),
        "Czasopisma i wydawcy",
        1,
    ),
    (("Wydawnictwa ciągłe", "WC "), "Artykuły w czasopismach", 2),
    (("WZ ",), "Książki i rozdziały", 1),
    (("Streszczenia", "Zgłoszenia"), "Streszczenia i zgłoszenia publikacji", 1),
    (
        (
            "Prace",
            "Patenty",
            "Konferencje",
            "Serie",
            "Granty",
            "Organy",
            "Nagrody",
            "Dwudyscyplinowcy",
            "Brudy",
        ),
        "Rzadsze typy rekordów",
        1,
    ),
    (("PBN",), "Dane PBN", 1),
    # WC i WZ osobno: wspólny etap stałby na końcu przez całe WZ.
    (("Punkty/sloty WC",), "Przeliczanie punktów i slotów", 55),
    (("Punkty/sloty WZ",), "Przeliczanie punktów i slotów", 29),
    (("Liczba N",), "Liczba N", 5),
    (("Historia",), "Historia rekordów", 7),
]
_SUMA_WAG = sum(waga for _, _, waga in ETAPY_GENERATORA)

# Przedziały paska postępu (w procentach) dla kroków generowania. Opisy
# bibliograficzne mają własny pasek (``PostepOpisow``), więc ten kończy się
# na 100%, gdy generator skończy pracę.
PROCENT_SLOWNIKI = 1
PROCENT_GENERATOR_OD = 3
PROCENT_GENERATOR_DO = 99


class RaportPostepu:
    """Zapisuje postęp do operacji (dla strony kreatora) i wysyła go przez
    liveops (``p``). Zapis do bazy najwyżej raz na ``MIN_ODSTEP`` sekund,
    chyba że zaczyna się nowy krok."""

    MIN_ODSTEP = 1.0

    def __init__(self, operacja: GenerowanieDanychDemo, p) -> None:
        self.operacja = operacja
        self.p = p
        self.procent = 0
        self.tekst = ""
        self._ostatni_zapis = 0.0
        self._etap = -1

    def ustaw(self, procent: float, tekst: str, *, wymus: bool = False, **pola) -> None:
        """``pola`` — dodatkowe pola operacji zapisywane razem z postępem."""
        # Pasek nigdy się nie cofa (etapy o nieznanym opisie, zaokrąglenia).
        self.procent = max(self.procent, min(100, int(procent)))
        self.tekst = tekst
        teraz = time.monotonic()
        if not wymus and teraz - self._ostatni_zapis < self.MIN_ODSTEP:
            return
        self._ostatni_zapis = teraz
        GenerowanieDanychDemo.objects.filter(pk=self.operacja.pk).update(
            percent=self.procent,
            status_text=self.tekst[:255],
            postep_zaktualizowano=timezone.now(),
            **pola,
        )
        self.p.status(self.tekst)
        self.p.percent(self.procent)

    def pasek(self, desc: str, n: int, total: int | None) -> None:
        """Obserwator ``bpp.demo_data.progress.obserwuj_postep``."""
        idx = next(
            (
                i
                for i, (prefiksy, _, _) in enumerate(ETAPY_GENERATORA)
                if desc.startswith(prefiksy)
            ),
            None,
        )
        nowy_etap = idx is not None and idx > self._etap
        if nowy_etap:
            self._etap = idx
        if idx is None or idx < self._etap:
            # Pasek spoza tabeli albo z wcześniejszego etapu — tylko opis.
            self.ustaw(self.procent, desc)
            return

        _, etykieta, waga = ETAPY_GENERATORA[idx]
        przed = sum(w for _, _, w in ETAPY_GENERATORA[:idx])
        ulamek = n / total if total else 0
        zakres = PROCENT_GENERATOR_DO - PROCENT_GENERATOR_OD
        procent = PROCENT_GENERATOR_OD + zakres * (przed + waga * ulamek) / _SUMA_WAG
        tekst = etykieta if desc in etykieta else f"{etykieta} — {desc}"
        if total and total > 1:
            tekst += f" ({n}/{total})"
        self.ustaw(procent, tekst, wymus=nowy_etap)


class PostepOpisow:
    """Drugi pasek: ile z ilu obiektów zostało do przeliczenia.

    Liczymy to, co ZOSTAŁO w kolejce denorm, a nie to, co sami przeliczyliśmy:
    tę samą kolejkę opróżnia równolegle worker Celery (usługa denorm-queue).
    Przeliczanie jednego obiektu może dopisać do kolejki inne — wtedy rośnie
    liczba „razem”, ale pasek się nie cofa i nie przekracza 100%.
    """

    TEKST = "Opisy bibliograficzne"

    def __init__(self, raport: RaportPostepu) -> None:
        self.raport = raport
        self.razem = 0
        self.zrobione = 0
        self.procent = 0

    def ustaw(self, zostalo: int, *, wymus: bool = False) -> None:
        self.zrobione = max(self.zrobione, self.razem - zostalo)
        self.razem = max(self.razem, self.zrobione + zostalo)
        if zostalo == 0:
            procent = 100
        else:
            # Przed opróżnieniem kolejki najwyżej 99%.
            procent = min(99, 100 * self.zrobione // self.razem)
        self.procent = max(self.procent, procent)
        self.raport.ustaw(
            100,
            f"{self.TEKST} — zostało {zostalo} z {self.razem}",
            wymus=wymus,
            opisy_razem=self.razem,
            opisy_zostalo=zostalo,
            opisy_procent=self.procent,
        )


class WyjscieGeneratora(io.TextIOBase):
    """``stdout`` dla generatora: zbiera tekst (do komunikatu błędu)
    i przekazuje pełne linie do logu workera."""

    def __init__(self) -> None:
        super().__init__()
        self._bufor: list[str] = []
        self._linia = ""

    def write(self, s: str) -> int:
        self._bufor.append(s)
        self._linia += s
        *pelne, self._linia = self._linia.split("\n")
        for linia in pelne:
            if linia.strip():
                logger.info("dane demo: %s", linia)
        return len(s)

    def ostatnie_linie(self, ile: int = 10) -> str:
        linie = [li for li in "".join(self._bufor).splitlines() if li.strip()]
        return "\n".join(linie[-ile:])


# --------------------------------------------------------------------------
# Generowanie (worker)
# --------------------------------------------------------------------------


def generuj_dane_demo(operacja: GenerowanieDanychDemo, p) -> None:
    """Treść ``GenerowanieDanychDemo.run`` — wykonywana przez worker."""
    from bpp.demo_data.default_dyscypliny import seed_default_dyscypliny
    from bpp.demo_data.preflight import check_required
    from bpp.demo_data.progress import obserwuj_postep

    przejeta = GenerowanieDanychDemo.objects.filter(
        pk=operacja.pk, przejete=False
    ).update(przejete=True)
    if not przejeta:
        raise BladGenerowaniaDanychDemo(
            "To generowanie danych demo zostało już uruchomione — pomijam "
            "powtórzone zadanie."
        )
    if not baza_pusta():
        raise BladGenerowaniaDanychDemo(
            "W bazie są już dane — danych demo nie generuję (dozwolone tylko "
            "na pustej bazie)."
        )

    manifest = Path(tempfile.gettempdir()) / f"bpp_dane_demo_{operacja.pk}.json"
    operacja.manifest = str(manifest)
    operacja.save(update_fields=["manifest"])

    raport = RaportPostepu(operacja, p)
    wyjscie = WyjscieGeneratora()
    try:
        raport.ustaw(PROCENT_SLOWNIKI, "Słownik dyscyplin naukowych", wymus=True)
        seed_default_dyscypliny(stdout=wyjscie)
        brakujace = check_required()
        if brakujace:
            raise BladGenerowaniaDanychDemo(
                "Brakuje słowników wymaganych przez generator: "
                + ", ".join(label for label, _ in brakujace)
            )

        raport.ustaw(PROCENT_GENERATOR_OD, "Uczelnia i struktura", wymus=True)
        with obserwuj_postep(raport.pasek):
            _uruchom_generator(operacja, manifest, wyjscie)

        przelicz_opisy(raport)
    except Exception:
        logger.exception(
            "Generowanie danych demo %s nie powiodło się; ostatnie komunikaty:\n%s",
            operacja.pk,
            wyjscie.ostatnie_linie(),
        )
        _usun_czesciowe_dane(operacja, manifest, wyjscie)
        raise

    raport.ustaw(100, "Dane demo gotowe", wymus=True)


def _obiekty_do_przeliczenia():
    """Różne obiekty w kolejce denorm (obiekt miewa po kilka znaczników)."""
    return DirtyInstance.objects.values_list("content_type_id", "object_id").distinct()


# Odstęp między przebiegami, gdy kolejka nie jest jeszcze pusta — pozostałe
# obiekty przelicza wtedy zwykle worker (``flush_single`` pomija zablokowane).
ODSTEP_PRZEBIEGOW = 1.0


def przelicz_opisy(raport: RaportPostepu) -> None:
    """Odpowiednik ``denorm_flush`` (``denorms.flush``) z postępem.

    Każdy ``flush_single`` to osobna, zatwierdzana od razu transakcja, a postęp
    zapisujemy między nimi — strona kreatora widzi go na bieżąco. Tak jak
    ``flush`` robimy przebiegi do opróżnienia kolejki, najwyżej
    ``DENORM_MAX_FLUSH_PASSES``.
    """
    postep = PostepOpisow(raport)
    postep.ustaw(_obiekty_do_przeliczenia().count(), wymus=True)

    ostatnio = time.monotonic()
    for przebieg in range(denorm_settings.DENORM_MAX_FLUSH_PASSES):
        obiekty = list(_obiekty_do_przeliczenia())
        if not obiekty:
            break
        if przebieg:
            time.sleep(ODSTEP_PRZEBIEGOW)
        for content_type_id, object_id in obiekty:
            denorms.flush_single(content_type_id, object_id)
            teraz = time.monotonic()
            if teraz - ostatnio >= raport.MIN_ODSTEP:
                ostatnio = teraz
                postep.ustaw(_obiekty_do_przeliczenia().count(), wymus=True)

    zostalo = _obiekty_do_przeliczenia().count()
    if zostalo:
        # Tak samo kończy ``denorms.flush``: znaczniki zostają w kolejce
        # (dokończy ją denorm-queue), danych demo z tego powodu nie kasujemy.
        logger.error(
            "Dane demo: po %s przebiegach zostało %s obiektów do przeliczenia "
            "(znaczniki denorm zostają w kolejce).",
            denorm_settings.DENORM_MAX_FLUSH_PASSES,
            zostalo,
        )
    postep.ustaw(zostalo, wymus=True)


def _uruchom_generator(
    operacja: GenerowanieDanychDemo, manifest: Path, wyjscie: WyjscieGeneratora
) -> None:
    from bpp.demo_data.orchestrator import CreateOptions, run_create

    nazwa_bazy = connection.settings_dict["NAME"]
    opts = CreateOptions(
        **PARAMETRY_GENERATORA,
        seed=None,
        manifest_out=manifest,
        # Pusta baza sprawdzona pod blokadą w widoku i ponownie w workerze —
        # odpowiednik ``--yes-i-am-sure --confirm-db <baza>`` z konsoli.
        yes_i_am_sure=True,
        confirm_db=nazwa_bazy,
        motyw=operacja.motyw,
        disable_progress=True,
        uzytkownik=operacja.owner.username,
        bez_metryk=True,
    )
    try:
        run_create(opts, stdin=io.StringIO(), stdout=wyjscie)
    except SystemExit as e:
        # Preflight / potwierdzenie w run_create kończą komendę przez
        # SystemExit — w workerze zamieniamy to na zwykły błąd operacji.
        raise BladGenerowaniaDanychDemo(
            "Generator danych demo przerwał pracę:\n" + wyjscie.ostatnie_linie()
        ) from e


def _usun_czesciowe_dane(
    operacja: GenerowanieDanychDemo, manifest: Path, wyjscie: WyjscieGeneratora
) -> None:
    """Po błędzie: usuń to, co generator zdążył zapisać (wg manifestu)."""
    from bpp.demo_data.orchestrator import CleanupOptions, run_cleanup

    if manifest.exists():
        try:
            run_cleanup(
                CleanupOptions(
                    manifest=manifest,
                    yes_i_am_sure=True,
                    confirm_db=connection.settings_dict["NAME"],
                    disable_progress=True,
                ),
                stdin=io.StringIO(),
                stdout=wyjscie,
            )
        except (Exception, SystemExit):
            # Sprzątanie jest „najlepszym wysiłkiem” — pierwotny błąd
            # generowania i tak leci dalej; stan bazy opisuje dane_usuniete.
            # Polecenie naprawy trafia do logu (czyta go administrator
            # serwera), nie do kreatora w przeglądarce.
            logger.exception(
                "Nie udało się usunąć częściowych danych demo (manifest %s). "
                "Ręcznie: python src/manage.py cleanup_demo_data --manifest %s "
                "--yes-i-am-sure --confirm-db %s",
                manifest,
                manifest,
                connection.settings_dict["NAME"],
            )
    operacja.dane_usuniete = baza_pusta()
    operacja.save(update_fields=["dane_usuniete"])
