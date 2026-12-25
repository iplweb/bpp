"""Charakteryzacyjne testy dla django_bpp.menu.CustomMenu.init_with_context.

Pinują OBECNE zachowanie budowania menu admina zależnie od grup/uprawnień
użytkownika, aby umożliwić bezpieczny refactor (zdjęcie C901).

Dawne quirki, NAPRAWIONE (testy poniżej pilnują poprawnego zachowania):
- użytkownik bez grup i nie-superuser dostawał IndexError → HTTP 500 na
  każdej stronie admina (usuwanie z pustego poddrzewa),
- usuwanie "zgłoszeń" kasowało OSTATNI element REDAKTOR_MENU
  ("Importer publikacji"), zostawiając widoczne "Zgłoszenia publikacji".

Oba wynikały z filtrowania PO zbudowaniu poddrzewa (``del children[-1]``);
teraz lista jest filtrowana PRZED jego zbudowaniem.

Ukrywanie wydziału buduje LOKALNĄ kopię STRUKTURA_MENU (nie mutuje globala —
multi-host); fixtura snapshotu została jako defense-in-depth.
"""

import pytest
from django.contrib.auth.models import Group
from django.test import RequestFactory
from model_bakery import baker

from bpp.tests.util import any_uczelnia
from django_bpp import menu as menu_module
from django_bpp.menu import CustomMenu


@pytest.fixture(autouse=True)
def _snapshot_struktura_menu():
    """Defense-in-depth: przywróć STRUKTURA_MENU po teście, gdyby jakiś kod
    mutował globalną listę (obecnie ukrywanie wydziału robi lokalną kopię)."""
    saved = list(menu_module.STRUKTURA_MENU)
    yield
    menu_module.STRUKTURA_MENU[:] = saved


def _menu_for(user):
    rf = RequestFactory()
    req = rf.get("/admin/")
    req.user = user
    m = CustomMenu()
    m.init_with_context({"request": req})
    return m


def _labels(menu):
    return [str(c.title) for c in menu.children]


def _child(menu, label):
    return next(c for c in menu.children if str(c.title) == label)


@pytest.mark.django_db
def test_menu_raporty_zaczyna_sie_od_raportow_w_menu_strony():
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True)
    raporty = _child(_menu_for(u), "Raporty")
    pierwsza = raporty.children[0]
    assert str(pierwsza.title) == "Raporty w menu strony"
    assert pierwsza.url == "/admin/nowe_raporty/definicjaraportu/"


# FD 669: testy biegną po polsku (jak panel), więc „Dashboard” to „Panel”.
@pytest.mark.django_db
def test_superuser_widzi_pelne_menu():
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True, first_name="Jan")
    m = _menu_for(u)
    assert _labels(m) == [
        "BPP",
        "Panel",
        "WWW",
        "PBN API",
        "POL-on API",
        "Dane systemowe",
        "Struktura",
        "Wprowadzanie danych",
        "Raporty",
        "Administracja",
        "Mój profil",
    ]


@pytest.mark.django_db
def test_superuser_redaktor_zachowuje_importer_publikacji():
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True)
    m = _menu_for(u)
    redaktor = _child(m, "Wprowadzanie danych")
    assert len(redaktor.children) == 24
    assert str(redaktor.children[-1].title) == "Importer publikacji"


@pytest.mark.django_db
def test_superuser_administracja_ma_uslugi_docker():
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True)
    m = _menu_for(u)
    admin = _child(m, "Administracja")
    labels = [str(c.title) for c in admin.children]
    assert "Dziennik zapytań AI" in labels
    assert "Grafana" in labels
    assert "Dozzle (logi)" in labels
    assert "Flower (Celery)" in labels


@pytest.mark.django_db
def test_uzytkownik_bez_grup_nie_wywraca_menu():
    """Staff bez żadnej grupy musi dostać działające menu.

    Dawniej ``del menu.children[-1].children[-1]`` leciał bezwarunkowo, choć
    przy braku grupy "wprowadzanie danych" poddrzewo redaktora w ogóle nie
    powstawało — lista bywała pusta, co dawało IndexError i HTTP 500 na
    KAŻDEJ stronie admina. Dotyczyło to m.in. osoby z samą grupą
    "administracja", czyli typowego zarządcy użytkowników.
    """
    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=True)
    m = _menu_for(u)
    assert _labels(m) == ["BPP", "Panel", "Mój profil"]


