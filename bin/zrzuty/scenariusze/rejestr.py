"""Rejestr scenariuszy: nazwa z wiersza poleceń, katalog obrazków i funkcja."""

from __future__ import annotations

from scenariusze.admin_zglaszanie_publikacji import admin_zglaszanie_publikacji
from scenariusze.api_index import api_index
from scenariusze.asystent_ai import asystent_ai
from scenariusze.dodawanie_uzytkownika import dodawanie_uzytkownika
from scenariusze.duplikaty import duplikaty
from scenariusze.duplikaty_publikacji import duplikaty_publikacji
from scenariusze.dwudyscyplinowcy import dwudyscyplinowcy
from scenariusze.eksport_cerif import eksport_cerif
from scenariusze.grupy_uprawnien import grupy_uprawnien
from scenariusze.impact_factor_i_punktacja import impact_factor_i_punktacja
from scenariusze.import_list_ministerialnych import import_list_ministerialnych
from scenariusze.import_polon_liczba_n import import_polon_liczba_n
from scenariusze.import_pracownikow import import_pracownikow
from scenariusze.importer_publikacji import importer_publikacji
from scenariusze.integracja_dspace import integracja_dspace
from scenariusze.konfiguracja_pbn import konfiguracja_pbn
from scenariusze.konfigurator_wygladu import konfigurator_wygladu
from scenariusze.liczba_n_faq import liczba_n_faq
from scenariusze.logowanie import logowanie
from scenariusze.logowanie_metody import logowanie_metody
from scenariusze.metryki_ewaluacyjne import metryki_ewaluacyjne
from scenariusze.moj_profil_autora import moj_profil_autora
from scenariusze.nowy_rok import nowy_rok
from scenariusze.obsluga_zgloszen import obsluga_zgloszen
from scenariusze.optymalizacja_ewaluacji import optymalizacja_ewaluacji
from scenariusze.oswiadczenia import oswiadczenia
from scenariusze.panel_administracyjny import panel_administracyjny
from scenariusze.panel_uczelnia_autorzy import panel_uczelnia_autorzy
from scenariusze.panel_uczelnia_ogolna import panel_uczelnia_ogolna
from scenariusze.panel_uczelnia_redaktor import panel_uczelnia_redaktor
from scenariusze.panel_uczelnia_wydawnictwa import panel_uczelnia_wydawnictwa
from scenariusze.pbn_wysylka_i_synchronizacja import pbn_wysylka_i_synchronizacja
from scenariusze.pobieranie_listy import pobieranie_listy
from scenariusze.powiazania_autorow import powiazania_autorow
from scenariusze.przemapowanie_prac_autora import przemapowanie_prac_autora
from scenariusze.punkty_i_sloty import punkty_i_sloty
from scenariusze.raporty import raporty
from scenariusze.redaktor_wyszukiwanie_redagowanie import (
    redaktor_wyszukiwanie_redagowanie,
)
from scenariusze.rest_api import rest_api
from scenariusze.rozbieznosci_dyscyplin import rozbieznosci_dyscyplin
from scenariusze.rozmowa_z_baza import rozmowa_z_baza
from scenariusze.tabela_krzyzowa import tabela_krzyzowa
from scenariusze.widget_publikacji import widget_publikacji
from scenariusze.wyszukiwanie import wyszukiwanie
from scenariusze.wyszukiwanie_precyzyjne import wyszukiwanie_precyzyjne
from scenariusze.wyszukiwanie_precyzyjne_przyklady import (
    wyszukiwanie_precyzyjne_przyklady,
)
from scenariusze.wyszukiwanie_precyzyjne_wyniki import wyszukiwanie_precyzyjne_wyniki
from scenariusze.wyszukiwanie_precyzyjne_zapisane import (
    wyszukiwanie_precyzyjne_zapisane,
)
from scenariusze.zgloszenie_publikacji import zgloszenie_publikacji

