"""
This file was generated with the custommenu management command, it contains
the classes for the admin menu, you can customize this class as you want.

To activate your custom menu add the following to your settings.py::
    ADMIN_TOOLS_MENU = 'django_bpp.menu.CustomMenu'
"""

from admin_tools.menu import Menu, items
from django.conf import settings
from django.template.defaultfilters import capfirst
from django.urls import reverse
from django.utils.functional import lazy as _lazy
from django.utils.translation import gettext_lazy as _
from polish_inflection import MIANOWNIK, MNOGA, odmien_lub_wyraz

from bpp.const import (
    GR_ADMINISTRACJA,
    GR_EKSPORT_DSPACE,
    GR_WPROWADZANIE_DANYCH,
    GR_ZGLOSZENIA_PUBLIKACJI,
)
from bpp.nazwy import lemat


def _tytul(uid, liczba=None):
    lem = lemat(uid)
    if liczba:
        forma = odmien_lub_wyraz(lem, MIANOWNIK, liczba)
    else:
        forma = odmien_lub_wyraz(lem, MIANOWNIK)
    return capfirst(forma)


_tytul_lazy = _lazy(_tytul, str)

PBN_MENU = [
    ("Instytucje", "/admin/pbn_api/institution"),
    ("Konferencje", "/admin/pbn_api/conference"),
    ("Zrodla", "/admin/pbn_api/journal"),
    ("Wydawcy", "/admin/pbn_api/publisher"),
    ("Naukowcy", "/admin/pbn_api/scientist"),
    ("Osoby z instytucji", "/admin/pbn_api/osobazinstytucji"),
    ("Publikacje", "/admin/pbn_api/publication"),
    ("Publikacje instytucji V1", "/admin/pbn_api/publikacjainstytucji"),
    ("Publikacje instytucji V2", "/admin/pbn_api/publikacjainstytucji_v2"),
    ("Słowniki dyscyplin", "/admin/pbn_api/disciplinegroup"),
    ("Dyscypliny", "/admin/pbn_api/discipline"),
    ("Tłumacz dyscyplin", "/admin/pbn_api/tlumaczdyscyplin"),
    # Chowamy publikacjie instytucji z menu - niech sobie zostaną dostępne z innego
    # miejsca, ale nie są one generalnie potrzebne (mpasternak, 1.09.2021)
    # ("Publikacje instytucji", "/admin/pbn_api/publikacjainstytucji"),
    ("Oświadczenia instytucji", "/admin/pbn_api/oswiadczenieinstytucji"),
    ("Przesłane dane", "/admin/pbn_api/sentdata"),
    ("Niepożądane odpowiedzi PBN", "/admin/pbn_api/pbnodpowiedziniepozadane"),
    ("Kolejka eksportu", "/admin/pbn_export_queue/pbn_export_queue"),
    (
        "Deduplikator autorów - nie duplikaty",
        "/admin/deduplikator_autorow/notaduplicate/",
    ),
]


# Konfiguracja eksportu do DSpace — „Dane systemowe”.
DSPACE_KONFIGURACJA_MENU = [
    ("Mapowania DSpace", "/admin/dspace_api/mapowanie_dspace/"),
    ("Reguły kolekcji DSpace", "/admin/dspace_api/regula_kolekcji_dspace/"),
    ("Wysyłki do DSpace", "/admin/dspace_api/senttodspace/"),
]

# Powiązania prac z repozytorium to praca redakcyjna — „Wprowadzanie danych”.
DSPACE_ODPOWIEDNIKI_MENU = [
    ("Odpowiedniki w DSpace", "/admin/dspace_api/odpowiednik_dspace/"),
    (
        "Wyszukiwanie odpowiedników w DSpace",
        "/admin/dspace_api/dopasowanie_dspace/",
    ),
]

DSPACE_MENU = [*DSPACE_KONFIGURACJA_MENU, *DSPACE_ODPOWIEDNIKI_MENU]