@pytest.mark.django_db
def test_bez_grupy_zgloszen_znika_wlasnie_pozycja_zgloszen():
    """Ukrywana ma być pozycja "Zgłoszenia publikacji" — i tylko ona.

    Dawniej kasowany był element o indeksie [-1], czyli "Importer
    publikacji": użytkownik tracił importer, a zgłoszenia, których widzieć
    nie powinien, zostawały na miejscu.
    """
    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=True, first_name="Ala")
    u.groups.add(Group.objects.get_or_create(name="wprowadzanie danych")[0])
    m = _menu_for(u)
    assert _labels(m) == ["BPP", "Panel", "Wprowadzanie danych", "Mój profil"]
    redaktor = _child(m, "Wprowadzanie danych")
    etykiety = [str(c.title) for c in redaktor.children]
    assert len(redaktor.children) == 23
    assert "Zgłoszenia publikacji" not in etykiety
    assert etykiety[-1] == "Importer publikacji"


@pytest.mark.django_db
def test_grupa_zgloszenia_publikacji_nie_kasuje_elementu():
    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=True, first_name="Bob")
    u.groups.add(Group.objects.get_or_create(name="wprowadzanie danych")[0])
    u.groups.add(Group.objects.get_or_create(name="zgłoszenia publikacji")[0])
    m = _menu_for(u)
    redaktor = _child(m, "Wprowadzanie danych")
    assert len(redaktor.children) == 24
    assert str(redaktor.children[-1].title) == "Importer publikacji"


@pytest.mark.django_db
def test_grupa_web_dodaje_tylko_www():
    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=True, first_name="Cyd")
    u.groups.add(Group.objects.get_or_create(name="web")[0])
    m = _menu_for(u)
    assert _labels(m) == ["BPP", "Panel", "WWW", "Mój profil"]
    # Tłumaczenia strony angielskiej (FD 669) są w menu „WWW”.
    assert "/admin/bpp/tlumaczenie/" in [c.url for c in _child(m, "WWW").children]


@pytest.mark.django_db
def test_grupa_eksport_dspace_dodaje_menu_dspace():
    from bpp.const import GR_EKSPORT_DSPACE

    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=True, first_name="Dag")
    u.groups.add(Group.objects.get_or_create(name=GR_EKSPORT_DSPACE)[0])
    m = _menu_for(u)
    assert _labels(m) == ["BPP", "Panel", "DSpace", "Mój profil"]
    assert [c.url for c in _child(m, "DSpace").children] == [
        "/admin/dspace_api/mapowanie_dspace/",
        "/admin/dspace_api/regula_kolekcji_dspace/",
        "/admin/dspace_api/senttodspace/",
        "/admin/dspace_api/odpowiednik_dspace/",
        "/admin/dspace_api/dopasowanie_dspace/",
    ]


@pytest.mark.django_db
def test_dane_systemowe_i_eksport_dspace_bez_dubla_menu_dspace():
    from bpp.const import GR_EKSPORT_DSPACE

    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=True, first_name="Ewa")
    u.groups.add(Group.objects.get_or_create(name=GR_EKSPORT_DSPACE)[0])
    u.groups.add(Group.objects.get_or_create(name="dane systemowe")[0])
    assert "DSpace" not in _labels(_menu_for(u))


def _struktura_links(menu):
    struktura = _child(menu, "Struktura")
    return [c.url for c in struktura.children]


@pytest.mark.django_db
def test_struktura_pokazuje_wydzial_domyslnie():
    # Superuser → admin_tools nie przycina pozycji wg uprawnień.
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True, first_name="Dan")
    links = _struktura_links(_menu_for(u))
    # Domyślnie (używaj wydziałów) wydział JEST obecny — pełne 4 pozycje.
    assert "/admin/bpp/jednostka/?parent__isnull=True" in links
    assert len(links) == 4


