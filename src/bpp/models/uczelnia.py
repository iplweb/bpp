"""
Struktura uczelni.
"""

from decimal import Decimal
from typing import Union

from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.validators import (
    MaxValueValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import models, transaction
from django.db.models import Max, URLField
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.urls.base import reverse
from tinymce.models import HTMLField

from bpp.liczniki_strony_glownej import LICZNIKI_CHOICES
from bpp.models import ModelZAdnotacjami, NazwaISkrot
from bpp.models.abstract import ModelZPBN_ID, NazwaAngielska, NazwaWDopelniaczu
from bpp.models.soft_delete import BppSoftDeleteManager, BppSoftDeleteSlownikMixin
from bpp.util.pamiec_zadania import zapamietaj

from .. import const
from ..util import safe_opis_html, sanityzuj_jesli_html, year_last_month
from .uczelnia_mixins import (  # noqa: F401 — część nazw to stary adres importu
    KSZTALTY_LOGO,
    GrupaApiV1,
    TypZnaczkaAltmetric,
    UczelniaDomenaMixin,
    UczelniaIntegracjeMixin,
    UczelniaPrezentacjaMixin,
    UczelniaStrukturaMixin,
    UczelniaWygladMixin,
    WygladPlumX,
)

# Orientacja kartki wydruku — wartości to słowa kluczowe CSS ``@page size``
# i jednocześnie wartości parametru ``orientacja`` eksportu DOCX. Pusta
# wartość = bez ``size`` w ``@page``: orientację wybiera się w oknie drukowania
# przeglądarki (zachowanie sprzed FD#444).
ORIENTACJA_WYDRUKU_PRZEGLADARKA = ""
ORIENTACJA_WYDRUKU_PIONOWA = "portrait"
ORIENTACJA_WYDRUKU_POZIOMA = "landscape"
ORIENTACJE_WYDRUKU = (ORIENTACJA_WYDRUKU_PIONOWA, ORIENTACJA_WYDRUKU_POZIOMA)
ORIENTACJA_WYDRUKU_CHOICES = [
    (ORIENTACJA_WYDRUKU_PRZEGLADARKA, "wybór w oknie drukowania"),
    (ORIENTACJA_WYDRUKU_PIONOWA, "pionowa (portret)"),
    (ORIENTACJA_WYDRUKU_POZIOMA, "pozioma (pejzaż)"),
]

WYDRUK_MARGINES_HELP_TEXT = (
    "Margines kartki na wydrukach stron serwisu (także PDF zapisany "
    "z przeglądarki) i w eksporcie DOCX wyników wyszukiwania. Podaj liczbę "
    "z jednostką, np. 2cm, 15mm, 0.5cm (kropka, nie przecinek). Mniejszy "
    "margines = szerszy tekst na kartce; 0.5cm odpowiada wyglądowi wydruków "
    "sprzed września 2026."
)


def ustaw_uczelnie_zadania(request, uczelnia):
    """Zapamiętaj uczelnię ustaloną dla żądania: na ``request`` (dla
    ``get_for_request``) i w pamięci żądania (dla odczytów bez dostępu do
    requestu, np. ``Jednostka.__str__``) — bez osobnych zapytań."""
    request._uczelnia = uczelnia
    # ``getattr`` — testy podstawiają tu atrapy bez ``pk``.
    pk = getattr(uczelnia, "pk", None)
    if pk is not None:
        zapamietaj(("uczelnia", pk), lambda: uczelnia)


class UczelniaManager(BppSoftDeleteManager):
    # Multi-hosted: NIE MA „uczelni domyślnej". Realne stany systemu to:
    # brak uczelni (pusta baza / setup_wizard), jedna uczelnia (zwykle) albo
    # wiele uczelni (1 instalacja, kilka uczelni). Uczelnię ustala się z
    # requestu (domena → Site → Uczelnia). Gdy się NIE DA, jedyny dozwolony
    # fallback to „jedyna-albo-None"/„jedyna-albo-fail" — NIGDY zgadywanie
    # pierwszej-z-brzegu (to był footgun ``get_default()``, usunięty).
    #
    # UWAGA przy merge z dev: dev przywrócił ``get_default``/``_get_default``
    # z DeprecationWarning (8c6eb3efd). W tej gałęzi get_default NIE WRACA —
    # guard test ``test_get_default_usuniete_na_trwale`` tego pilnuje. Wołający
    # mają używać ``get_for_request`` / ``get_single_uczelnia_or_{none,fail}``.

    def get_single_uczelnia_or_none(self):
        """Jedyna uczelnia w systemie albo ``None`` (gdy 0 lub >1).

        Dla kontekstów, w których brak jednoznacznej uczelni jest dopuszczalny
        (request bez dopasowanej domeny, testy). NIE zgaduje, NIE rzuca.
        """
        try:
            return self.get()
        except (self.model.DoesNotExist, self.model.MultipleObjectsReturned):
            return None

    def get_single_uczelnia_or_fail(self):
        """Jedyna uczelnia w systemie albo GŁOŚNY błąd (gdy 0 lub >1).

        Dla kontekstów, które MUSZĄ mieć dokładnie jedną uczelnię (CLI,
        zadania w tle) i wolą paść czytelnie niż działać na ``None``. Przy >1
        rzuca ``MultipleObjectsReturned`` z komunikatem; przy 0 propaguje
        ``DoesNotExist``.
        """
        try:
            return self.get()
        except self.model.MultipleObjectsReturned as e:
            raise self.model.MultipleObjectsReturned(
                "Nie ustalono uczelni z requestu/site, a w systemie jest "
                "więcej niż jedna uczelnia — nie ma 'uczelni domyślnej'. "
                "Skonfiguruj mapowanie domena→Site→Uczelnia albo przekaż "
                "uczelnię jawnie."
            ) from e

    def _site_dla_requestu(self, request):
        """Site dla requestu: host → ``Site.domain``, potem ``SITE_ID``.

        Kolejność jak ``SiteResolutionMiddleware`` (host-first) — celowo NIE
        ``django.contrib.sites.shortcuts.get_current_site``, bo ono
        priorytetyzuje ``SITE_ID`` (założenie single-site). Zwraca ``Site``
        albo ``None``.
        """
        from django.conf import settings
        from django.contrib.sites.models import Site

        # Niektórzy wołający (warstwa modelu/CBV bez requestu, mocki w testach)
        # przekazują None lub obiekt bez ``get_host`` — wtedy nie ma domeny do
        # rozstrzygnięcia (→ uczelnia_dla_site(None) → jedyna-albo-None).
        if request is None or not hasattr(request, "get_host"):
            return None

        hostname = request.get_host().split(":")[0]
        try:
            return Site.objects.get(domain=hostname)
        except Site.DoesNotExist:
            site_id = getattr(settings, "SITE_ID", None)
            if site_id is None:
                return None
            try:
                return Site.objects.get(pk=site_id)
            except Site.DoesNotExist:
                return None

    def get_for_site(self, site) -> Union["Uczelnia", None]:
        """Uczelnia powiązana z danym ``Site``, albo ``None``.

        ``site is None`` → ``None`` (NIE uczelnia domyślna). Site bez
        powiązanej uczelni (rozłączony OneToOne) → ``None``.
        """
        if site is None:
            return None
        try:
            uczelnia = site.uczelnia
        except ObjectDoesNotExist:
            return None
        # Odwrotny OneToOne idzie przez ``_base_manager`` (widzi kosz) —
        # uczelnia w koszu nie obsługuje swojej domeny.
        if uczelnia.deleted_at is not None:
            return None
        return uczelnia

    def uczelnia_dla_site(self, site):
        """Uczelnia dla Site, a gdy się nie da — jedyna-albo-None.

        Wspólny rdzeń dla ``get_for_request`` i ``SiteResolutionMiddleware``:
        Site → Uczelnia; brak Site / Site bez uczelni → spróbuj jedynej
        uczelni (0 lub >1 → ``None``, bez zgadywania).
        """
        uczelnia = self.get_for_site(site)
        if uczelnia is None:
            uczelnia = self.get_single_uczelnia_or_none()
        return uczelnia

    def get_for_request(self, request):
        # 1. Cache ustawiony przez SiteResolutionMiddleware.
        if request is not None and hasattr(request, "_uczelnia"):
            return request._uczelnia
        # 2. Domena → Site → Uczelnia; gdy się nie da → jedyna-albo-None.
        #    GWARANCJA: NIGDY nie rzuca — pusta baza + setup_wizard muszą
        #    działać bez uczelni (uczelnia = None). Wołający bez requestu
        #    przekazują None (warstwa modelu/CBV) — też obsłużone.
        uczelnia = self.uczelnia_dla_site(self._site_dla_requestu(request))
        if request is not None:
            ustaw_uczelnie_zadania(request, uczelnia)
        return uczelnia

    def get_for_pbn_background(self, uczelnia_id) -> "Uczelnia":
        """Resolwer uczelni dla PBN-owych zadań w tle (Celery, kolejki).

        W instalacji multi-hosted KAŻDY entrypoint (widok) zna konkretną
        uczelnię z requestu (``get_for_request``) i MUSI przekazać jej
        ``pk`` do zadania. Brak ``uczelnia_id`` to błąd programistyczny —
        świadomie NIE robimy fallbacku do „uczelni domyślnej" (taki byt nie
        istnieje), bo wybrałby pierwszą-z-brzegu uczelnię, która może nie
        mieć skonfigurowanego PBN (to było źródłem błędu ``403 token
        aplikacji null``).

        :raises ValueError: gdy ``uczelnia_id`` jest ``None``.
        :raises Uczelnia.DoesNotExist: gdy uczelnia o danym id nie istnieje.
        """
        if uczelnia_id is None:
            raise ValueError(
                "Operacja PBN w tle wymaga jawnego uczelnia_id — w trybie "
                "multi-hosted nie ma fallbacku do uczelni domyślnej. "
                "Entrypoint (widok) musi przekazać id uczelni z requestu."
            )
        return self.get(pk=uczelnia_id)

    def do_roku_default(self=None, request=None):
        # Cienki delegator do funkcji modułowej `do_roku_default` (niżej).
        # Trzymany dla zgodności z `Uczelnia.objects.do_roku_default` używanym
        # jako `initial=` w formularzach raportów i w testach.
        return do_roku_default(request=request)


def do_roku_default(request=None):
    """Domyślna wartość `do_roku` dla formularzy raportów oraz pola modelu
    `RaportSlotowUczelnia.do_roku`.

    Funkcja MODUŁOWA (nie metoda managera) celowo: default pola modelu musi
    być stabilnie serializowalny w migracjach. Wcześniej był to bound-method
    instancji managera (`Uczelnia.objects.do_roku_default`), który Django
    serializował jako wersję unbound — nigdy nie równą wersji z modelu, przez
    co `makemigrations` w nieskończoność wykrywał „zmianę" pola (wieczny
    drift). Bez `self` działa zarówno serializowalnie, jak i w runtime
    (zwraca prawdziwy rok, nie None).
    """
    # Multi-hosted: uczelnię bierzemy z requestu (gdy podany), NIE z „domyślnej"
    # (taki byt nie istnieje). Bez requestu (initial pola, migracja, CLI) →
    # jedyna-albo-None (single-install respektuje swoją metoda_do_roku; przy
    # 0/>1 → None → year_last_month). Bez zgadywania pierwszej-z-brzegu.
    uczelnia = getattr(request, "_uczelnia", None)
    if uczelnia is None:
        uczelnia = Uczelnia.objects.get_single_uczelnia_or_none()
    if (
        uczelnia is None
        or uczelnia.metoda_do_roku_formularze
        == const.DO_STYCZNIA_POPRZEDNI_POTEM_OBECNY
    ):
        return year_last_month()
    if uczelnia.metoda_do_roku_formularze == const.NAJWIEKSZY_REKORD:
        from bpp.models.cache import Rekord

        return Rekord.objects.all().aggregate(Max("rok"))["rok__max"]
    raise NotImplementedError


class Uczelnia(
    UczelniaDomenaMixin,
    UczelniaWygladMixin,
    UczelniaStrukturaMixin,
    UczelniaPrezentacjaMixin,
    UczelniaIntegracjeMixin,
    BppSoftDeleteSlownikMixin,
    ModelZAdnotacjami,
    ModelZPBN_ID,
    NazwaISkrot,
    NazwaAngielska,
    NazwaWDopelniaczu,
):
    """Uczelnia (tenant). Kosz: tylko uczelnia bez jednostek
    i bez użytkowników z dostępem do niej; konfiguracja, dane wyliczane
    i logi zostają przy niej (``pomijane_relacje_kosza``).

    Uczelnia w koszu NIE obsługuje swojej domeny (``get_for_site``), ale
    dalej trzyma ``site`` (OneToOne NOT NULL) — żeby podpiąć domenę pod inną
    uczelnię, trzeba ją najpierw usunąć trwale z kosza.
    """

    pomijane_relacje_kosza = frozenset(
        {
            "import_pracownikow.ImportPracownikow.uczelnia",
            "import_pracownikow.ProfilMapowania.uczelnia",
            "bpp.Cache_Punktacja_Dyscypliny.uczelnia",
            "bpp.Ukryj_Status_Korekty.uczelnia",
            "pbn_api.OsobaZInstytucji.uczelnia",
            "pbn_api.OswiadczenieInstytucji.uczelnia",
            "pbn_api.PublikacjaInstytucji.uczelnia",
            "pbn_api.PublikacjaInstytucji_V2.uczelnia",
            "pbn_api.SentData.uczelnia",
            "cerif_export.OdpietaPrzynaleznosc.uczelnia",
            "dspace_api.Mapowanie_DSpace.uczelnia",
            "dspace_api.Mapowanie_Pola_DSpace.uczelnia",
            "dspace_api.Regula_Kolekcji_DSpace.uczelnia",
            "dspace_api.Przeliczenie_Kolekcji_DSpace.uczelnia",
            "dspace_api.Rejestr_Pol_DSpace.uczelnia",
            "dspace_api.SentToDSpace.uczelnia",
            "dspace_api.Odpowiednik_DSpace.uczelnia",
            "dspace_api.Dopasowanie_DSpace.uczelnia",
            "pbn_export_queue.PBN_Export_Queue.uczelnia",
            # Tokeny PBN użytkowników: po przywróceniu z kosza nadal ważne,
            # twarde usunięcie uczelni kasuje je kaskadowo.
            "bpp.PBNTokenUzytkownika.uczelnia",
            "nowe_raporty.DefinicjaRaportu_uczelnie.uczelnia",
            # FD#706: zakres indeksu autorów — konfiguracja przy uczelni
            # (także wpisy innych uczelni wskazujące na tę).
            "bpp.Uczelnia_indeks_autorow_uczelnie.from_uczelnia",
            "bpp.Uczelnia_indeks_autorow_uczelnie.to_uczelnia",
            "bpp.Uczelnia_indeks_autorow_obce_uczelnie.from_uczelnia",
            "bpp.Uczelnia_indeks_autorow_obce_uczelnie.to_uczelnia",
            "ewaluacja_liczba_n.LiczbaNDlaUczelni.uczelnia",
            "ewaluacja_liczba_n.IloscUdzialowDlaAutoraZaRok.uczelnia",
            "ewaluacja_liczba_n.IloscUdzialowDlaAutoraZaCalosc.uczelnia",
            "ewaluacja_liczba_n.DyscyplinaNieRaportowana.uczelnia",
            "ewaluacja_metryki.MetrykaAutora.uczelnia",
            "ewaluacja_metryki.StatusGenerowania.uczelnia",
            "ewaluacja_optymalizacja.DisciplineSwapOpportunity.uczelnia",
            "ewaluacja_optymalizacja.OptimizationRun.uczelnia",
            "ewaluacja_optymalizacja.StatusOptymalizacjiBulk.uczelnia",
            "ewaluacja_optymalizacja.StatusPrzegladarkaRecalc.uczelnia",
            "ewaluacja_optymalizacja.UnpinningOpportunity.uczelnia",
            "import_polon.ImportPlikuPolon.uczelnia",
            "importer_publikacji.ImportSession.uczelnia",
            "importer_publikacji.MultipleWorksImport.uczelnia",
        }
    )

    # Nowe pola dodawaj tutaj, na końcu listy, albo — gdy dotyczą tematu
    # któregoś mixinu — w ``uczelnia_mixins/``.
    przydzielaj_1_slot_gdy_udzial_mniejszy = models.BooleanField(
        "Przydzielaj 1 slot gdy udziały za 4 lata mniejsze",
        default=False,
        help_text="""Jeżeli zaznaczone, system będzie przydzielać 1 slot dla autorów, którzy za 4 lata ewaluacji"
                  mieliby mieć mniej, niż 1 slot. Obowiązuje zarówno dla artykułów jak i dla monografii. Zatem,
                  jeżeli ktoś za 4 lata ewaluacji będzie miał zdać 0.8 slota, to gdy ta flaga jest zaznaczona to
                  system zwiększy to do 1 slota za artykuły oraz do 1 slota za monografie. Jeżeli ta flaga jest
                  nie zaznaczona, to system policzy takiej osobie 0.8 slota za artykuły i 0.4 slota za monografie. """,
    )

    class DeklaracjaDostepnosciChoices(models.IntegerChoices):
        NIE_POKAZUJ = 0, "nie pokazuj"
        ZEWNETRZNY_URL = 1, "zewnętrzny adres URL"
        TEKST = 2, "tekst na podstronie serwisu BPP"

    pokazuj_deklaracje_dostepnosci = models.PositiveSmallIntegerField(
        choices=DeklaracjaDostepnosciChoices.choices,
        default=DeklaracjaDostepnosciChoices.NIE_POKAZUJ,
    )

    # FD#706: zakres indeksu autorów (Przeglądanie ➡ Autorzy) — wprost,
    # z listą uczelni, bo na serwerze z kilkoma uczelniami (federacja)
    # „autor obcy” jednej uczelni bywa pracownikiem drugiej.
    indeks_autorow_uczelnie = models.ManyToManyField(
        "self",
        symmetrical=False,
        related_name="+",
        blank=True,
        verbose_name="W indeksie autorów pokazuj pracowników jednostek uczelni",
        help_text="""Autor jest pokazywany, gdy jest lub był przypisany do
        jednostki zaznaczonej uczelni (nie liczy się jej jednostka obca) albo
        ma ją jako jednostkę aktualną. Nowa uczelnia ma tu zaznaczoną siebie.""",
    )
    indeks_autorow_obce_uczelnie = models.ManyToManyField(
        "self",
        symmetrical=False,
        related_name="+",
        blank=True,
        verbose_name="W indeksie autorów pokazuj autorów z jednostek obcych uczelni",
        help_text="""Autorzy przypisani do jednostki obcej zaznaczonej
        uczelni (pole „Obca jednostka”) — zwykle współautorzy spoza
        uczelni, którym BPP dopina jednostkę obcą przy zapisie pracy.""",
    )
    pokazuj_autorow_bez_jednostki_w_przegladaniu_danych = models.BooleanField(
        "Pokazuj w indeksie autorów osoby bez przypisania do żadnej jednostki",
        default=True,
    )
    indeks_autorow_ukryj_bylych_pracownikow = models.BooleanField(
        "Ukryj w indeksie autorów byłych pracowników",
        default=False,
        help_text="""Pracownik jest pokazywany tylko wtedy, gdy ma aktualną
        jednostkę w zaznaczonej uczelni albo trwające (niezakończone)
        przypisanie do jej jednostki. Osoba, której wszystkie przypisania do
        jednostek uczelni są zakończone, znika z indeksu. Nie dotyczy osób bez
        żadnego przypisania (decyduje o nich opcja „Pokazuj w indeksie autorów
        osoby bez przypisania do żadnej jednostki”) ani autorów z jednostek
        obcych.""",
    )
    pokazuj_skrot_uczelni_przy_autorach = models.BooleanField(
        "Pokazuj skrót uczelni przy autorach",
        default=False,
        help_text="""W indeksie autorów i w podpowiedziach wyszukiwarki
        w górnym pasku: skrót uczelni aktualnej jednostki autora, np.
        „Jan Kowalski (UAFM)”. Przydatne na serwerze z kilkoma uczelniami.""",
    )

    pokazuj_autorow_bez_prac_w_przegladaniu_danych = models.BooleanField(
        verbose_name="Pokazuj autorów nie posiadających rekordów publikacji w przeglądaniu danych",
        default=True,
    )

    pokazuj_zrodla_bez_prac_w_przegladaniu_danych = models.BooleanField(
        verbose_name="Pokazuj źródła bez powiązanych rekordów w przeglądaniu danych",
        default=False,
    )

    pokazuj_jednostki_na_pierwszej_stronie = models.BooleanField(default=False)
    pokazuj_wydzialy_na_pierwszej_stronie = models.BooleanField(default=True)
    kafel_wydzialy_zamiast_jednostek = models.BooleanField(
        verbose_name="Kafel „Wydziały” zamiast „Jednostki” na stronie głównej",
        default=False,
        help_text="Zaznacz, aby w sekcji „Przeglądaj bazę publikacji” na "
        "stronie głównej kafel „Jednostki” zastąpić kafelkiem prowadzącym do "
        "indeksu wydziałów (jednostek najwyższego poziomu tej uczelni). "
        "Nazwa kafla to nazwa wydziału w liczbie mnogiej, wg nazewnictwa "
        "ustawionego w systemie. Działa niezależnie od opcji „Używaj "
        "wydziałów”.",
    )

    # FD#635: pusta lista (domyślnie) = brak paska liczników na stronie
    # głównej. Kolejność na stronie wynika z ``LICZNIKI_CHOICES``, nie
    # z kolejności zapisu.
    liczniki_strony_glownej = ArrayField(
        models.CharField(max_length=32, choices=LICZNIKI_CHOICES),
        verbose_name="Liczniki na stronie głównej",
        default=list,
        blank=True,
        help_text="Zaznaczone liczniki pojawią się na stronie głównej nad "
        "sekcją „Przeglądaj bazę publikacji”. Ich wygląd (karty, pasek, "
        "zdanie, liczby w kafelkach…) ustawia się w konfiguratorze wyglądu, "
        "krok „Kształt”. Liczby dotyczą tylko tej uczelni i pomijają rekordy "
        "o statusach korekty ukrytych w podglądzie. Odświeżają się najpóźniej "
        "po godzinie. Nic nie zaznaczone = liczniki ukryte.",
    )

    pokazuj_siec_powiazan = models.BooleanField(
        verbose_name="Pokazuj sieć powiązań autorów",
        default=True,
        help_text="Czy na stronie autora udostępniać interaktywną sieć "
        "współautorstwa. Ustawienie domyślne dla całej uczelni — pojedynczy "
        "autor może je nadpisać własnym polem 'Pokazuj sieć powiązań'.",
    )

    przyspieszaj_nawigacje = models.BooleanField(
        verbose_name="Przyspieszaj przechodzenie między stronami "
        "(pobieranie z wyprzedzeniem)",
        default=True,
        help_text="Gdy odwiedzający zatrzyma kursor na linku do innej strony "
        "bazy (autor, publikacja, jednostka, źródło), przeglądarka pobiera ją "
        "zawczasu, więc po kliknięciu otwiera się szybciej. Nie dotyczy "
        "eksportów, wydruków, raportów ani modułu redagowania. Wyłącz, jeżeli "
        "serwer jest mocno obciążony — każde takie pobranie to dodatkowe "
        "zapytanie do serwera.",
    )

    uzywaj_wydzialow = models.BooleanField(
        verbose_name="Używaj wydziałów",
        default=True,
        help_text="""Jeżeli struktura instytucji jest 2-progowa: uczelnia -> wydział -> jednostka, zaznacz na TAK.
        Jeżeli struktura instytucji jest 1-progowa: instytut -> dział, zaznacz na NIE. """,
    )

    deklaracja_dostepnosci_tekst = HTMLField(
        verbose_name="Tekst na stronę BPP dla deklaracji dostępności",
        blank=True,
        null=True,
    )
    deklaracja_dostepnosci_url = URLField(blank=True, default="")

    drukuj_oswiadczenia = models.BooleanField(
        verbose_name="Drukuj oświadczenia dla autorów",
        default=True,
        help_text="Włącza wydruk oświadczeń z podstrony rekordu - wyłącznie dla osób z grupy 'wprowadzanie danych'.",
    )
    drukuj_alternatywne_oswiadczenia = models.BooleanField(
        verbose_name="Drukuj alternatywne oświadczenia dla autorów",
        default=True,
        help_text="Jeżeli autor ma dwie dyscypliny, drukuj zawsze dwa oświadczenia.",
    )

    pytaj_o_zgode_na_publikacje_pelnego_tekstu = models.BooleanField(
        verbose_name="Pytaj o zgodę na publikację pełnego tekstu w formularzu zgłoszeniowym prac",
        default=False,
    )

    # Pola przeniesione z django-constance (per-uczelnia zamiast globalnych)
    google_analytics_property_id = models.CharField(
        "Google Analytics Property ID",
        max_length=100,
        blank=True,
        default="",
        help_text="Np. UA-XXXXXXXX-X lub G-XXXXXXXXXX",
    )
    licz_odslony = models.BooleanField(
        "Licz odsłony stron publicznych",
        default=True,
        help_text="Zlicza odsłony stron publicznych przez niezalogowanych "
        "(program Umami na serwerze BPP). Bez ciasteczek, bez zapisywania "
        "adresów IP i bez wysyłania danych na zewnątrz. Odznacz, żeby "
        "wyłączyć zliczanie dla tej uczelni.",
    )
    google_verification_code = models.CharField(
        "Kod weryfikacyjny Google Search Console",
        max_length=100,
        blank=True,
        default="",
        validators=[
            RegexValidator(
                r"^(google)?[0-9a-f]{16}(\.html)?$",
                "Podaj nazwę pliku weryfikacyjnego od Google, "
                "np. google1234567890abcdef.html, albo sam kod: "
                "16 znaków 0-9 i a-f.",
            )
        ],
        help_text="Nazwa pliku z metody weryfikacji „Plik HTML” w Google "
        "Search Console, np. google1234567890abcdef.html, albo sam kod "
        "(16 znaków). Pliku nie trzeba nigdzie wgrywać — BPP poda go sam. "
        "Jeżeli kod jest już ustawiony na serwerze (zmienna "
        "DJANGO_BPP_GOOGLE_VERIFICATION_CODE), to pole może zostać puste. "
        "Gdy podano oba kody, działają oba.",
    )
    pokazuj_oswiadczenie_ken = models.BooleanField(
        "Pokazuj opcję oświadczenia KEN",
        default=False,
    )
    skrot_wydzialu_w_nazwie_jednostki = models.BooleanField(
        "Wyświetlaj skrót wydziału w nazwie jednostki",
        default=True,
    )
    wydruk_margines_gora = models.CharField(
        "Margines górny wydruku",
        max_length=10,
        default="2cm",
        help_text=WYDRUK_MARGINES_HELP_TEXT,
    )
    wydruk_margines_dol = models.CharField(
        "Margines dolny wydruku",
        max_length=10,
        default="2cm",
        help_text=WYDRUK_MARGINES_HELP_TEXT,
    )
    wydruk_margines_lewo = models.CharField(
        "Margines lewy wydruku",
        max_length=10,
        default="2cm",
        help_text=WYDRUK_MARGINES_HELP_TEXT,
    )
    wydruk_margines_prawo = models.CharField(
        "Margines prawy wydruku",
        max_length=10,
        default="2cm",
        help_text=WYDRUK_MARGINES_HELP_TEXT,
    )
    # FD#444: wydruk wyników wyszukiwania (raport z „Wyszukiwania") ma
    # własną wielkość czcionki i orientację kartki. Domyślne 9 pt to rozmiar,
    # w jakim raport drukował się przed przebudową stylów wydruku (wrzesień
    # 2026) — po niej tekst w tabeli miał 10,5 pt i łamał się w wąskich
    # kolumnach.
    wydruk_wyszukiwania_czcionka = models.DecimalField(
        "Wielkość czcionki wydruku wyników wyszukiwania (pt)",
        max_digits=3,
        decimal_places=1,
        default=Decimal("9.0"),
        validators=[
            MinValueValidator(Decimal("6.0")),
            MaxValueValidator(Decimal("16.0")),
        ],
        help_text="Wielkość tekstu raportu z wyszukiwania (lista i tabela) na "
        "wydruku i w PDF-ie zapisanym z przeglądarki, w punktach "
        "typograficznych. Mniejsza czcionka mieści więcej tekstu w wierszu "
        "tabeli. Dozwolone 6–16; dotychczasowy wygląd raportu: 9.",
    )
    wydruk_wyszukiwania_orientacja = models.CharField(
        "Orientacja kartki wydruku wyników wyszukiwania",
        max_length=10,
        choices=ORIENTACJA_WYDRUKU_CHOICES,
        default=ORIENTACJA_WYDRUKU_PRZEGLADARKA,
        blank=True,
        help_text="Pozioma (pejzaż) daje szerszy wiersz tabeli. Przy "
        "ustawieniu „wybór w oknie drukowania” orientację wybiera osoba "
        "drukująca. Ustawienie dotyczy też domyślnej orientacji eksportu "
        "DOCX; w menu eksportu można zawsze wybrać wersję pionową albo "
        "poziomą.",
    )

    def css_wydruku_wyszukiwania(self):
        """Reguły ``@media print`` dla raportu z wyszukiwania (FD#444).

        Zwraca czysty CSS (bez znacznika ``<style>``). Liczba formatowana
        z kropką niezależnie od lokalizacji — szablon z ``USE_L10N`` wstawiłby
        przecinek („9,0pt”), którego przeglądarka nie rozumie.
        """
        rozmiar = format(Decimal(self.wydruk_wyszukiwania_czcionka).normalize(), "f")
        reguly = []
        orientacja = self.wydruk_wyszukiwania_orientacja
        if orientacja in ORIENTACJE_WYDRUKU:
            reguly.append(f"@page {{ size: A4 {orientacja}; }}")
        reguly.append(
            ".multiseek-results-body, .multiseek-results-body p, "
            ".multiseek-results-body td, .multiseek-results-body li "
            f"{{ font-size: {rozmiar}pt !important; }}"
        )
        return f"@media print {{ {' '.join(reguly)} }}"

    objects = UczelniaManager()

    class Meta:
        verbose_name = "uczelnia"
        verbose_name_plural = "uczelnie"
        app_label = "bpp"

    def get_absolute_url(self):
        return reverse("bpp:browse_uczelnia", args=(self.slug,))

    def __str__(self):
        # FD 669: w angielskiej wersji strony nazwa angielska (gdy wpisana).
        return self.nazwa_wyswietlana

    def _waliduj_adresy_i_pliki(self):
        from bpp.util.bezpieczny_url import czy_bezpieczny_link
        from bpp.util.pliki_uczelni import (
            waliduj_favicon,
            waliduj_logo,
            waliduj_svg,
        )

        if self.deklaracja_dostepnosci_url and not czy_bezpieczny_link(
            self.deklaracja_dostepnosci_url
        ):
            raise ValidationError(
                {
                    "deklaracja_dostepnosci_url": "Adres musi zaczynać się "
                    "od http:// lub https://."
                }
            )

        for pole in ("logo_kadr", "logo_ciemne_kadr"):
            if getattr(self, pole):
                from bpp.util.logo_pasek import parsuj_kadr

                try:
                    parsuj_kadr(getattr(self, pole))
                except ValidationError as e:
                    raise ValidationError({pole: e.messages}) from e

        # Sprawdzamy tylko świeżo wgrane pliki (jeszcze niezapisane).
        for pole, walidator in (
            ("logo_svg", waliduj_svg),
            ("logo_ciemne", waliduj_logo),
            ("tlo_obraz", waliduj_logo),
            ("favicon_ico", waliduj_favicon),
        ):
            plik = getattr(self, pole)
            if plik and not getattr(plik, "_committed", True):
                try:
                    walidator(plik)
                except ValidationError as e:
                    raise ValidationError({pole: e.messages}) from e

    def clean(self):
        # Te pola są renderowane na publicznych stronach; ``save()`` woła
        # ``clean()``, więc sanityzacja obejmuje też zapis poza formularzem.
        self.tytul_strony_glownej = sanityzuj_jesli_html(
            self.tytul_strony_glownej, safe_opis_html
        )
        self.deklaracja_dostepnosci_tekst = sanityzuj_jesli_html(
            self.deklaracja_dostepnosci_tekst, safe_opis_html
        )
        self.komunikat_strony_glownej = sanityzuj_jesli_html(
            self.komunikat_strony_glownej, safe_opis_html
        )
        self.tytul_strony_glownej_en = sanityzuj_jesli_html(
            self.tytul_strony_glownej_en, safe_opis_html
        )
        self.komunikat_strony_glownej_en = sanityzuj_jesli_html(
            self.komunikat_strony_glownej_en, safe_opis_html
        )

        self._waliduj_adresy_i_pliki()
        self._waliduj_dspace_adres_ip()
        if self.obca_jednostka is not None:
            if self.obca_jednostka.skupia_pracownikow:
                raise ValidationError(
                    {
                        "obca_jednostka": "Obca jednostka musi faktycznie być obca. Wybrana ma ustaloną wartość "
                        "'skupia pracowników' na PRAWDA, czyli nie jest obcą jednostką. "
                    }
                )

        if self.pbn_aktualizuj_na_biezaco and not self.pbn_integracja:
            raise ValidationError(
                {
                    "pbn_aktualizuj_na_biezaco": "Jeżeli nie używasz integracji z PBN, odznacz również i to pole. "
                }
            )

        if (
            self.pokazuj_deklaracje_dostepnosci
            == Uczelnia.DeklaracjaDostepnosciChoices.ZEWNETRZNY_URL
            and not self.deklaracja_dostepnosci_url
        ):
            raise ValidationError(
                {
                    "pokazuj_deklaracje_dostepnosci": "Wybrano pokazywanie deklaracji dostępności "
                    "z zewnętrznego adresu URL... ",
                    "deklaracja_dostepnosci_url": "... ale nie został on wpisany poprawnie. Proszę skorygować.",
                }
            )
        if (
            self.pokazuj_deklaracje_dostepnosci
            == Uczelnia.DeklaracjaDostepnosciChoices.TEKST
            and not self.deklaracja_dostepnosci_tekst
        ):
            raise ValidationError(
                {
                    "pokazuj_deklaracje_dostepnosci": "Wybrano pokazywanie deklaracji dostępności za "
                    "pomocą tekstu w serwisie BPP... ",
                    "deklaracja_dostepnosci_tekst": "... ale nie został on wpisany poprawnie. Proszę skorygować.",
                }
            )

        self._waliduj_adresy_integracji()

    def save(self, *args, **kw):
        self.clean()
        poprzedni_favicon = self._poprzedni_favicon(kw.get("update_fields"))
        zmieniono_aplikacje = self._zmieniono_aplikacje_pbn(kw.get("update_fields"))
        if not zmieniono_aplikacje:
            wynik = super().save(*args, **kw)
        else:
            with transaction.atomic():
                wynik = super().save(*args, **kw)
                # Tokeny wydane przez poprzednią aplikację PBN — do kosza, w tej
                # samej transakcji co zmiana konfiguracji.
                self.tokeny_pbn_uzytkownikow.all().delete()
        self._odswiez_logo_paska(kw.get("update_fields"))
        # FD#746: ikonę wgrywa się w danych uczelni (dawniej konfigurator).
        if poprzedni_favicon is not None and poprzedni_favicon != (
            self.favicon_ico.name or ""
        ):
            self._synchronizuj_favicon()
        return wynik


class Ukryj_Status_Korekty(models.Model):
    # db_index=False: redundantny względem unique_together
    # (uczelnia, status_korekty) — uczelnia jest wiodącą kolumną tego indeksu.
    uczelnia = models.ForeignKey(Uczelnia, on_delete=models.CASCADE, db_index=False)
    status_korekty = models.ForeignKey("Status_Korekty", on_delete=models.CASCADE)

    multiwyszukiwarka = models.BooleanField(
        default=True,
        help_text="Nie dotyczy użytkownika zalogowanego. Użytkownik zalogowany widzi wszystkie prace "
        "w wyszukiwaniu. ",
    )
    podglad = models.BooleanField(
        default=True,
        help_text="Uniemożliwia podgląd prac na stronie szczegółów rekordu oraz uniemożliwia wyszukanie takich "
        "prac przez pole globalnego wyszukania.",
    )
    raporty = models.BooleanField(
        "Raporty",
        default=True,
        help_text="Ukrywa prace w raporcie autora, jednostki, uczelni",
    )
    rankingi = models.BooleanField("Rankingi", default=True)
    sloty = models.BooleanField(
        "Raporty slotów",
        default=True,
        help_text="Prace o wybranym statusie nie będą miały liczonych punktów i slotów w chwili"
        "zapisywania rekordu do bazy danych. Jeżeli zmieniasz to ustawienie dla prac które już są w bazie danych "
        "to ich punktacja zniknie z bazy w dniu następnym (skasowana zostanie podczas nocnego przeindeksowania bazy).",
    )
    api = models.BooleanField(
        "API",
        default=True,
        help_text="Dotyczy ukrywania prac w API JSON-REST oraz OAI-PMH dla Primo",
    )
    cerif = models.BooleanField(
        "Eksport CERIF",
        default=True,
        help_text="Dotyczy ukrywania prac w eksporcie CERIF/OpenAIRE",
    )

    class Meta:
        unique_together = [("uczelnia", "status_korekty")]
        verbose_name = "ustawienie ukrywania statusu korekty"
        verbose_name_plural = "ustawienia ukrywania statusów korekt"

    def __str__(self):
        res = (
            f'ukryj "{self.status_korekty}" dla '
            f"{'multiwyszukiwarki, ' if self.multiwyszukiwarka else ''}"
            f"{'raportów, ' if self.raporty else ''}"
            f"{'rankingów, ' if self.rankingi else ''}"
            f"{'slotów, ' if self.sloty else ''}"
            f"{'API, ' if self.api else ''}"
            f"{'eksportu CERIF, ' if self.cerif else ''}"
        )

        if res.endswith(", "):
            res = res[:-2] + ". "
        return res


@receiver(post_save, sender=Uczelnia)
def _nowa_uczelnia_w_swoim_indeksie_autorow(sender, instance, created, raw, **kw):
    """Nowa uczelnia pokazuje w indeksie autorów swoich pracowników (FD#706).

    Pole M2M nie ma wartości domyślnej, a pusta lista ukryłaby wszystkich
    autorów — dlatego dopisujemy uczelnię do jej własnej listy przy utworzeniu.
    Przy ładowaniu fikstur (``raw``) nie ruszamy danych.
    """
    if created and not raw:
        instance.indeks_autorow_uczelnie.add(instance)