SYSTEM_MENU = [
    ("Charaktery formalne", "/admin/bpp/charakter_formalny/"),
    ("Crossref Mapper", "/admin/bpp/crossref_mapper/"),
    ("Charakter PBN", "/admin/bpp/charakter_pbn/"),
    *DSPACE_KONFIGURACJA_MENU,
    ("Dyscypliny naukowe", "/admin/bpp/dyscyplina_naukowa/"),
    ("Formularze - wartości domyślne", "/admin/formdefaults/formrepresentation/"),
    ("Funkcje w jednostce", "/admin/bpp/funkcja_autora/"),
    ("Granty", "/admin/bpp/grant/"),
    ("Grupy pracownicze", "/admin/bpp/grupa_pracownicza/"),
    (
        "Import POL-on: grupy stanowisk",
        "/admin/import_polon/importpolonoverride/",
    ),
    ("Instytucje finansujące", "/admin/bpp/instytucja_finansujaca/"),
    ("Języki", "/admin/bpp/jezyk/"),
    ("OpenAccess: wydawnictwa ciągłe", "/admin/bpp/tryb_openaccess_wydawnictwo_ciagle"),
    ("OpenAccess: wydawnictwa zwarte", "/admin/bpp/tryb_openaccess_wydawnictwo_zwarte"),
    ("OpenAccess: czas udostępnienia", "/admin/bpp/czas_udostepnienia_openaccess"),
    ("OpenAccess: licencja", "/admin/bpp/licencja_openaccess"),
    ("OpenAccess: wersja tekstu", "/admin/bpp/wersja_tekstu_openaccess"),
    ("Organy przyznające nagrody", "/admin/bpp/organprzyznajacynagrody/"),
    ("Rodzaje autorów - ewaluacja", "/admin/ewaluacja_common/rodzaj_autora/"),
]

SYSTEM_MENU_2 = [
    ("Rodzaje jednostek", "/admin/bpp/rodzajjednostki/"),
    ("Rodzaje źródeł", "/admin/bpp/rodzaj_zrodla/"),
    ("Rodzaje praw patentowych", "/admin/bpp/rodzaj_prawa_patentowego/"),
    # FD 697: słowniki POL-on osiągnięć artystycznych.
    (
        "Osiągnięcia artystyczne: rodzaje",
        "/admin/osiagniecia_artystyczne/rodzaj_osiagniecia/",
    ),
    (
        "Osiągnięcia artystyczne: typy",
        "/admin/osiagniecia_artystyczne/typ_osiagniecia/",
    ),
    (
        "Osiągnięcia artystyczne: zasięgi",
        "/admin/osiagniecia_artystyczne/zasieg_osiagniecia/",
    ),
    ("Kraje (słownik POL-on)", "/admin/osiagniecia_artystyczne/kraj/"),
    ("Stanowiska dydaktyczne", "/admin/bpp/stanowiskodydaktyczne/"),
    ("Statusy korekt", "/admin/bpp/status_korekty/"),
    ("Stopnie służbowe", "/admin/bpp/stopiensluzbowy/"),
    ("Typy identyfikatorów autorów", "/admin/bpp/typ_identyfikatora_autora/"),
    ("Typy MNiSW", "/admin/bpp/typ_kbn/"),
    ("Typy odpowiedzialności", "/admin/bpp/typ_odpowiedzialnosci/"),
    ("Tytuły", "/admin/bpp/tytul/"),
    ("Wydawcy", "/admin/bpp/wydawca/"),
    ("Wymiary etatów", "/admin/bpp/wymiar_etatu/"),
    ("Widoczność opcji wyszukiwarki", "/admin/bpp/bppmultiseekvisibility/"),
    ("Zewnętrzne bazy danych", "/admin/bpp/zewnetrzna_baza_danych/"),
    ("Źródło informacji", "/admin/bpp/zrodlo_informacji/"),
]

RAPORTY_MENU = [
    # "Raporty w menu strony" decydują, co i komu pokazuje menu "raporty" na
    # stronie; reszta to "silnik" flexible-reports (szablon, dane, kolumny).
    ("Raporty w menu strony", "/admin/nowe_raporty/definicjaraportu/"),
    ("Raporty", "/admin/flexible_reports/report/"),
    ("Źródła danych", "/admin/flexible_reports/datasource/"),
    ("Tabele", "/admin/flexible_reports/table/"),
]

KONFIGURATOR_WYGLADU = ("Konfigurator wyglądu", "/bpp/konfigurator-wygladu/")