@pytest.mark.django_db
def test_struktura_bez_wydzialow_usuwa_pozycje():
    uczelnia = any_uczelnia()
    uczelnia.uzywaj_wydzialow = False
    uczelnia.save()

    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True, first_name="Ela")
    links = _struktura_links(_menu_for(u))
    # Render z ukrytym wydziałem NIE zawiera pozycji "wydział".
    assert "/admin/bpp/jednostka/?parent__isnull=True" not in links
    assert len(links) == 3


@pytest.mark.django_db
def test_struktura_hide_wydzial_nie_mutuje_globalnego_menu():
    """Ukrycie wydziału NIE mutuje modułowego STRUKTURA_MENU.

    Regresja multi-host: decyzja o ukryciu jest per-host (get_for_request),
    a mutacja globalnej listy (dawne STRUKTURA_MENU.pop(1)) sprawiłaby, że
    pierwszy request ukrywający wydział skasowałby go z listy dla CAŁEGO
    workera — kolejne hosty z uzywaj_wydzialow=True już by go nie zobaczyły.
    """
    uczelnia = any_uczelnia()
    uczelnia.uzywaj_wydzialow = False
    uczelnia.save()

    przed = [item[1] for item in menu_module.STRUKTURA_MENU]

    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True, first_name="Zoe")
    links = _struktura_links(_menu_for(u))
    assert (
        "/admin/bpp/jednostka/?parent__isnull=True" not in links
    )  # render ukrywa wydział...

    po = [item[1] for item in menu_module.STRUKTURA_MENU]
    assert przed == po  # ...ale globalna lista pozostaje NIENARUSZONA


@pytest.mark.django_db
def test_uzytkownik_z_haslem_ma_zmiane_hasla_w_profilu():
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True, first_name="Fil")
    u.set_password("x")
    u.save()
    m = _menu_for(u)
    profil = _child(m, "Mój profil")
    labels = [str(c.title) for c in profil.children]
    assert "Zmień hasło" in labels
    assert "Fil" in labels  # first_name jako etykieta użytkownika


@pytest.mark.django_db
def test_profil_bez_uzywalnego_hasla_nie_ma_zmiany_hasla():
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True, first_name="Gob")
    u.set_unusable_password()
    u.save()
    m = _menu_for(u)
    profil = _child(m, "Mój profil")
    labels = [str(c.title) for c in profil.children]
    assert "Zmień hasło" not in labels


def test_menu_dane_systemowe_ma_nowe_slowniki():
    from django_bpp.menu import SYSTEM_MENU_2

    labels = [item[0] for item in SYSTEM_MENU_2]
    urls = [item[1] for item in SYSTEM_MENU_2]
    assert "Stopnie służbowe" in labels
    assert "Stanowiska dydaktyczne" in labels
    assert "/admin/bpp/stopiensluzbowy/" in urls
    assert "/admin/bpp/stanowiskodydaktyczne/" in urls


@pytest.mark.django_db
def test_grupa_administracja_widzi_w_www_tylko_konfigurator():
    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=True, first_name="Ewa")
    u.groups.add(Group.objects.get_or_create(name="administracja")[0])
    m = _menu_for(u)
    assert "WWW" in _labels(m)
    assert [c.url for c in _child(m, "WWW").children] == ["/bpp/konfigurator-wygladu/"]


@pytest.mark.django_db
def test_grupa_web_ma_konfigurator_w_www():
    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=True, first_name="Fil")
    u.groups.add(Group.objects.get_or_create(name="web")[0])
    adresy = [c.url for c in _child(_menu_for(u), "WWW").children]
    assert "/bpp/konfigurator-wygladu/" in adresy


def test_odpowiedniki_dspace_w_wprowadzaniu_danych_nie_w_danych_systemowych():
    """Wyszukiwanie odpowiedników w DSpace to praca redakcyjna — jest
    w „Wprowadzaniu danych”; w „Danych systemowych” zostaje tylko
    konfiguracja eksportu (mapowania, wysyłki)."""
    from django_bpp.menu import REDAKTOR_MENU, SYSTEM_MENU

    url = "/admin/dspace_api/dopasowanie_dspace/"
    assert url in [u for _, u in REDAKTOR_MENU]
    assert url not in [u for _, u in SYSTEM_MENU]
    assert "/admin/dspace_api/mapowanie_dspace/" in [u for _, u in SYSTEM_MENU]