# name -> (docs/images subdirectory, function)
SCENARIOS = {
    "moj-profil-autora": ("uzytkownik/moj-profil-autora", moj_profil_autora),
    "widget-publikacji": ("uzytkownik/widget-publikacji", widget_publikacji),
    "wyszukiwanie": ("uzytkownik/wyszukiwanie", wyszukiwanie),
    "pobieranie-listy": ("uzytkownik/pobieranie-listy-publikacji", pobieranie_listy),
    "zgloszenie-publikacji": (
        "uzytkownik/zgloszenie-publikacji",
        zgloszenie_publikacji,
    ),
    "logowanie": ("uzytkownik/logowanie", logowanie),
    "punkty-i-sloty": ("uzytkownik/punkty-i-sloty", punkty_i_sloty),
    "raporty": ("uzytkownik/raporty", raporty),
    "import-polon-liczba-n": ("redaktor/import-polon-liczba-n", import_polon_liczba_n),
    "obsluga-zgloszen": ("redaktor/obsluga-zgloszen", obsluga_zgloszen),
    "impact-factor-i-punktacja": (
        "redaktor/impact-factor-i-punktacja",
        impact_factor_i_punktacja,
    ),
    "nowy-rok": ("redaktor/nowy-rok", nowy_rok),
    "pbn-wysylka-i-synchronizacja": (
        "redaktor/pbn-wysylka-i-synchronizacja",
        pbn_wysylka_i_synchronizacja,
    ),
    "importer-publikacji": ("redaktor/importer-publikacji", importer_publikacji),
    "duplikaty": ("redaktor/duplikaty", duplikaty),
    "metryki-ewaluacyjne": ("redaktor/metryki-ewaluacyjne", metryki_ewaluacyjne),
    "liczba-n-faq": ("redaktor/liczba-n-faq", liczba_n_faq),
    "import-list-ministerialnych": (
        "redaktor/import-list-ministerialnych",
        import_list_ministerialnych,
    ),
    "rozbieznosci-dyscyplin": (
        "redaktor/rozbieznosci-dyscyplin",
        rozbieznosci_dyscyplin,
    ),
    "oswiadczenia": ("redaktor/oswiadczenia", oswiadczenia),
    "optymalizacja-ewaluacji": (
        "redaktor/optymalizacja-ewaluacji",
        optymalizacja_ewaluacji,
    ),
    "admin-zglaszanie-publikacji": (
        "administrator/zglaszanie-publikacji",
        admin_zglaszanie_publikacji,
    ),
    "api-index": ("api/index", api_index),
    "rest-api": ("administrator/rest-api", rest_api),
    "redaktor-wyszukiwanie-redagowanie": (
        "redaktor/wyszukiwanie-redagowanie",
        redaktor_wyszukiwanie_redagowanie,
    ),
    "konfiguracja-pbn": ("administrator/konfiguracja-pbn", konfiguracja_pbn),
    "integracja-dspace": ("administrator/integracja-dspace", integracja_dspace),
    "eksport-cerif": ("administrator/eksport-cerif", eksport_cerif),
    "dodawanie-uzytkownika": (
        "administrator/dodawanie-uzytkownika",
        dodawanie_uzytkownika,
    ),
    "grupy-uprawnien": ("administrator/grupy-uprawnien", grupy_uprawnien),
    "panel-uczelnia-ogolna": ("administrator/ogolna", panel_uczelnia_ogolna),
    "panel-uczelnia-redaktor": ("redaktor/uczelnia", panel_uczelnia_redaktor),
    "panel-uczelnia-autorzy": ("redaktor/autorzy", panel_uczelnia_autorzy),
    "panel-uczelnia-wydawnictwa": ("redaktor/wydawnictwa", panel_uczelnia_wydawnictwa),
    "import-pracownikow": ("administrator/import-pracownikow", import_pracownikow),
    "tabela-krzyzowa": ("uzytkownik/tabela-krzyzowa", tabela_krzyzowa),
    "asystent-ai": ("uzytkownik/asystent-ai", asystent_ai),
    "rozmowa-z-baza": ("redaktor/rozmowa-z-baza", rozmowa_z_baza),
    "panel-administracyjny": (
        "administrator/panel-administracyjny",
        panel_administracyjny,
    ),
    "powiazania-autorow": ("uzytkownik/powiazania-autorow", powiazania_autorow),
    "logowanie-metody": ("administrator/logowanie-metody", logowanie_metody),
    "dwudyscyplinowcy": ("redaktor/dwudyscyplinowcy", dwudyscyplinowcy),
    "wyszukiwanie-precyzyjne": (
        "uzytkownik/wyszukiwanie-precyzyjne",
        wyszukiwanie_precyzyjne,
    ),
    "wyszukiwanie-precyzyjne-przyklady": (
        "uzytkownik/wyszukiwanie-precyzyjne-przyklady",
        wyszukiwanie_precyzyjne_przyklady,
    ),
    "wyszukiwanie-precyzyjne-wyniki": (
        "uzytkownik/wyszukiwanie-precyzyjne-wyniki",
        wyszukiwanie_precyzyjne_wyniki,
    ),
    "wyszukiwanie-precyzyjne-zapisane": (
        "uzytkownik/wyszukiwanie-precyzyjne-zapisane",
        wyszukiwanie_precyzyjne_zapisane,
    ),
    "przemapowanie-prac-autora": (
        "redaktor/przemapowanie-prac-autora",
        przemapowanie_prac_autora,
    ),
    "duplikaty-publikacji": ("redaktor/duplikaty-publikacji", duplikaty_publikacji),
    "konfigurator-wygladu": (
        "administrator/konfigurator-wygladu",
        konfigurator_wygladu,
    ),
}