WEB_MENU = [
    ("Serwisy", "/admin/sites/site/"),
    ("Blog", "/admin/siteblog/article/"),
    ("Favicon", "/admin/favicon/"),
    ("Szablony", "/admin/dbtemplates/template/"),
    ("Powiązania szablonów dla opisu", "/admin/bpp/szablondlaopisubibliograficznego/"),
    # Wygląd strony WWW (kolory, czcionki, menu) — konfigurator wyglądu
    # (superużytkownik, grupy „web” i „administracja”: bpp.konfigurator_dostep).
    KONFIGURATOR_WYGLADU,
    # Własne tłumaczenia napisów strony angielskiej (FD 669).
    ("Tłumaczenia (wersja angielska)", "/admin/bpp/tlumaczenie/"),
]

STRUKTURA_MENU = [
    (_tytul_lazy("UCZELNIA"), "/admin/bpp/uczelnia/"),
    # Faza B (#438), III-3: WydzialAdmin usunięty razem z inline/resource.
    # Faza C: model Wydzial usunięty w całości (migracja 0467).
    # Zarządzanie „wydziałami" przeszło na korzenie drzewa MPTT w
    # JednostkaAdmin (ta sama konsolidacja co strona publiczna w III-2) —
    # link filtruje listę do węzłów bez rodzica, czyli odpowiedników dawnych
    # Wydziałów. Zobacz też ``_should_hide_wydzial`` niżej (sprawdza ETYKIETĘ
    # tego wpisu, NIE URL — URL już nie zawiera słowa „wydzial").
    (_tytul_lazy("WYDZIAL", MNOGA), "/admin/bpp/jednostka/?parent__isnull=True"),
    (_tytul_lazy("JEDNOSTKA", MNOGA), "/admin/bpp/jednostka/"),
    ("Kierunki studiów", "/admin/bpp/kierunek_studiow/"),
]

# Wyciągnięte do stałej, bo pozycja jest filtrowana po URL-u w
# _add_group_submenus — dzięki temu filtr nie może rozjechać się z listą.
ZGLOSZENIA_PUBLIKACJI_URL = "/admin/zglos_publikacje/zgloszenie_publikacji/"

OSIAGNIECIA_ARTYSTYCZNE_URL = "/admin/osiagniecia_artystyczne/osiagniecie_artystyczne/"

# Pierwsza kolumna „Wprowadzania danych”: autorzy, źródła, publikacje.
# Kolumny mają być mniej więcej równej długości (pilnuje tego test_menu.py).
REDAKTOR_MENU_1 = [
    ("Autorzy", "/admin/bpp/autor/"),
    ("Profile autorów", "/admin/bpp/profilautora/"),
    (
        "Autorzy - udziały",
        "/admin/ewaluacja_liczba_n/iloscudzialowdlaautorazarok/",
    ),
    ("Źródła", "/admin/bpp/zrodlo/"),
    # Logi przemapowań źródeł — tylko do odczytu (FD#508).
    ("Przemapowania źródeł", "/admin/przemapuj_zrodlo/przemapowazrodla/"),
    (
        "Przemapowania źródeł PBN",
        "/admin/przemapuj_zrodla_pbn/przemapowaniezrodla/",
    ),
    ("Serie wydawnicze", "/admin/bpp/seria_wydawnicza/"),
    ("Konferencje", "/admin/bpp/konferencja/"),
    ("Wydawcy", "/admin/bpp/wydawca/"),
    ("Wydawnictwa ciągłe", "/admin/bpp/wydawnictwo_ciagle/"),
    ("Wydawnictwa zwarte", "/admin/bpp/wydawnictwo_zwarte/"),
    ("Prace doktorskie", "/admin/bpp/praca_doktorska/"),
]