def test_osiagniecia_artystyczne_w_menu_fd697():
    """FD 697: osiągnięcia artystyczne w „Wprowadzaniu danych”, ich słowniki
    (rodzaje, typy, zasięgi, kraje) w „Danych systemowych”."""
    from django_bpp.menu import REDAKTOR_MENU, SYSTEM_MENU_2

    redaktor = [u for _, u in REDAKTOR_MENU]
    assert "/admin/osiagniecia_artystyczne/osiagniecie_artystyczne/" in redaktor
    system = [u for _, u in SYSTEM_MENU_2]
    for slownik in ("rodzaj_osiagniecia", "typ_osiagniecia", "zasieg_osiagniecia"):
        assert f"/admin/osiagniecia_artystyczne/{slownik}/" in system
        assert f"/admin/osiagniecia_artystyczne/{slownik}/" not in redaktor
    assert "/admin/osiagniecia_artystyczne/kraj/" in system


@pytest.mark.django_db
def test_wprowadzanie_danych_w_dwoch_kolumnach():
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True)
    redaktor = _child(_menu_for(u), "Wprowadzanie danych")
    assert "has-columns" in redaktor.css_classes
    kolumny = [c.css_classes[0] for c in redaktor.children]
    assert set(kolumny) == {"column-1", "column-2"}
    # Bez długiej lewej kolumny i pustego miejsca po prawej.
    assert abs(kolumny.count("column-1") - kolumny.count("column-2")) <= 2


@pytest.mark.django_db
def test_moj_profil_motywy_w_lewej_czcionki_w_prawej():
    """Wszystkie motywy w lewej kolumnie, czcionki w prawej; nad czcionkami
    tyle pustych pozycji, ile akcji użytkownika nad motywami, żeby obie
    sekcje zaczynały się na tej samej wysokości."""
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True)
    u.set_password("haslo" + "-testowe-1")
    u.save()
    profil = _child(_menu_for(u), "Mój profil")
    lewa = [c for c in profil.children if "column-1" in c.css_classes]
    prawa = [c for c in profil.children if "column-2" in c.css_classes]
    assert all("font-selector-item" not in c.css_classes for c in lewa)
    assert all("theme-selector-item" not in c.css_classes for c in prawa)
    kreska_motywow = next(
        i for i, c in enumerate(lewa) if "theme-separator" in c.css_classes
    )
    kreska_czcionek = next(
        i for i, c in enumerate(prawa) if "font-separator" in c.css_classes
    )
    assert kreska_motywow == kreska_czcionek == 3  # nazwa, hasło, wyloguj


def test_projekty_we_wprowadzaniu_danych_grantodawcy_w_danych_systemowych():
    """Projekty miały formularz i uprawnienia, ale nie było ich w menu.

    Podział jak uprawnienia grup: projekty dopisuje „wprowadzanie danych”,
    słownik grantodawców — „dane systemowe”.
    """
    redaktor = dict(menu_module.REDAKTOR_MENU)
    systemowe = dict(menu_module.SYSTEM_MENU + menu_module.SYSTEM_MENU_2)

    assert redaktor["Projekty"] == "/admin/bpp/projekt/"
    assert systemowe["Instytucje finansujące"] == "/admin/bpp/instytucja_finansujaca/"
    assert "Instytucje finansujące" not in redaktor


@pytest.mark.django_db
def test_dane_systemowe_w_trzech_rownych_kolumnach():
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=True)
    systemowe = _child(_menu_for(u), "Dane systemowe")
    assert "has-3-columns" in systemowe.css_classes

    kolumny = [c.css_classes[0] for c in systemowe.children]
    ile = [kolumny.count(f"column-{nr}") for nr in (1, 2, 3)]
    wszystkie = menu_module.SYSTEM_MENU + menu_module.SYSTEM_MENU_2
    assert sum(ile) == len(wszystkie)
    assert max(ile) - min(ile) <= 1
    # Podział nie zmienia kolejności pozycji.
    assert [c.url for c in systemowe.children] == [url for _, url in wszystkie]
