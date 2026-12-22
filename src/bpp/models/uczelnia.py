"""
Struktura uczelni.
"""

from decimal import Decimal
from typing import TYPE_CHECKING, Union

from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import (
    ImproperlyConfigured,
    ObjectDoesNotExist,
    ValidationError,
)
from django.core.files import File
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import SET_NULL, Max, URLField
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.urls.base import reverse
from django.utils import translation
from model_utils import Choices
from tinymce.models import HTMLField

from bpp.fields import EncryptedTextField
from bpp.liczniki_strony_glownej import LICZNIKI_CHOICES
from bpp.models import ModelZAdnotacjami, NazwaISkrot
from bpp.models.abstract import ModelZPBN_ID, NazwaAngielska, NazwaWDopelniaczu
from bpp.models.soft_delete import BppSoftDeleteManager, BppSoftDeleteSlownikMixin
from bpp.stary_slug import AutoSlugFieldZHistoria
from bpp.util.pamiec_zadania import zapamietaj
from bpp.util.ror import waliduj as waliduj_ror
from bpp.util.ssrf import (
    waliduj_adres_ip_polaczenia_bezposredniego,
    waliduj_url_integracji_offline,
)
from pbn_api.exceptions import WillNotExportError

from .. import const
from ..const import GR_RAPORTY_WYSWIETLANIE
from ..util import safe_opis_html, sanityzuj_jesli_html, year_last_month
from .fields import OpcjaWyswietlaniaField

if TYPE_CHECKING:
    import pbn_api  # noqa


# Orientacja kartki wydruku — wartości to słowa kluczowe CSS ``@page size``
# i jednocześnie wartości parametru ``orientacja`` eksportu DOCX. Pusta
# wartość = bez ``size`` w ``@page``: orientację wybiera się w oknie drukowania
# przeglądarki (zachowanie sprzed FD#444).
# Kształt logo na pasku menu (klasy w scss/_logo-uczelni.scss).
KSZTALTY_LOGO = [
    ("", "bez zmian (prostokąt)"),
    ("male", "lekko zaokrąglone rogi"),
    ("duze", "mocno zaokrąglone rogi"),
    ("kolo", "koło (środek logo, kwadratowy wycinek)"),
]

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


class TypZnaczkaAltmetric(models.TextChoices):
    """Warianty znaczka Altmetric (atrybut ``data-badge-type``).

    Lista wg https://docs.altmetric.com/badges/customizations/. ``badge`` nie
    jest wartością Altmetric — oznacza znaczek domyślny (bez atrybutu
    ``data-badge-type``), poziomy z wynikiem; zostaje pod tym kluczem, żeby
    nie przepisywać zapisanych ustawień."""

    DONUT = "donut", "Mały „pączek” (64×64 px)"
    MEDIUM_DONUT = "medium-donut", "Średni „pączek” (120×120 px)"
    LARGE_DONUT = "large-donut", "Duży „pączek” (180×180 px)"
    BADGE = "badge", "Poziomy znaczek z wynikiem (88×18 px)"
    TYP_1 = "1", "Wąski znaczek z wynikiem (110×20 px)"
    TYP_4 = "4", "Mały znaczek z wynikiem (85×15 px)"
    BAR = "bar", "Kolorowy pasek bez wyniku (100×15 px)"
    MEDIUM_BAR = "medium-bar", "Średni kolorowy pasek bez wyniku (120×18 px)"
    LARGE_BAR = "large-bar", "Duży kolorowy pasek (180×27 px)"
    TEXT = "text", "Sam tekst z wynikiem (link w kroju strony)"


class WygladPlumX(models.TextChoices):
    """Warianty widżetu PlumX (atrybut ``display`` elementu ``plumx-widget``;
    wartości odczytane ze skryptu ``plumx-widget.js``)."""

    PLUMPRINT = "plumprint", "Kwiatek „Plum Print”, szczegóły po najechaniu"
    BADGE = "badge", "Mały znaczek"
    SUMMARY = "summary", "Podsumowanie z liczbami w kategoriach"
    DETAILS = "details", "Pełna lista metryk"


class GrupaApiV1(models.TextChoices):
    """Grupy endpointów ``/api/v1/`` — po jednej na przełącznik na ``Uczelnia``.

    Wartość enuma jest jednocześnie sufiksem nazwy pola: ``api_v1_<value>``.
    Kontrakt pilnuje ``test_kazda_grupa_ma_pole_na_uczelni`` — bez niego
    literówka wyszłaby dopiero na produkcji, przy pierwszym żądaniu do danej
    grupy.
    """

    DANE_BIBLIOGRAFICZNE = "dane_bibliograficzne", "dane bibliograficzne"
    WYSZUKIWANIE = "wyszukiwanie", "wyszukiwanie"
    KAFELKI = "kafelki", "kafelki do osadzania"
    NARZEDZIA_REDAKTORSKIE = "narzedzia_redaktorskie", "narzędzia redaktorskie"
    REDAKCJA = "redakcja", "redagowanie rekordów (zapis)"