# Druga kolumna „Wprowadzania danych”: dalszy ciąg rekordów, potem dyscypliny,
# odpowiedniki, zgłoszenia.
REDAKTOR_MENU_2 = [
    ("Prace habilitacyjne", "/admin/bpp/praca_habilitacyjna/"),
    ("Patenty", "/admin/bpp/patent/"),
    ("Projekty", "/admin/bpp/projekt/"),
    # FD 697: także zgłoszenia osiągnięć od pracowników (status „zgłoszone”).
    ("Osiągnięcia artystyczne", OSIAGNIECIA_ARTYSTYCZNE_URL),
    ("Powiązania autorów z dyscyplinami", "/admin/bpp/autor_dyscyplina/"),
    (
        "Rozbieżności dyscyplin",
        "/admin/rozbieznosci_dyscyplin/rozbieznosciview/",
    ),
    (
        "Rozbieżności dyscyplin źródeł",
        "/admin/rozbieznosci_dyscyplin/rozbieznoscizrodelview/",
    ),
    (
        "Pobieranie odpowiedników z PBN",
        "/admin/pbn_integrator/pobieranieodpowiednikowpbn/",
    ),
    *DSPACE_ODPOWIEDNIKI_MENU,
    ("Zgłoszenia publikacji", ZGLOSZENIA_PUBLIKACJI_URL),
    ("Importer publikacji", "/importer_publikacji/"),
]

REDAKTOR_MENU = REDAKTOR_MENU_1 + REDAKTOR_MENU_2

ADMIN_MENU = [
    ("Grupy", "/admin/auth/group/"),
    ("Użytkownicy", "/admin/bpp/bppuser/"),
    ("Ustawienia systemu", "/admin/constance/config/"),
    ("Formularze wyszukiwania", "/admin/multiseek/searchform/"),
    (
        "Obsługa zgłoszeń prac - wydziały",
        "/admin/zglos_publikacje/obslugujacy_zgloszenia_wydzialow/",
    ),
    (
        "Kolumny w module redagowania",
        "/admin/dynamic_admin_columns/modeladmin/",
    ),
    ("Wersje przeliczeń", "/admin/bpp/wersja_przeliczenia/"),
    ("Dawne adresy stron", "/admin/bpp/staryslug/"),
]

# Kto musi mieć logowanie dwuskładnikowe — ustawia tylko superużytkownik.
WYMOG_2FA = ("Wymóg logowania dwuskładnikowego", "/admin/dwuskladnikowe/wymog2fa/")

# Pytania, odpowiedzi modelu i koszty (``ai_search``).
DZIENNIK_AI = ("Dziennik zapytań AI", "/admin/ai_search/aisearchquery/")
ROZMOWY_AI = ("Rozmowy z AI", "/admin/ai_search/rozmowa/")

# Integracja z API POL-on 2 — tylko superużytkownik (dane osobowe pracowników).
POLON_API_MENU = [
    ("Moje połączenie z POL-on", "/polon/"),
    ("Pobrane rekordy — wszystkie", "/admin/polon_api/polonrekord/"),
    ("Pracownicy", "/admin/polon_api/polonpracownik/"),
    ("Projekty naukowe", "/admin/polon_api/polonprojekt/"),
    ("Patenty", "/admin/polon_api/polonpatent/"),
    ("Osiągnięcia artystyczne", "/admin/polon_api/polonosiagniecie/"),
    ("Struktura uczelni", "/admin/polon_api/polonjednostka/"),
    ("Pobrania", "/admin/polon_api/polonpobranie/"),
    ("Importy autorów", "/admin/polon_api/importautorowpolon/"),
    ("Importy dyscyplin z XLS", "/import_polon/dane/"),
    ("Połączenia użytkowników", "/admin/polon_api/polontoken/"),
    ("Uczelnie w POL-on", "/admin/polon_api/poloninstytucja/"),
]

DOCKER_SERVICES_MENU = [
    ("Grafana", "/grafana/"),
    ("Dozzle (logi)", "/dozzle/"),
    ("Flower (Celery)", "/flower/"),
]


# Panel stoi obok licznika z bpp-deploy. Przy skrypcie z obcej domeny Umami jest
# gdzie indziej i pod /umami/ nic nie ma.
UMAMI_MENU = ("Statystyki odwiedzin (Umami)", "/umami/")


def _jest_panel_umami():
    return bool(
        settings.UMAMI_ENABLED
        and settings.UMAMI_WEBSITE_ID
        and settings.UMAMI_SCRIPT_URL.startswith("/")
    )


def submenu(label, tuples, icon_class=None):
    menu_item = items.MenuItem(
        label, children=[items.MenuItem(label, link) for label, link in tuples]
    )
    if icon_class:
        menu_item.css_classes = [icon_class]
    return menu_item


def submenu_multicolumn(label, *kolumny, icon_class=None):
    """Podmenu w dwóch albo trzech kolumnach (szerokości: ``admin-menu.css``)."""
    children = []
    for nr, pozycje in enumerate(kolumny, start=1):
        for item_label, link in pozycje:
            menu_item = items.MenuItem(item_label, link)
            menu_item.css_classes = [f"column-{nr}"]
            children.append(menu_item)

    parent = items.MenuItem(label, children=children)
    parent.css_classes = ["has-columns"]
    if len(kolumny) == 3:
        parent.css_classes.append("has-3-columns")
    if icon_class:
        parent.css_classes.append(icon_class)
    return parent


def _podziel_na_kolumny(pozycje, ile):
    """Podziel listę na ``ile`` kolejnych części równej długości (±1)."""
    dlugosc, reszta = divmod(len(pozycje), ile)
    kolumny, start = [], 0
    for nr in range(ile):
        koniec = start + dlugosc + (nr < reszta)
        kolumny.append(pozycje[start:koniec])
        start = koniec
    return kolumny


# First 5 theme options for column 1
THEME_ITEMS_COL1 = [
    ("Domyślny (ciemny)", "default", "theme-selector-default"),
    ("Klasyczny jasny", "classic-light", "theme-selector-classic-light"),
    ("Granatowy akademicki", "navy-academic", "theme-selector-navy-academic"),
    ("Szary profesjonalny", "gray-professional", "theme-selector-gray-professional"),
    ("Kremowo-zielony", "cream-green", "theme-selector-cream-green"),
]

# Remaining theme options for column 2
THEME_ITEMS_COL2 = [
    ("Minimalistyczny jasny", "minimal-light", "theme-selector-minimal-light"),
    ("Złoty", "golden", "theme-selector-golden"),
    ("Srebrny", "srebrny", "theme-selector-srebrny"),
    ("Brat Ludwika", "mario-bros", "theme-selector-mario-bros"),
    ("Brat Mariana", "luigi", "theme-selector-luigi"),
]

# Font options for column 2
FONT_ITEMS = [
    ("Domyślna czcionka", "default", "font-selector-default"),
    ("Inter", "inter-small", "font-selector-inter-small"),
    ("Open Sans", "opensans-small", "font-selector-opensans-small"),
    ("Roboto", "roboto-small", "font-selector-roboto-small"),
    ("Lato", "lato-small", "font-selector-lato-small"),
    ("Source Sans Pro", "sourcesans-small", "font-selector-sourcesans-small"),
    ("Segoe UI", "segoeui-small", "font-selector-segoeui-small"),
    ("Arial", "arial-small", "font-selector-arial-small"),
    ("Verdana", "verdana-small", "font-selector-verdana-small"),
    ("Calibri", "calibri-small", "font-selector-calibri-small"),
]


def _styled_item(label, url, css_classes):
    item = items.MenuItem(label, url=url)
    item.css_classes = css_classes
    return item


def _should_hide_wydzial(request):
    """Czy ukryć pozycję „wydział" w menu Struktura (na podst. ustawień/uczelni).

    Multi-hosted: uczelnia z requestu (który host oglądamy), NIE get_default() —
    przywrócone po scaleniu dev, którego refaktor C901 wrócił do get_default().
    """
    from bpp.models import Uczelnia

    uczelnia = Uczelnia.objects.get_for_request(request)
    uzywaj_wydzialow = True
    if uczelnia is not None:
        uzywaj_wydzialow = uczelnia.uzywaj_wydzialow

    # Guard po ETYKIECIE (nie po URL-u) — od III-3 URL wpisu wskazuje
    # przefiltrowany JednostkaAdmin (``/admin/bpp/jednostka/?parent__isnull=
    # True``), więc już nie zawiera słowa „wydzial".
    return (not uzywaj_wydzialow) and "wydzia" in str(STRUKTURA_MENU[1][0]).lower()