class Uczelnia(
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

    site = models.OneToOneField(
        "sites.Site",
        verbose_name="Strona (domena)",
        on_delete=models.PROTECT,
        related_name="uczelnia",
        help_text="Powiązanie z obiektem Site (domena internetowa tej uczelni).",
    )

    oai_pmh_aktywny = models.BooleanField(
        "Udostępniaj endpoint OAI-PMH",
        default=True,
        help_text="Gdy wyłączone, adres /oai/ tej uczelni odpowiada błędem "
        "404. Nie wpływa na pozostałe uczelnie w tej instalacji.",
    )

    oai_identyfikator_repozytorium = models.CharField(
        "Identyfikator repozytorium OAI-PMH",
        max_length=255,
        blank=True,
        default="",
        help_text="Środkowy człon identyfikatorów wystawianych przez endpoint "
        "/oai/ (postać: oai:IDENTYFIKATOR:model/id). Puste = domena z pola "
        "„Strona (domena)”. Raz opublikowanego identyfikatora nie należy "
        "zmieniać — harvestery (OpenAIRE, Primo, BASE) używają go jako "
        "trwałej części klucza rekordu.",
    )

    theme_name = models.CharField(
        "Motyw kolorystyczny",
        max_length=50,
        default="app-green",
        # Dozwolone wartości pochodzą z settings.BPP_THEMES, walidowane w
        # UczelniaAdminForm — celowo BEZ `choices=` na poziomie modelu, żeby
        # zmiana listy motywów nie generowała migracji.
    )

    slug = AutoSlugFieldZHistoria(
        populate_from="skrot", unique=True, manager_name="global_objects"
    )
    logo_www = models.ImageField(
        "Logo na stronę WWW",
        upload_to="logo",
        help_text="""Plik w formacie bitmapowym, np. JPEG lub PNG,
        w rozdzielczości maks. 100x100""",
        blank=True,
        null=True,
    )
    logo_svg = models.FileField(
        "Logo wektorowe (SVG)", upload_to="logo_svg", blank=True, null=True
    )
    # Logo na pasku menu (konfigurator wyglądu): logo_svg, a bez niego
    # logo_www — opcjonalnie przycięte (bpp/util/logo_pasek.py).
    logo_kadr = models.CharField(
        "Kadr logo na pasku menu",
        max_length=100,
        blank=True,
        default="",
        help_text="Fragment logo pokazywany na pasku menu, gdy w konfiguratorze "
        "wyglądu włączono „Logo uczelni na pasku menu”. Puste = całe logo.",
    )
    logo_usun_biale_tlo = models.BooleanField(
        "Usuń białe tło logo na pasku menu",
        default=False,
        help_text="Białe tło przy krawędziach logo staje się przezroczyste — "
        "przydatne na ciemnym pasku i w trybie ciemnym. Bitmapa (PNG, JPG): "
        "białe piksele połączone z krawędzią obrazka. SVG: biały prostokąt "
        "tła pod całym rysunkiem (inne białe elementy zostają).",
    )
    logo_ramka = models.CharField(
        "Kształt logo na pasku menu",
        max_length=10,
        blank=True,
        default="",
        choices=KSZTALTY_LOGO,
    )
    logo_ciemne = models.FileField(
        "Logo na ciemny pasek menu (opcjonalnie)",
        upload_to="logo_ciemne",
        blank=True,
        default="",
        help_text="Osobna wersja logo (np. jasna albo biała) pokazywana na "
        "ciemnym pasku menu i w trybie ciemnym. SVG, PNG, JPG, WebP albo GIF. "
        "Bez niej działa ustawienie „Logo na ciemnym pasku menu”.",
    )
    logo_ciemne_kadr = models.CharField(
        "Kadr logo na ciemny pasek",
        max_length=100,
        blank=True,
        default="",
        help_text="Fragment logo na ciemny pasek. Puste = całe logo.",
    )
    logo_ciemne_usun_biale_tlo = models.BooleanField(
        "Usuń białe tło logo na ciemny pasek",
        default=False,
        help_text="Jak „Usuń białe tło logo na pasku menu”, dla logo na ciemny pasek.",
    )
    logo_ciemne_ramka = models.CharField(
        "Kształt logo na ciemny pasek",
        max_length=10,
        blank=True,
        default="",
        choices=KSZTALTY_LOGO,
    )
    logo_na_ciemnym_pasku = models.CharField(
        "Logo na ciemnym pasku menu",
        max_length=10,
        blank=True,
        default="",
        choices=[
            ("", "bez zmian"),
            ("sylwetka", "biała sylwetka (logo jednokolorowe, białe)"),
            ("odwrocone", "odwrócone kolory (ciemne elementy jasne)"),
        ],
        help_text="Na ciemnym pasku i w trybie ciemnym, gdy nie wgrano osobnej "
        "wersji logo na ciemny pasek.",
    )
    logo_pasek = models.FileField(
        "Logo na pasku menu (przycięte)",
        upload_to="logo_pasek",
        blank=True,
        default="",
        editable=False,
    )
    logo_ciemne_pasek = models.FileField(
        "Logo na ciemny pasek (przycięte)",
        upload_to="logo_pasek",
        blank=True,
        default="",
        editable=False,
    )
    # FD#746: grafika w tle stron (konfigurator wyglądu ma tylko przełącznik
    # i położenie/wielkość/widoczność); CSS motywu bierze adres ze zmiennej
    # --bpp-grafika-w-tle, którą ustawia bare.html.
    tlo_obraz = models.FileField(
        "Grafika w tle stron",
        upload_to="tlo",
        blank=True,
        default="",
        help_text="Pokazywana, gdy w konfiguratorze wyglądu włączono „Grafika "
        "w tle”. SVG, PNG, JPG, WebP albo GIF, do 5 MB. Najlepiej wyglądają ornamenty i logo "
        "z przezroczystym tłem.",
    )
    favicon_ico = models.FileField(
        "Ikona ulubionych (favicon)", upload_to="favicon", blank=True, null=True
    )

    tytul_strony_glownej = models.TextField(
        "Tytuł strony głównej",
        default="Bibliografia Publikacji Pracowników",
        help_text="HTML z tytułem strony głównej. Możesz użyć tagów HTML do formatowania.",
    )

    # FD 669: wersja angielska nazwy w dopełniaczu, tytułu i komunikatu.
    nazwa_dopelniacz_en = models.CharField(
        "Nazwa angielska w dopełniaczu",
        max_length=512,
        blank=True,
        default="",
        help_text="Forma dzierżawcza nazwy angielskiej, np. „Medical "
        "Institute's”. Pokazywana w angielskiej wersji strony głównej przed "
        "tytułem strony. Puste = utworzona z nazwy angielskiej (dopisek "
        "„'s”), a bez nazwy angielskiej — nazwa polska.",
    )
    tytul_strony_glownej_en = models.TextField(
        "Tytuł strony głównej po angielsku",
        blank=True,
        default="",
        help_text="HTML z tytułem strony głównej w wersji angielskiej. Puste "
        "= tytuł polski (a gdy to tytuł domyślny — angielska nazwa systemu).",
    )

    pbn_uid = models.ForeignKey(
        "pbn_api.Institution",
        verbose_name="Odpowiednik w PBN",
        on_delete=SET_NULL,
        null=True,
        blank=True,
    )

    obca_jednostka = models.ForeignKey(
        "bpp.Jednostka",
        SET_NULL,
        null=True,
        blank=True,
        help_text="""
    Jednostka skupiająca autorów nieindeksowanych, nie będących pracownikami uczelni. Procedury importujące
    dane z zewnętrznych systemów informatycznych będą przypisywać do tej jednostki osoby, które zakończyły
    pracę na uczelni. """,
        related_name="obca_jednostka",
    )

    ilosc_jednostek_na_strone = models.PositiveIntegerField(
        default=150,
        validators=[MinValueValidator(1), MaxValueValidator(10000)],
        help_text="""Ilość jednostek wyświetlanych na podstronie prezentacji
        danych dla użytkownika końcowego (strona główna -> przeglądaj -> jednostki)""",
    )

    pokazuj_tylko_jednostki_nadrzedne = models.BooleanField(
        default=False,
        help_text="""Pokazuj tylko jednostki nadrzędne na stronie prezentacji
        danych dla użytkownika końcowego""",
    )

    ranking_autorow_rozbij_domyslnie = models.BooleanField(
        'Zaznacz domyślnie "Rozbij punktację na jednostki i wydziały" dla rankingu autorów',
        default=False,
    )

    pokazuj_punktacje_wewnetrzna = models.BooleanField(
        "Pokazuj punktację wewnętrzną na stronie rekordu", default=True
    )
    pokazuj_index_copernicus = models.BooleanField(
        "Pokazuj Index Copernicus na stronie rekordu", default=True
    )
    pokazuj_punktacja_snip = models.BooleanField(
        "Pokazuj punktację SNIP na stronie rekordu", default=True
    )
    pokazuj_altmetric = models.BooleanField(
        "Pokazuj znaczek Altmetric na stronie rekordu",
        default=False,
        help_text="Znaczek Altmetric pokazuje, ile uwagi publikacja zebrała "
        "poza światem nauki (media, blogi, Wikipedia, dokumenty polityczne, "
        "sieci społecznościowe). Widoczny tylko przy rekordach z DOI lub "
        "identyfikatorem PubMed i tylko wtedy, gdy Altmetric zna jakieś "
        "wzmianki. UWAGA: znaczek ładuje skrypt i dane z serwerów Altmetric, "
        "więc przeglądarka odwiedzającego łączy się z firmą trzecią "
        "(adres IP, adres oglądanej strony).",
    )
    altmetric_typ_znaczka = models.CharField(
        "Wygląd znaczka Altmetric",
        max_length=20,
        choices=TypZnaczkaAltmetric.choices,
        default=TypZnaczkaAltmetric.DONUT,
    )
    pokazuj_dimensions = models.BooleanField(
        "Pokazuj znaczek Dimensions na stronie rekordu",
        default=False,
        help_text="Znaczek Dimensions (Digital Science) pokazuje liczbę "
        "cytowań publikacji w bazie Dimensions. Widoczny tylko przy rekordach "
        "z DOI i tylko wtedy, gdy Dimensions zna jakieś cytowania. Instytucja "
        "powinna się zarejestrować w Dimensions (bezpłatnie dla uczelni, na "
        "otwartych, niekomercyjnych stronach). UWAGA: dane pobiera przeglądarka "
        "odwiedzającego z serwerów Dimensions (adres IP, adres oglądanej "
        "strony trafiają do firmy trzeciej).",
    )
    pokazuj_plumx = models.BooleanField(
        "Pokazuj znaczek PlumX na stronie rekordu",
        default=False,
        help_text="Znaczek PlumX (Elsevier, „Plum Print”) pokazuje użycie, "
        "zapisy, wzmianki, media społecznościowe i cytowania publikacji. "
        "Widoczny tylko przy rekordach z DOI i tylko wtedy, gdy PlumX ma dla "
        "nich dane. Warunki Elsevier nie pozwalają na użycie komercyjne. "
        "UWAGA: dane pobiera przeglądarka odwiedzającego z serwerów Elsevier "
        "(adres IP, adres oglądanej strony trafiają do firmy trzeciej).",
    )
    plumx_wyglad = models.CharField(
        "Wygląd znaczka PlumX",
        max_length=20,
        choices=WygladPlumX.choices,
        default=WygladPlumX.PLUMPRINT,
    )
    pokazuj_scite = models.BooleanField(
        "Pokazuj znaczek scite na stronie rekordu",
        default=False,
        help_text="Znaczek scite (Smart Citations) pokazuje, ile cytowań "
        "publikację potwierdza, ile jej przeczy, a ile tylko o niej wspomina. "
        "Widoczny tylko przy rekordach z DOI, które scite cytuje. scite "
        "udostępnia znaczek bezpłatnie do użytku osobistego; instytucja "
        "powinna przed włączeniem skontaktować się ze scite (patrz "
        "dokumentacja). UWAGA: dane pobiera przeglądarka odwiedzającego "
        "z serwerów scite (adres IP, adres oglądanej strony trafiają do firmy "
        "trzeciej).",
    )
    zwijaj_dlugie_listy_autorow = models.BooleanField(
        "Zwijaj długie listy autorów na stronie rekordu",
        default=True,
        help_text="Gdy lista autorów publikacji przekracza 25 nazwisk, "
        "domyślnie zwijaj ją na stronie rekordu (widoczni pierwsi autorzy "
        "oraz autorzy z naszej uczelni; resztę użytkownik rozwija "
        "przyciskiem). Ustawienie domyślne dla całej uczelni — zalogowany "
        "użytkownik może je nadpisać we własnym profilu.",
    )
    pokazuj_status_korekty = OpcjaWyswietlaniaField(
        "Pokazuj status korekty na stronie rekordu",
    )

    pokazuj_ranking_autorow = OpcjaWyswietlaniaField(
        "Pokazuj ranking autorów",
    )

    ranking_autorow_bez_kol_naukowych = models.BooleanField(
        "Ranking autorów bez kół naukowych", default=True
    )

    pokazuj_praca_recenzowana = OpcjaWyswietlaniaField(
        'Pokazuj opcję "Praca recenzowana"'
    )

    pokazuj_formularz_zglaszania_publikacji = OpcjaWyswietlaniaField(
        "Pokazuj opcję 'Zgłoś nową publikację'",
        help_text="Czy pokazywać formularz zgłaszania publikacji?",
    )

    wymagaj_logowania_zglos_publikacje = models.BooleanField(
        "Wymagaj zalogowania użytkownika dla formularza zgłaszania publikacji",
        default=False,
        help_text="Jeśli zaznaczone, użytkownik musi się zalogować przed zgłoszeniem publikacji, "
        "niezależnie od ustawienia widoczności przycisku 'Zgłoś nową publikację'. "
        "Niezalogowani użytkownicy zostaną przekierowani na stronę logowania.",
    )

    pokazuj_formularz_zglaszania_osiagniec_artystycznych = OpcjaWyswietlaniaField(
        "Pokazuj opcję 'Zgłoś osiągnięcie artystyczne'",
        default=OpcjaWyswietlaniaField.POKAZUJ_NIGDY,
        help_text="Czy pokazywać przycisk i pozycję menu „Zgłoś osiągnięcie "
        "artystyczne”? Sam formularz zawsze wymaga zalogowania; zgłoszenie "
        "trafia do akceptacji redaktora.",
    )

    zakladki_w_formularzach_edycji = models.BooleanField(
        "Formularze edycji publikacji podzielone na zakładki",
        default=True,
        help_text="Formularze edycji publikacji w module redagowania "
        "(wydawnictwa ciągłe i zwarte, patenty, prace doktorskie "
        "i habilitacyjne) są podzielone na zakładki (Opis, Autorzy, "
        "Punktacja…). Odznacz, by pokazywać wszystkie sekcje na jednej "
        "stronie, jak dawniej. Ustawienie domyślne dla całej uczelni — "
        "użytkownik może je nadpisać we własnym profilu.",
    )
    domyslnie_afiliuje = models.BooleanField(
        "Domyślnie zaznaczaj, że autor afiliuje",
        help_text="""Przy powiązaniach autor + wydawnictwo, zaznaczaj domyślnie,
        że autor afiliuje do jednostki, która jest wpisywana.""",
        default=True,
    )

    nowy_autor_z_formularza_pokazuj = models.BooleanField(
        "Nowy autor tworzony przez autocomplete jest widoczny",
        help_text="""Gdy zaznaczone, autorzy tworzeni automatycznie przez formularze z rozwijaną listą wyboru
        (autocomplete) będą widoczni na stronach jednostek oraz w rankingach
        (pola 'Pokazuj na stronie jednostki' i 'Pokazuj w rankingu'). Gdy odznaczone (domyślnie), nowi autorzy będą ukryci.""",
        default=False,
    )

    pokazuj_liczbe_cytowan_w_rankingu = OpcjaWyswietlaniaField(
        "Pokazuj liczbę cytowań w rankingu"
    )

    pokazuj_liczbe_cytowan_na_stronie_autora = OpcjaWyswietlaniaField(
        "Pokazuj liczbę cytowań na podstronie autora",
        help_text="""Liczba cytowań będzie wyświetlana, gdy większa od 0""",
    )

    pokazuj_telefony = OpcjaWyswietlaniaField(
        "Pokazuj numery telefonów autorów",
        default=OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM,
        help_text="Dotyczy telefonu autora i telefonu autora w jednostce na "
        "stronie autora (to dane osobowe). Ogólny telefon jednostki jest "
        "widoczny na stronie jednostki zawsze.",
    )

    pokazuj_tabele_slotow_na_stronie_rekordu = OpcjaWyswietlaniaField(
        "Pokazuj tabelę slotów na stronie rekordu",
        default=OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM,
    )

    # FD#707: kolejność i widoczność linków w karcie „Linki zewnętrzne”.
    kolejnosc_linkow_zewnetrznych = models.JSONField(
        "Kolejność linków zewnętrznych",
        blank=True,
        null=True,
        default=None,
        help_text="Kolejność i widoczność linków w karcie „Linki zewnętrzne” "
        "na stronie pracy. Puste = kolejność domyślna (repozytorium, DOI, "
        "strona WWW, surowe dane badawcze, PubMed, PMC, profil instytucji, PBN).",
    )

    etykieta_linku_repozytorium = models.CharField(
        "Etykieta linku do repozytorium",
        max_length=100,
        blank=True,
        default="",
        help_text="Nazwa linku do rekordu w repozytorium tej uczelni na "
        "stronie pracy, np. „Repozytorium eRIKA”. Puste = „Repozytorium "
        "DSpace”.",
    )

    podpis_linku_repozytorium = models.CharField(
        "Podpis pod etykietą linku do repozytorium",
        max_length=200,
        blank=True,
        default="",
        help_text="Tekst pod etykietą linku do repozytorium, np. nazwa "
        "repozytorium. Puste = nazwa uczelni.",
    )

    uklad_profilu_autora = models.JSONField(
        "Układ profilu autora",
        blank=True,
        null=True,
        default=None,
        help_text="Kolejność, kolumna, widoczność i limity sekcji podstrony "
        "autora (globalnie dla całej uczelni). Lista pozycji "
        '{"klucz", "kolumna", "widoczna", "limit"}. Puste = układ domyślny.',
    )

    # FD#708: kolejność i widoczność identyfikatorów (ORCID, PBN, WoS, Most
    # Wiedzy, …) na stronie autora — lista ``{"pk", "widoczny"}`` typów
    # z ``Typ_Identyfikatora_Autora`` (format: ``parsuj_kolejnosc``).
    kolejnosc_identyfikatorow_autora = models.JSONField(
        "Kolejność identyfikatorów na stronie autora",
        blank=True,
        null=True,
        default=None,
        help_text="Puste = kolejność ze słownika „Typy identyfikatorów "
        "autorów”, wszystkie widoczne. Gdy uczelnia ma własne ustawienie "
        "(kolejność, schowane identyfikatory), ono wygrywa; typy dodane "
        "później trafiają na koniec.",
    )

    # FD#698: uczelnie z niepełnymi danymi historycznymi chcą ukryć część
    # informacji na podstronie autora. Domyślnie „zawsze” = zachowanie
    # sprzed wprowadzenia opcji.
    pokazuj_historie_zatrudnienia_na_stronie_autora = OpcjaWyswietlaniaField(
        "Pokazuj historię zatrudnienia na podstronie autora",
        help_text="Sekcja „Historia zatrudnienia” w karcie afiliacji. Przy "
        "jednym miejscu zatrudnienia sekcji i tak nie ma — jednostkę widać "
        "w „Aktualna jednostka”.",
    )

    pokazuj_metryki_na_stronie_autora = OpcjaWyswietlaniaField(
        "Pokazuj metryki ewaluacyjne na podstronie autora",
        help_text="Przyciski „Metryka dla …” w sekcji „Metryki ewaluacyjne”. "
        "Niezależnie od tej opcji widzą je tylko osoby z uprawnieniami do "
        "ewaluacji i sam autor — opcja może je wyłącznie dodatkowo ukryć. "
        "„zawsze” = dotychczasowe zachowanie.",
    )

    pokazuj_raport_autora_za_4_lata = OpcjaWyswietlaniaField(
        "Pokazuj przycisk „Raport za ostatnie 4 lata” na podstronie autora",
        help_text="Przycisk w sekcji „Raport autora”. Pozostałe przyciski "
        "(raport za bieżący rok, raport szczegółowy) zostają.",
    )

    komunikat_strony_glownej = HTMLField(
        "Komunikat na stronie głównej",
        blank=True,
        default="",
        help_text="Wyróżniona ramka z tym tekstem pod tytułem strony głównej, "
        "widoczna dla wszystkich, np. „Baza jest uzupełniana — dane sprzed "
        "2026 r. nie są kompletne.” Puste = brak komunikatu.",
    )
    komunikat_strony_glownej_en = HTMLField(
        "Komunikat na stronie głównej po angielsku",
        blank=True,
        default="",
        help_text="Komunikat w angielskiej wersji strony głównej. Puste = "
        "komunikat polski (o ile jest).",
    )

    pokazuj_raport_slotow_autor = OpcjaWyswietlaniaField(
        "Pokazuj raport slotów - autor",
        default=OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM,
    )

    pokazuj_raport_slotow_zerowy = OpcjaWyswietlaniaField(
        "Pokazuj raport slotów zerowy",
        default=OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM,
    )

    pokazuj_raport_slotow_uczelnia = OpcjaWyswietlaniaField(
        "Pokazuj raport slotów - uczelnia",
        default=OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM,
    )

    wymagaj_informacji_o_oplatach = models.BooleanField(
        "Wymagaj informacji o opłatach (legacy)",
        default=True,
        help_text=(
            "LEGACY: używaj pól wymagaj_oplatach_* poniżej."
            " To pole zachowane dla kompatybilności."
        ),
    )

    wymagaj_oplatach_artykul = models.BooleanField(
        "Wymagaj informacji o opłatach: artykuł",
        default=True,
        help_text=(
            "Gdy zaznaczone, formularz zgłaszania publikacji"
            " będzie pytać o opłaty za artykuły naukowe."
        ),
    )
    wymagaj_oplatach_monografia = models.BooleanField(
        "Wymagaj informacji o opłatach: monografia",
        default=True,
        help_text=(
            "Gdy zaznaczone, formularz zgłaszania publikacji"
            " będzie pytać o opłaty za monografie."
        ),
    )
    wymagaj_oplatach_rozdzial = models.BooleanField(
        "Wymagaj informacji o opłatach: rozdział",
        default=False,
        help_text=(
            "Gdy zaznaczone, formularz zgłaszania publikacji"
            " będzie pytać o opłaty za rozdziały."
        ),
    )
    wymagaj_oplatach_inne = models.BooleanField(
        "Wymagaj informacji o opłatach: inne",
        default=False,
        help_text=(
            "Gdy zaznaczone, formularz zgłaszania publikacji"
            " będzie pytać o opłaty za pozostałe publikacje."
        ),
    )

    wydruk_logo = models.BooleanField("Pokazuj logo na wydrukach", default=False)

    wydruk_logo_szerokosc = models.SmallIntegerField(
        "Szerokość logo na wydrukach",
        default=250,
        help_text="Podaj wartość w pikselach. Wysokość zostanie przeskalowana"
        " proporcjonalnie. ",
    )

    wydruk_parametry_zapytania = models.BooleanField(
        "Pokazuj parametry zapytania na wydrukach", default=True
    )

    wyszukiwanie_rekordy_na_strone_anonim = models.SmallIntegerField(
        "Ilość rekordów na stronę - anonim",
        default=2000,
        help_text="Ilość rekordów w wyszukiwaniu powyżej której znika opcja"
        '"Pokaż wszystkie" i "Drukuj" dla użytkownika anonimowego. '
        "Nie jest zalecane ustawianie powyżej 2000. ",
    )

    wyszukiwanie_rekordy_na_strone_zalogowany = models.SmallIntegerField(
        "Ilość rekordów na stronę - zalogowany",
        default=10000,
        help_text="Ilość rekordów w wyszukiwaniu powyżej której znika opcja"
        '"Pokaż wszystkie" i "Drukuj" dla użytkownika zalogowanego. '
        "Nie jest zalecane ustawianie powyżej 10000. ",
    )

    podpowiadaj_dyscypliny = models.BooleanField(
        default=True,
        help_text="""W sytuacji gdy to pole ma wartość "PRAWDA", system będzie podpowiadał dyscyplinę
        naukową dla powiązania rekordu wydawnictwa i autora w sytuacji, gdy autor ma na dany rok
        określoną tylko jedną dyscyplinę. W sytuacji przypisania dla autora dwóch dyscyplin na dany rok,
        pożądaną dyscyplinę będzie trzeba wybrać ręcznie, niezależnie od ustawienia tego pola. """,
    )

    dopisuj_dyscypliny_w_imporcie_prac = models.BooleanField(
        "Importer prac: dopisuj autorom brakujące dyscypliny",
        default=True,
        help_text="Dotyczy importera publikacji (moduł redagowania). Gdy "
        "zaznaczone: autor uczelni bez przypisanej dyscypliny na rok pracy "
        "dostaje w oknie edycji autora podpowiedź dyscypliny (z "
        "wcześniejszego roku albo typowe dla uczelni), a przy tworzeniu "
        "rekordu importer przypisuje mu wybraną dyscyplinę na ten rok (wpis "
        "w historii autora). Gdy odznaczone: importer nie zmienia dyscyplin "
        "autorów — można wybrać tylko dyscyplinę już przypisaną autorowi na "
        "rok pracy, a dyscypliny ze zgłoszenia i z oświadczeń w PBN dla "
        "autora bez przypisania są pomijane. Pracy z autorem, który ma "
        "wybraną dyscyplinę bez przypisania na rok, nie da się utworzyć.",
    )

    dopisuj_dyscypliny_w_zgloszeniach = models.BooleanField(
        "Formularz zgłaszania prac: podpowiadaj dyscypliny autorom bez przypisania",
        default=True,
        help_text="Dotyczy publicznego formularza zgłaszania publikacji. Gdy "
        "zaznaczone: dla autora uczelni bez przypisanej dyscypliny na rok "
        "publikacji lista podpowiada jego dyscypliny z wcześniejszego roku "
        "(albo typowe dla uczelni), a zgłaszający może wybrać jedną z nich "
        "jako propozycję dla redakcji. Gdy odznaczone: formularz przyjmuje "
        "wyłącznie dyscyplinę przypisaną autorowi na rok publikacji; autorowi "
        "bez przypisania pole dyscypliny zostaje puste. Zgłoszenie samo nigdy "
        "nie zmienia dyscyplin autora — przypisanie zakłada importer prac "
        "(patrz ustawienie powyżej).",
    )

    sortuj_jednostki_alfabetycznie = models.BooleanField(
        default=True,
        help_text="""Jeżeli ustawione na 'FAŁSZ', sortowanie jednostek będzie odbywało się ręcznie
        tzn za pomocą ustalonej przez administratora systemu kolejności. """,
    )

    import_scopus_wlaczony = models.BooleanField(
        "Uczelnia ma licencję pozwalającą na import z pliku Scopus",
        default=False,
        help_text="Włącza import CiteScore z pliku Scopus (operacje → import "
        "punktacji źródeł). Zaznacz dopiero po sprawdzeniu, że umowa uczelni "
        "z Elsevier pozwala te wartości pobierać, przechowywać w BPP "
        "i publikować. Ręczne wpisywanie CiteScore przy źródle działa "
        "niezależnie od tego ustawienia.",
    )

    clarivate_username = models.CharField(
        verbose_name="Nazwa użytkownika", blank=True, default="", max_length=50
    )

    clarivate_password = EncryptedTextField(
        verbose_name="Hasło", blank=True, default="", max_length=50
    )

    orcid_client_id = models.CharField(
        "ORCID Client ID", max_length=128, blank=True, default=""
    )
    orcid_client_secret = EncryptedTextField(
        "ORCID Client Secret", max_length=128, blank=True, default=""
    )
    orcid_sandbox = models.BooleanField(
        "Używaj ORCID Sandbox",
        default=True,
        help_text="Sandbox do testów (sandbox.orcid.org)."
        " Odznacz dla produkcji (orcid.org).",
    )
    wymagaj_potwierdzenia_powiazania_z_autorem = models.BooleanField(
        "Wymagaj potwierdzenia powiązania konta z autorem",
        default=False,
        help_text="Gdy zaznaczone, konto dopasowane do autora automatycznie "
        "(po adresie e-mail albo imieniu i nazwisku) może edytować stronę "
        "autora, pobierać oryginał jego zdjęcia i oglądać jego metryki "
        "dopiero wtedy, gdy administrator kont potwierdzi powiązanie (pole "
        "„Powiązanie z autorem potwierdzone” w formularzu konta). Gdy "
        "odznaczone, wystarcza powiązanie dobrane automatycznie. Wgląd "
        "kierownika jednostki w „Metryki jednostek” zawsze wymaga "
        "potwierdzonego powiązania.",
    )
    orcid_tylko_dla_pracownikow = models.BooleanField(
        "ORCID tylko dla pracowników",
        default=False,
        help_text="Gdy zaznaczone, logowanie przez ORCID będzie dostępne"
        " wyłącznie dla użytkowników z uprawnieniem 'w zespole'"
        " (is_staff) lub superużytkowników.",
    )

    DO_ROKU = Choices(
        (
            const.DO_STYCZNIA_POPRZEDNI_POTEM_OBECNY,
            "do stycznia poprzedni, potem obecny",
        ),
        (const.NAJWIEKSZY_REKORD, "najwiekszy rok rekordu w bazie"),
    )

    metoda_do_roku_formularze = models.CharField(
        "Data w polu 'do roku' w formularzach",
        choices=DO_ROKU,
        default=const.DO_STYCZNIA_POPRZEDNI_POTEM_OBECNY,
        max_length=30,
        help_text="Decyduje o sposobie wyświetlania maksymalnej daty 'Do roku' w formularzach. ",
    )

    pbn_integracja = models.BooleanField(
        default=False,
        verbose_name="Czy używać integracji z PBN?",
        help_text="Wymaga prawidłowo wypełnionych pól 'Adres API w PBN', 'Nazwa aplikacji w PBN', "
        "'Token aplikacji w PBN' oraz łączności między serwerem BPP a serwerem PBN. ",
    )

    pokazuj_ukryty_jezyk_po_uzyciu = models.BooleanField(
        default=True,
        verbose_name="Ustawiaj status „widoczny” językom ukrytym, gdy tworzony "
        "jest rekord z nimi",
        help_text="Dotyczy rekordów dodawanych importerem publikacji i formularzem "
        "wypełnianym danymi z CrossRef, gdy źródło podaje język ukryty na listach "
        "wyboru. Włączone: zapisanie rekordu w tym języku z powrotem pokazuje "
        "go na listach. Wyłączone: rekord dostaje ten język, ale język "
        "pozostaje ukryty.",
    )

    pbn_aktualizuj_na_biezaco = models.BooleanField(
        default=False,
        verbose_name="Włącz opcjonalną aktualizację przy edycji",
        help_text="""Aktualizuj rekordy w PBN przy zapisie rekordu, gdy redaktor kliknie odpowiedni przycisk.
        Wybranie tej opcji spowoduje, ze na podstronach modułu redagowania dla wydawnictw pojawią się
        przyciski 'Zapisz i wyślij do PBN'. """,
    )

    pbn_wysylaj_bez_oswiadczen = models.BooleanField(
        default=False,
        verbose_name="Wysyłaj prace bez oświadczeń",
        help_text="Umożliwiaj wysyłanie prac bez oświadczeń do PBN. Domyślnie wyłączone.",
    )

    pbn_wysylaj_bez_identyfikatora_autora = models.BooleanField(
        default=False,
        verbose_name="Wysyłaj prace, gdy autor nie ma identyfikatora w PBN",
        help_text="Domyślnie wyłączone: praca, w której autor z przypiętą "
        "dyscypliną nie ma ani odpowiednika w PBN, ani ORCID, nie jest "
        "wysyłana do PBN, dopóki ktoś nie uzupełni danych autora. Po "
        "włączeniu taka praca jest wysyłana, ale BEZ oświadczenia tego "
        "autora — przy wysyłce pojawia się ostrzeżenie z liczbą oświadczeń, "
        "które trafią do PBN, i listą pominiętych autorów.",
    )

    pbn_api_root = models.URLField(
        "Adres API w PBN", default="https://pbn-micro-alpha.opi.org.pl"
    )
    pbn_app_name = models.CharField(
        "Nazwa aplikacji w PBN", blank=True, default="", max_length=128
    )
    pbn_app_token = EncryptedTextField(
        "Token aplikacji w PBN", blank=True, default="", max_length=128
    )
    kreator_czeka_na_pbn = models.BooleanField(
        "Kreator pierwszego uruchomienia czeka na odpowiedź o PBN",
        default=False,
        editable=False,
        help_text="Ustawiane przez kreator po utworzeniu uczelni, kasowane po "
        "odpowiedzi na pytanie o integrację z PBN (zapis albo pominięcie). "
        "Uczelnie spoza kreatora mają tu zawsze False.",
    )
    dspace_aktywny = models.BooleanField(
        "Włącz eksport do DSpace",
        default=False,
        help_text="Gdy włączone, rekordy afiliowane do tej uczelni można "
        "wysyłać do jej instalacji DSpace.",
    )
    dspace_api_endpoint = models.URLField(
        "Adres API DSpace",
        blank=True,
        default="",
        help_text="np. https://repozytorium.uczelnia.pl/server/api",
    )
    dspace_api_username = models.CharField(
        "Użytkownik API DSpace", max_length=255, blank=True, default=""
    )
    dspace_api_password = EncryptedTextField("Hasło API DSpace", blank=True, default="")
    dspace_domyslny_jezyk_dc = models.CharField(
        "Domyślny język dc.language.iso",
        max_length=8,
        blank=True,
        default="pl",
    )
    dspace_authority_autorow = models.BooleanField(
        "Wysyłaj identyfikatory autorów (authority)",
        default=False,
        help_text="Gdy zaznaczone, każdy autor w eksporcie do DSpace dostaje "
        "w polu authority swój identyfikator z BPP, a jeśli ma ORCID — także "
        "ORCID (bpp:123|orcid:0000-0000-0000-000X). Dzięki temu repozytorium "
        "może linkować do strony autora w BPP. Zaznacz dopiero wtedy, gdy "
        "pole autora (dc.contributor.author) jest w DSpace kontrolowane "
        "słownikiem (authority-controlled) — inaczej DSpace odrzuci zapis.",
    )
    dspace_uzywa_handle = models.BooleanField(
        "Repozytorium używa handle",
        default=True,
        help_text="Odznacz, gdy repozytorium DSpace nie korzysta z handle "
        "(np. ma zaślepkowy prefiks 123456789 i nie jest zarejestrowane "
        "w Handle.net). BPP nie zapisuje wtedy handle rekordów i nie pokazuje "
        "go; link do pracy w repozytorium prowadzi przez UUID rekordu "
        "(adres repozytorium/items/(uuid)). Wpisany wcześniej handle jest "
        "pomijany.",
    )
    dspace_adres_ip = models.GenericIPAddressField(
        "Adres IP serwera repozytorium (połączenie bezpośrednie)",
        blank=True,
        null=True,
        default=None,
        help_text="Zwykle zostaw puste. Wypełnij tylko wtedy, gdy serwer BPP "
        "nie może połączyć się z repozytorium pod jego nazwą — np. nazwa "
        "repozytorium wskazuje na adres publiczny, a oba serwery stoją w tej "
        "samej sieci wewnętrznej bez możliwości wyjścia na ten adres. BPP "
        "łączy się wtedy z serwerem repozytorium bezpośrednio pod tym adresem "
        "IP (np. 172.16.1.10), nadal przedstawiając się nazwą hosta z adresu "
        "API DSpace i sprawdzając certyfikat TLS wystawiony na tę nazwę. "
        "Dotyczy wyłącznie połączeń z hostem z adresu API DSpace; linki "
        "do repozytorium pokazywane na stronach prac pozostają bez zmian. "
        "Adresy prywatne są dozwolone; lokalne (127.0.0.1, ::1) "
        "i link-local (169.254.x.x) — nie.",
    )
    dspace_link_przez_hdl = models.BooleanField(
        "Linki do repozytorium przez hdl.handle.net",
        default=False,
        help_text="Gdy zaznaczone, link „Repozytorium DSpace” na stronie pracy "
        "prowadzi przez globalny resolver https://hdl.handle.net/(handle). "
        "Zaznacz tylko wtedy, gdy prefiks handle repozytorium jest "
        "zarejestrowany i serwer handle repozytorium jest osiągalny z "
        "internetu. Gdy odznaczone, link prowadzi przez adres repozytorium "
        "(adres repozytorium/handle/(handle)) — to działa zawsze. Bez "
        "znaczenia, gdy repozytorium nie używa handle.",
    )

    ror_id = models.CharField(
        "Identyfikator ROR",
        max_length=64,
        blank=True,
        default="",
        validators=[waliduj_ror],
        help_text="Identyfikator w Research Organization Registry (ROR), np. https://ror.org/016f61126 — ma wbudowaną sumę kontrolną, więc literówka zostanie odrzucona. Używany w eksporcie "
        "CERIF/OpenAIRE jako identyfikator zewnętrzny instytucji; gdy pusty, "
        "nie zostanie wyeksportowany.",
    )

    api_v1_wlaczone = models.BooleanField(
        "Włącz REST API (/api/v1/)",
        default=True,
        help_text="Gdy odznaczone, publiczne REST API tej uczelni "
        "(/api/v1/) przestaje odpowiadać. NIE dotyczy kafelków do "
        "osadzania — te mają własny przełącznik niżej i działają "
        "niezależnie, żeby wyłączenie API nie psuło widgetów wklejonych "
        "na stronach WWW jednostek.",
    )

    api_v1_tylko_zalogowani = models.BooleanField(
        "REST API tylko dla zalogowanych",
        default=False,
        help_text="Gdy zaznaczone, niezalogowany klient dostaje 401 zamiast "
        "danych. Nie dotyczy kafelków do osadzania — te z założenia wiszą "
        "na publicznych stronach.",
    )

    api_v1_dane_bibliograficzne = models.BooleanField(
        "Udostępniaj dane bibliograficzne",
        default=True,
        help_text="Słowniki, struktura uczelni, autorzy, rekordy publikacji, "
        "źródła i wydawcy.",
    )

    api_v1_wyszukiwanie = models.BooleanField(
        "Udostępniaj wyszukiwanie",
        default=True,
        help_text="Endpoint /api/v1/szukaj/ — pełnotekstowe wyszukiwanie po "
        "wszystkich publikacjach. Kosztowny, objęty osobnym limitem zapytań.",
    )

    api_v1_kafelki = models.BooleanField(
        "Udostępniaj kafelki do osadzania",
        default=True,
        help_text="Endpointy /api/v1/recent_author_publications/ i "
        "/api/v1/recent_unit_publications/, z których korzysta widget "
        "bpp-publikacje.js. UWAGA: odznaczenie zgasi listy publikacji "
        "wklejone na stronach WWW jednostek i wydziałów.",
    )

    api_v1_narzedzia_redaktorskie = models.BooleanField(
        "Udostępniaj narzędzia redaktorskie",
        default=True,
        help_text="Zapytania DjangoQL (/api/v1/zapytanie/) i raport slotów "
        "uczelni. Wymagają konta redaktora także wtedy, gdy to pole jest "
        "zaznaczone — decyduje ono wyłącznie o tym, czy endpointy w ogóle "
        "istnieją.",
    )

    api_v1_redakcja = models.BooleanField(
        "Pozwól redagować rekordy przez API i asystentów AI (zapis)",
        default=False,
        help_text="Endpointy /api/v1/redakcja/: tworzenie i poprawianie "
        "wydawnictw ciągłych i zwartych, dołączanie plików, historia i "
        "przywracanie wersji — także przez asystenta AI (MCP). Zapisywać "
        "mogą tylko osoby z grupy „wprowadzanie danych” (i superużytkownicy), "
        "a aplikacja OAuth musi dostać od nich zgodę na zapis. Każda zmiana "
        "trafia do historii rekordu i da się ją cofnąć.",
    )

    mcp_wlaczone = models.BooleanField(
        "Włącz serwer MCP dla asystentów AI (/mcp)",
        default=True,
        help_text="Gdy odznaczone, asystenci AI nie połączą się z bibliografią "
        "tej uczelni: adresy /mcp i /mcp/auth odpowiadają 404, a strona /mcp/ "
        "informuje o wyłączeniu. NIE wyłącza REST API ani logowania OAuth "
        "(/o/) — korzystają z nich także inne integracje. Serwer MCP pobiera "
        "dane przez REST API, więc przy wyłączonym API jego narzędzia i tak "
        "nie zwrócą danych.",
    )

    eksport_cerif_wlaczony = models.BooleanField(
        "Włącz eksport CERIF/OpenAIRE",
        default=True,
        help_text="Gdy odznaczone, endpoint OAI-PMH z danymi w formacie "
        "CERIF-XML (OpenAIRE CRIS Guidelines) przestaje odpowiadać dla tej "
        "uczelni.",
    )
    eksport_cerif_osoby = models.BooleanField(
        "Eksportuj dane osób do CERIF/OpenAIRE",
        default=True,
        help_text="Gdy odznaczone, zestaw „openaire_cris_persons” pozostaje "
        "pusty, a autorzy pojawiają się wyłącznie jako encje osadzone "
        "w opisie publikacji: samo imię i nazwisko, bez własnych rekordów, "
        "bez ORCID-ów, bez afiliacji i bez historii zatrudnienia. Zestaw "
        "musi istnieć nawet pusty — wymagają tego wytyczne OpenAIRE.",
    )
    eksport_cerif_kwoty = models.BooleanField(
        verbose_name="Eksport CERIF: kwoty finansowania",
        default=False,
        help_text="Czy w eksporcie CERIF-XML wystawiać kwoty finansowania "
        "projektów. Domyślnie wyłączone — kwoty zostają w bazie "
        "do użytku wewnętrznego.",
    )
    pbn_kasuj_dyscypliny_selektywnie = models.BooleanField(
        "Kasuj oświadczenia selektywnie (per osoba)",
        default=True,
        help_text=(
            "Gdy zaznaczone: przy wysyłce pracy do PBN usuwane są tylko te "
            "oświadczenia, które w BPP zmieniły się albo zniknęły, a "
            "wysyłane tylko brakujące. Oświadczenia bez zmian zostają w PBN "
            "nietknięte (zachowują m.in. datę dodania). Gdy odznaczone: przy "
            "każdej wysyłce wszystkie oświadczenia pracy są w PBN usuwane i "
            "wysyłane od nowa."
        ),
    )
    pbn_api_nie_wysylaj_prac_bez_pk = models.BooleanField(
        "Nie wysyłaj do PBN prac z PK=0", default=False
    )

    pbn_api_afiliacja_zawsze_na_uczelnie = models.BooleanField(
        "Wysyłaj zawsze PBN UID uczelni jako afiliację",
        default=True,
        help_text="Jeżeli praca jest w jednostce z wypełnionym PBN UID bądź w jednostce "
        "innej-niż-obca, zatrudniającej-pracowników, to zaznaczenie tej opcji spowoduje, ze  zamiast PBN "
        "UID tej jednostki zostanie użyty PBN UID uczelni, co efektywnie "
        "spowoduje, że afiliacje w PBN będą na uczelnię, nie zaś na konkretną jednostkę. ",
    )

    pbn_api_user = models.ForeignKey(
        "bpp.BppUser",
        on_delete=SET_NULL,
        verbose_name="Użytkownik BPP dla PBN API",
        help_text="Użytkownik po stronie BPP który bedzie odpowiedzialny za operacje "
        "przeprowadzane w tle przez procesy działające na serwerze i pobierające dane z PBN np w nocy. Jeżeli ten "
        "użytkownik dokona autoryzacji w PBN za pomocą przeglądarki, to możliwe będzie również aktualizowanie "
        "(wgrywanie) rekordów przez niego na serwer PBN. ",
        blank=True,
        null=True,
    )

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

    @property
    def tytul_strony_glownej_wyswietlany(self):
        """Tytuł strony głównej; w wersji angielskiej domyślny (niezmieniony)
        tytuł zastępuje angielska nazwa systemu. Tytuł wpisany przez
        uczelnię pokazujemy bez zmian — to dane (FD 669)."""
        from django_bpp.jezyk import NAZWA_SYSTEMU, nazwa_systemu

        if translation.get_language() == "en" and self.tytul_strony_glownej_en:
            return self.tytul_strony_glownej_en
        if self.tytul_strony_glownej.strip() == NAZWA_SYSTEMU["pl"]:
            return nazwa_systemu()
        return self.tytul_strony_glownej

    @property
    def komunikat_strony_glownej_wyswietlany(self):
        """Komunikat strony głównej w języku strony; po angielsku wersja
        angielska, a bez niej polska (FD 669)."""
        if translation.get_language() == "en" and self.komunikat_strony_glownej_en:
            return self.komunikat_strony_glownej_en
        return self.komunikat_strony_glownej

    def wydzialy(self):
        """Widoczne jednostki najwyższego poziomu -- do pokazania na WWW w
        sekcji "Wybierz wydział".

        Faza B (#438): model ``Wydzial`` nie jest już renderowany na WWW
        jako osobna strona -- struktura organizacyjna to teraz drzewo
        ``Jednostka``. Zwracamy widoczne korzenie (``parent=None``); to ta
        sama definicja co ``jednostki()`` poniżej -- różnica jest wyłącznie
        w etykiecie/konfiguracji sekcji na stronie głównej (per-uczelnia).
        """
        from .jednostka import Jednostka

        return Jednostka.objects.filter(uczelnia=self, widoczna=True, parent=None)

    def jednostki(self):
        from .jednostka import Jednostka

        return Jednostka.objects.filter(uczelnia=self, widoczna=True, parent=None)

    def ma_jednostki_glowne_z_podjednostkami(self):
        """Czy w tej uczelni istnieje jednostka-korzeń mająca podjednostki?

        #438: włącza w multiseeku pole „Jednostka nadrzędna" (filtr po
        poddrzewie korzenia) dla uczelni, która NIE używa wydziałów, ale ma
        strukturę drzewa jednostek. Denorm ``Jednostka.wydzial`` wskazuje
        KORZEŃ poddrzewa i jest NULL dla samych korzeni, więc dowolny wiersz z
        ``wydzial != NULL`` to potomek — czyli jakiś korzeń MA podjednostki.
        Jeden indeksowany ``.exists()`` (FK ``wydzial`` jest zaindeksowany).
        """
        from .jednostka import Jednostka

        return Jednostka.objects.filter(uczelnia=self, wydzial__isnull=False).exists()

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

    #: Pola-adresy usług zewnętrznych, walidowane przy zmianie wartości.
    POLA_ADRESOW_INTEGRACJI = ("pbn_api_root", "dspace_api_endpoint")

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        # Wartości adresów z bazy — do wykrycia zmiany w clean() bez
        # dodatkowego zapytania.
        instance._zapisane_adresy_integracji = {
            pole: instance.__dict__[pole]
            for pole in cls.POLA_ADRESOW_INTEGRACJI
            if pole in instance.__dict__
        }
        return instance

    def _waliduj_dspace_adres_ip(self):
        if not self.dspace_adres_ip:
            return
        if not (self.dspace_api_endpoint or "").strip():
            raise ValidationError(
                {
                    "dspace_adres_ip": "Adres IP serwera repozytorium ma "
                    "sens tylko razem z adresem API DSpace — wpisz adres API "
                    "albo wyczyść to pole."
                }
            )
        try:
            waliduj_adres_ip_polaczenia_bezposredniego(self.dspace_adres_ip)
        except ValidationError as e:
            raise ValidationError({"dspace_adres_ip": e.messages}) from None

    def _waliduj_adresy_integracji(self):
        """Walidacja (bez DNS) adresów integracji — tylko pól zmienionych
        względem bazy, żeby istniejąca konfiguracja nie blokowała zapisu
        innych pól. Rozwiązanie nazwy hosta robi formularz admina."""
        zapisane = getattr(self, "_zapisane_adresy_integracji", {})
        bledy = {}
        for pole in self.POLA_ADRESOW_INTEGRACJI:
            wartosc = getattr(self, pole)
            if not wartosc or zapisane.get(pole) == wartosc:
                continue
            try:
                waliduj_url_integracji_offline(wartosc)
            except ValidationError as e:
                bledy[pole] = e.messages
        if bledy:
            raise ValidationError(bledy)

    #: Pola wskazujące aplikację PBN uczelni. Token użytkownika PBN wydaje
    #: w ramach konkretnej aplikacji — po zmianie aplikacji stare tokeny
    #: użytkowników tej uczelni do niczego się nie nadają.
    POLA_APLIKACJI_PBN = ("pbn_app_name", "pbn_api_root")

    @staticmethod
    def _aplikacja_pbn_do_porownania(nazwa, adres):
        # Końcowy „/” w adresie API nie zmienia aplikacji PBN.
        return (nazwa or "", (adres or "").rstrip("/"))

    def _zmieniono_aplikacje_pbn(self, update_fields=None) -> bool:
        if self.pk is None:
            return False
        if update_fields is not None and not set(update_fields) & set(
            self.POLA_APLIKACJI_PBN
        ):
            # Zapis częściowy, który aplikacji PBN nie dotyka — nawet jeśli
            # instancja w pamięci ma nieaktualną konfigurację, baza jej nie
            # zmieni, więc tokenów nie ruszamy.
            return False
        poprzednie = (
            type(self)
            ._base_manager.filter(pk=self.pk)
            .values_list(*self.POLA_APLIKACJI_PBN)
            .first()
        )
        if poprzednie is None:
            return False
        biezace = tuple(getattr(self, pole) for pole in self.POLA_APLIKACJI_PBN)
        return self._aplikacja_pbn_do_porownania(
            *poprzednie
        ) != self._aplikacja_pbn_do_porownania(*biezace)

    def _poprzedni_favicon(self, update_fields):
        if update_fields is not None and "favicon_ico" not in update_fields:
            return None
        if not self.pk:
            return ""
        return (
            type(self)
            ._base_manager.filter(pk=self.pk)
            .values_list("favicon_ico", flat=True)
            .first()
        ) or ""

    def _synchronizuj_favicon(self):
        """Nowa ikona → także model ``Favicon`` biblioteki favicon (``<link>``-i
        w ``bare.html``, per Site). Cache faviconu unieważniają sygnały
        zapisu (bpp/favicon_wersja.py)."""
        from favicon.models import Favicon

        if not self.site_id:
            return
        fav = Favicon.objects.filter(site_id=self.site_id, isFavicon=True).first()
        if not self.favicon_ico:
            if fav is not None:
                fav.isFavicon = False
                fav.save()
            return
        if fav is None:
            fav = Favicon(site_id=self.site_id, title=self.skrot or "BPP")
        with self.favicon_ico.open("rb") as plik:
            nazwa = self.favicon_ico.name.rsplit("/", 1)[-1]
            fav.faviconImage.save(nazwa, File(plik), save=False)
        fav.isFavicon = True
        fav.save()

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

    def _odswiez_logo_paska(self, update_fields):
        from bpp.util.logo_pasek import WARIANTY, odswiez_logo_paska

        for nazwa, wariant in WARIANTY.items():
            if update_fields is None or set(update_fields) & set(wariant.pola):
                odswiez_logo_paska(self, nazwa)

    @property
    def logo_na_pasku_url(self):
        """Adres logo na pasek menu (konfigurator wyglądu) albo ``None``.

        Przycięte (``logo_pasek``), gdy jest kadr; inaczej ``logo_svg``,
        a bez niego ``logo_www``."""
        for plik in (
            self.logo_pasek if self.logo_kadr or self.logo_usun_biale_tlo else None,
            self.logo_svg,
            self.logo_www,
        ):
            if plik:
                return plik.url
        return None

    @property
    def logo_ciemne_url(self):
        """Adres logo na ciemny pasek (przycięte albo plik) albo ``None``."""
        if not self.logo_ciemne:
            return None
        przetworzone = self.logo_ciemne_kadr or self.logo_ciemne_usun_biale_tlo
        if przetworzone and self.logo_ciemne_pasek:
            return self.logo_ciemne_pasek.url
        return self.logo_ciemne.url

    @property
    def logo_ciemne_klasy_css(self):
        if self.logo_ciemne_ramka:
            return f" bpp-logo-uczelni--ramka-{self.logo_ciemne_ramka}"
        return ""

    @property
    def logo_klasy_css(self):
        """Klasy ``<img>`` logo na pasku (_logo-uczelni.scss) — z wiodącą
        spacją, do dopisania po ``bpp-logo-uczelni``."""
        klasy = []
        if self.logo_ramka:
            klasy.append(f"bpp-logo-uczelni--ramka-{self.logo_ramka}")
        if self.logo_ciemne:
            klasy.append("bpp-logo-uczelni--tylko-jasny")
        elif self.logo_na_ciemnym_pasku:
            klasy.append(f"bpp-logo-uczelni--{self.logo_na_ciemnym_pasku}")
        return "".join(" " + k for k in klasy)

    def wosclient(self):
        """
        :rtype: bpp.util.wos_amr.BezpiecznyWoSClient
        """
        if not self.clarivate_username:
            raise ImproperlyConfigured("Brak użytkownika API w konfiguracji serwera")

        if not self.clarivate_password:
            raise ImproperlyConfigured("Brak hasła do API w konfiguracji serwera")

        from bpp.util.wos_amr import BezpiecznyWoSClient

        return BezpiecznyWoSClient(self.clarivate_username, self.clarivate_password)

    def pbn_client(
        self, pbn_user_token=None, *, deadline=None, max_retries=None
    ) -> "pbn_api.client.BppPBNClient":
        """
        Zwraca klienta PBNu związanego z TĄ uczelnią (``BppPBNClient``).

        Klient zna ``self`` jako swoją ``uczelnia`` — orchestracja czyta z niej
        flagi zamiast zgadywać ``get_default()`` (kluczowe dla multi-hosted).

        ``deadline`` (sekundy, łącznie z ponowieniami) i ``max_retries`` (próby
        GET) — dla widoków WWW krótsze niż domyślne w pbn-client, zob.
        ``bpp.const.PBN_LIMIT_CZASU_W_WIDOKU``.
        """
        from django.conf import settings
        from pbn_client.conf import settings as pbn_defaults

        from pbn_api import client
        from pbn_api.reporting import bpp_reporter

        class UczelniaTransport(client.RequestsTransport):
            def authorize(self, base_url, app_id, token):
                if not pbn_user_token:
                    raise WillNotExportError(
                        "Najpierw wykonaj autoryzację w PBN API za pomocą menu dostępnego "
                        "na głównej stronie (PBN → autoryzuj PBN API)"
                    )
                self.access_token = pbn_user_token
                return True

        if not self.pbn_app_name:
            raise ImproperlyConfigured("Brak nazwy aplikacji dla API PBN")

        if not self.pbn_app_token:
            raise ImproperlyConfigured("Brak tokena aplikacji dla API PBN")

        transport = UczelniaTransport(
            self.pbn_app_name,
            self.pbn_app_token,
            self.pbn_api_root,
            pbn_user_token,
            timeout=getattr(
                settings,
                "PBN_CLIENT_HTTP_TIMEOUT",
                pbn_defaults.PBN_CLIENT_HTTP_TIMEOUT,
            ),
            reporter=bpp_reporter,
            deadline=deadline,
            max_retries=max_retries,
        )
        return client.BppPBNClient(transport, uczelnia=self)

    @property
    def orcid_base_url(self):
        if self.orcid_sandbox:
            return "https://sandbox.orcid.org"
        return "https://orcid.org"

    @property
    def orcid_api_url(self):
        if self.orcid_sandbox:
            return "https://pub.sandbox.orcid.org/v3.0"
        return "https://pub.orcid.org/v3.0"

    @property
    def orcid_enabled(self):
        return bool(self.orcid_client_id and self.orcid_client_secret)

    def oai_repository_identifier(self) -> str:
        """Środkowy człon identyfikatorów OAI-PMH tej uczelni.

        Domyślnie domena serwisu, ale jawne ustawienie
        ``oai_identyfikator_repozytorium`` pozwala zachować dotychczasowe
        identyfikatory po zmianie domeny (są one trwałym kluczem rekordu po
        stronie harvesterów).

        Używane zarówno przez feed ``oai_dc`` dla Primo, jak i przez eksport
        CERIF — obie warstwy muszą wydawać identyfikatory z tego samego
        namespace'u.
        """
        return self.oai_identyfikator_repozytorium.strip() or self.site.domain

    def api_v1_grupa_wlaczona(self, grupa: GrupaApiV1) -> bool:
        """Czy dana grupa endpointów ``/api/v1/`` jest włączona.

        Nazwa pola wyprowadzana z wartości enuma — jedno miejsce zamiast
        czterech gałęzi ``if``.
        """
        return getattr(self, f"api_v1_{grupa.value}")

    def ukryte_statusy(self, dla_funkcji: str) -> list[int]:
        """
        :param dla_funkcji: nazwa kanału (pola :class:`Ukryj_Status_Korekty`):
            "multiwyszukiwarka", "podglad", "raporty", "rankingi", "sloty",
            "api" (REST API JSON oraz OAI-PMH dla Primo) albo "cerif"
            (eksport CERIF/OpenAIRE)
        :return: lista numerów PK obiektów :class:`bpp.models.system.Status_Korekty`
        """
        return self.ukryj_status_korekty_set.filter(**{dla_funkcji: True}).values_list(
            "status_korekty", flat=True
        )

    def _sprawdz_uprawnienie_zalogowany(self, request, ignoruj_grupe):
        """Helper method to check permissions for logged-in users."""
        if request.user.is_anonymous:
            return False

        if request.user.is_superuser:
            return True

        if str(ignoruj_grupe) != "ignoruj_grupe":
            return request.user.groups.filter(name=GR_RAPORTY_WYSWIETLANIE).exists()

        return True

    def sprawdz_uprawnienie(self, attr, request, ignoruj_grupe=None):
        res = getattr(self, f"pokazuj_{attr}")

        if res == OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE:
            return True

        if res == OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM:
            return self._sprawdz_uprawnienie_zalogowany(request, ignoruj_grupe)

        if res == OpcjaWyswietlaniaField.POKAZUJ_GDY_W_ZESPOLE:
            return not request.user.is_anonymous and request.user.is_staff

        if res == OpcjaWyswietlaniaField.POKAZUJ_NIGDY:
            return False

        raise NotImplementedError()

    def autorzy_z_uczelni(self):
        # Zwróc listę wszystkich autorów, którzy są przypisani do
        # nie-obcych jednostek
        from bpp.models.autor import Autor

        return Autor.objects.filter(
            autor_jednostka__jednostka__skupia_pracownikow=True,
            autor_jednostka__jednostka__uczelnia=self,
            autor_jednostka__jednostka__pk__gte=0,
        ).distinct()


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