def _menu_polon_api(user):
    if not user.is_superuser:
        return []
    return [submenu("POL-on API", POLON_API_MENU, "menu-icon-api menu-icon-polon")]


def _menu_redaktora(user, groups):
    """„Wprowadzanie danych” w dwóch kolumnach."""
    # "Zgłoszenia publikacji" widzą tylko członkowie GR_ZGLOSZENIA_PUBLIKACJI
    # (i superuser). Pozycję filtrujemy PRZED zbudowaniem poddrzewa. Dawniej
    # kasował ją `del menu.children[-1].children[-1]` już po dodaniu, co było
    # błędne na dwa sposoby:
    #   1. gdy użytkownik nie miał grupy `wprowadzanie danych`, poddrzewo
    #      w ogóle nie powstawało — indeks [-1] celował wtedy w cudze
    #      poddrzewo albo w pustą listę, dając IndexError, czyli HTTP 500 na
    #      KAŻDEJ stronie admina (dotyczyło m.in. osoby z samą grupą
    #      `administracja`, czyli typowego zarządcy użytkowników);
    #   2. ostatnią pozycją REDAKTOR_MENU jest "Importer publikacji", nie
    #      "Zgłoszenia publikacji" — kasowana była zła pozycja, a zgłoszenia
    #      zostawały widoczne dla kogoś, kto nie miał do nich uprawnienia.
    redaktor_menu = REDAKTOR_MENU
    if not (user.is_superuser or GR_ZGLOSZENIA_PUBLIKACJI in groups):
        redaktor_menu = [
            pozycja
            for pozycja in REDAKTOR_MENU
            if pozycja[1] != ZGLOSZENIA_PUBLIKACJI_URL
        ]
    return submenu_multicolumn(
        "Wprowadzanie danych",
        [p for p in redaktor_menu if p in REDAKTOR_MENU_1],
        [p for p in redaktor_menu if p in REDAKTOR_MENU_2],
        icon_class="menu-icon-edit",
    )


def _add_group_submenus(menu, user, groups, request):
    """Dodaj poddrzewa menu zależne od grup/uprawnień użytkownika."""

    def flt(n1, n2, v, icon_class=None):
        if user.is_superuser or n1 in groups:
            menu.children += [
                submenu(n2, v, icon_class),
            ]

    flt("web", "WWW", WEB_MENU, "menu-icon-web")
    if not user.is_superuser and "web" not in groups and GR_ADMINISTRACJA in groups:
        # Administracja bez grupy „web”: z zakładki WWW tylko konfigurator.
        menu.children += [
            submenu("WWW", [KONFIGURATOR_WYGLADU], "menu-icon-web"),
        ]
    flt("dane systemowe", "PBN API", PBN_MENU, "menu-icon-api menu-icon-pbn")
    # Zaraz za PBN API: integracja z API POL-on 2 (dane osobowe pracowników)
    # — tylko superużytkownik.
    menu.children += _menu_polon_api(user)

    widzi_dane_systemowe = user.is_superuser or "dane systemowe" in groups
    if widzi_dane_systemowe:
        menu.children += [
            submenu_multicolumn(
                "Dane systemowe",
                *_podziel_na_kolumny(SYSTEM_MENU + SYSTEM_MENU_2, 3),
                icon_class="menu-icon-settings",
            ),
        ]
    elif GR_EKSPORT_DSPACE in groups:
        # Pozycje DSpace są w "Danych systemowych"; członek samej grupy
        # eksportu do DSpace dostaje je w osobnym, małym poddrzewie.
        menu.children += [
            submenu("DSpace", DSPACE_MENU, "menu-icon-api menu-icon-dspace")
        ]

    # Multi-host: decyzja o ukryciu wydziału jest per-host (get_for_request),
    # więc buduj LOKALNĄ kopię listy zamiast mutować globalne STRUKTURA_MENU —
    # dawny pop(1) trwale kasował wydział dla całego workera, przez co pierwszy
    # host ukrywający wydział decydował za wszystkie kolejne hosty.
    struktura_menu = STRUKTURA_MENU
    if _should_hide_wydzial(request):
        struktura_menu = [item for i, item in enumerate(STRUKTURA_MENU) if i != 1]

    flt("struktura", "Struktura", struktura_menu, "menu-icon-structure")

    if user.is_superuser or GR_WPROWADZANIE_DANYCH in groups:
        menu.children += [_menu_redaktora(user, groups)]

    flt("raporty", "Raporty", RAPORTY_MENU, "menu-icon-reports")
    flt("administracja", "Administracja", ADMIN_MENU, "menu-icon-admin")

    # Add Docker services to Administracja menu (superusers only)
    if user.is_superuser:
        menu.children[-1].children.append(items.MenuItem(*WYMOG_2FA))
        menu.children[-1].children.append(items.MenuItem(*DZIENNIK_AI))
        menu.children[-1].children.append(items.MenuItem(*ROZMOWY_AI))
        uslugi = DOCKER_SERVICES_MENU + ([UMAMI_MENU] if _jest_panel_umami() else [])
        for label, url in uslugi:
            menu.children[-1].children.append(items.MenuItem(label, url))


def _build_user_menu(user):
    """Zbuduj menu „Mój profil" (akcje użytkownika + motywy + czcionki)."""
    username = (
        user.first_name or user.username or user.get_short_name() or user.get_username()
    )

    # Kolumna 1: akcje użytkownika i wszystkie motywy
    column1_children = [_styled_item(username, "#", ["column-1"])]

    if user.has_usable_password():
        column1_children.append(
            _styled_item(
                str(_("Change password")),
                reverse("admin:password_change"),
                ["column-1"],
            )
        )

    column1_children.append(
        # Wylogowanie wymaga POST — link obsługuje bpp/js/admin-wylogowanie.js.
        _styled_item(str(_("Log out")), "#wyloguj", ["column-1"])
    )
    liczba_akcji = len(column1_children)
    column1_children.append(_styled_item("---", "#", ["theme-separator", "column-1"]))
    for theme_name, theme_key, css_class in THEME_ITEMS_COL1:
        column1_children.append(
            _styled_item(
                theme_name,
                f"#theme-{theme_key}",
                ["theme-selector-item", css_class, "column-1"],
            )
        )

    for theme_name, theme_key, css_class in THEME_ITEMS_COL2:
        column1_children.append(
            _styled_item(
                theme_name,
                f"#theme-{theme_key}",
                ["theme-selector-item", css_class, "column-1"],
            )
        )

    # Kolumna 2: czcionki. Puste pozycje nad nimi — tyle, ile akcji
    # użytkownika nad motywami — żeby kreska nad czcionkami stała na
    # wysokości kreski nad motywami.
    column2_children = []
    for _i in range(liczba_akcji):
        column2_children.append(_styled_item("", "#", ["menu-spacer", "column-2"]))

    column2_children.append(_styled_item("---", "#", ["font-separator", "column-2"]))
    for font_name, font_key, css_class in FONT_ITEMS:
        column2_children.append(
            _styled_item(
                font_name,
                f"#font-{font_key}",
                ["font-selector-item", css_class, "column-2"],
            )
        )

    # Combine all children in order (column1 first, then column2)
    user_menu = items.MenuItem(
        "Mój profil", children=column1_children + column2_children
    )
    user_menu.css_classes = ["menu-icon-user", "has-columns"]
    return user_menu


class CustomMenu(Menu):
    def __init__(self, **kwargs):
        Menu.__init__(self, **kwargs)

        # Add BPP logo/home link as first item
        bpp_home = items.MenuItem("BPP", url="/")
        bpp_home.css_classes = ["menu-icon-home"]

        self.children += [
            bpp_home,
            items.MenuItem(str(_("Dashboard")), reverse("admin:index")),
            # items.Bookmarks(),  # Hidden - user requested to hide bookmarks menu
        ]

    def init_with_context(self, context):
        user = context["request"].user
        if not hasattr(user, "__admin_menu_groups"):
            user.__admin_menu_groups = [x.name for x in user.cached_groups]
        groups = user.__admin_menu_groups

        # Dashboard is now second item (index 1), add icon
        if len(self.children) >= 2:
            self.children[1].css_classes = ["menu-icon-dashboard"]  # Dashboard (Panel)

        _add_group_submenus(self, user, groups, context["request"])
        self.children.append(_build_user_menu(user))

        return super().init_with_context(context)
