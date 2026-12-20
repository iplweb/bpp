"""FD 669: wyszukiwarka zaawansowana (multiseek) z tłumaczonymi etykietami pól.

Multiseek rozpoznaje pole po etykiecie, a formularz (w sesji, zapisany
w bazie, w linku) trzyma etykietę, operator i stałą wartość w języku,
w którym go zbudowano. Formularz zapisany po polsku musi działać w wersji
angielskiej i odwrotnie, z tymi samymi wynikami.
"""

import json
from decimal import Decimal

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import translation
from model_bakery import baker
from multiseek.models import SearchForm
from multiseek.views import MULTISEEK_SESSION_KEY

from bpp.models import BppMultiseekVisibility, Wydawnictwo_Ciagle
from bpp.multiseek_registry import registry
from bpp.multiseek_registry.dawne_etykiety import pole_po_etykiecie, popraw_formularz
from bpp.multiseek_registry.djangoql_export import leaf_to_djangoql

pytestmark = pytest.mark.django_db

TRAFIONA = "FD669 praca z punktami"
POMINIETA = "FD669 praca bez punktów"


def _w_jezyku(kod, tekst):
    with translation.override(kod):
        return str(tekst)


def _warunek(jezyk, etykieta_pl, wartosc, nr_operatora=0):
    """Warunek tak, jak zapisuje go strona w języku ``jezyk``."""
    pole = pole_po_etykiecie(etykieta_pl)
    return {
        "field": _w_jezyku(jezyk, pole.label),
        "operator": _w_jezyku(jezyk, pole.ops[nr_operatora]),
        "value": wartosc,
        "prev_op": None,
    }


def _formularz(*warunki):
    return json.dumps(
        {
            "form_data": [None, *warunki],
            "ordering": {"order_0": "2"},
            "report_type": "0",
        }
    )


def _punkty(jezyk):
    return _warunek(jezyk, "Punkty MNiSW", 777)


@pytest.fixture
def prace(uczelnia, denorms):
    baker.make(Wydawnictwo_Ciagle, tytul_oryginalny=TRAFIONA, punkty_kbn=Decimal(777))
    baker.make(Wydawnictwo_Ciagle, tytul_oryginalny=POMINIETA, punkty_kbn=Decimal(5))
    denorms.flush()


def _jezyk(client, kod):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = kod


def _wyniki(client, jezyk, formularz):
    _jezyk(client, jezyk)
    odpowiedz = client.post(reverse("multiseek:results"), {"json": formularz})
    assert odpowiedz.status_code == 200
    tresc = odpowiedz.content.decode("utf-8")
    return TRAFIONA in tresc, POMINIETA in tresc


def test_etykiety_pol_sa_tlumaczone_i_jednoznaczne():
    for jezyk in ("pl", "en"):
        with translation.override(jezyk):
            etykiety = [str(pole.label) for pole in registry.fields]
        assert len(etykiety) == len(set(etykiety)), jezyk
    pole = pole_po_etykiecie("Tytuł pracy")
    assert _w_jezyku("en", pole.label) == "Title"
    # Pole po etykiecie w dowolnym języku, w obu językach strony.
    for jezyk in ("pl", "en"):
        with translation.override(jezyk):
            assert pole_po_etykiecie("Title") is pole
            assert pole_po_etykiecie("Tytuł pracy") is pole
            assert registry.get_field_by_name("Title") is pole


@pytest.mark.parametrize("jezyk_formularza", ["pl", "en"])
@pytest.mark.parametrize("jezyk_strony", ["pl", "en"])
def test_formularz_dziala_w_obu_jezykach(client, prace, jezyk_formularza, jezyk_strony):
    """Te same wyniki bez względu na język, w którym zbudowano formularz,
    i język strony, na której go użyto."""
    formularz = _formularz(_punkty(jezyk_formularza))
    assert _wyniki(client, jezyk_strony, formularz) == (True, False)
    # W sesji formularz w języku strony — tak go odczyta JavaScript.
    zapisany = json.loads(client.session[MULTISEEK_SESSION_KEY])
    assert zapisany["form_data"][1]["field"] == _w_jezyku(
        jezyk_strony, pole_po_etykiecie("Punkty MNiSW").label
    )


@pytest.mark.parametrize("jezyk_strony", ["pl", "en"])
def test_polski_zapisany_formularz_w_obu_jezykach(client, prace, jezyk_strony):
    """Formularz zapisany w bazie po polsku (sprzed wersji angielskiej)."""
    zapisany = baker.make(SearchForm, public=True, data=_formularz(_punkty("pl")))
    _jezyk(client, jezyk_strony)
    odpowiedz = client.post(
        reverse("bpp-multiseek-load-form", args=(zapisany.pk,)), follow=True
    )
    assert odpowiedz.status_code == 200
    tresc = client.get(reverse("multiseek:results")).content.decode("utf-8")
    assert TRAFIONA in tresc
    assert POMINIETA not in tresc


def test_formularz_angielski_przepisany_na_polski():
    with translation.override("pl"):
        poprawiony = json.loads(popraw_formularz(_formularz(_punkty("en"))))
    assert poprawiony["form_data"][1] == _punkty("pl")


@pytest.mark.parametrize("jezyk_formularza", ["pl", "en"])
def test_stala_wartosc_z_innego_jezyka(jezyk_formularza):
    """„Charakter formalny ogólny = artykuł” zapisany w jednym języku
    daje to samo zapytanie w drugim."""
    pole = pole_po_etykiecie("Charakter formalny ogólny")
    warunek = _warunek(
        jezyk_formularza,
        "Charakter formalny ogólny",
        _w_jezyku(jezyk_formularza, pole.values[0]),
    )
    with translation.override("pl"):
        oczekiwany = leaf_to_djangoql(
            registry, _warunek("pl", "Charakter formalny ogólny", "artykuł")
        )
    for jezyk_strony in ("pl", "en"):
        with translation.override(jezyk_strony):
            assert pole.value_from_web(warunek["value"]) == "artykuł"
            assert leaf_to_djangoql(registry, warunek) == oczekiwany
    assert oczekiwany


def test_formularz_po_angielsku_ma_angielskie_pola(client, uczelnia):
    _jezyk(client, "en")
    tresc = client.get(reverse("multiseek:index")).content.decode("utf-8")
    for etykieta in ("Title", "MNiSW points", "Record type"):
        assert json.dumps(etykieta) in tresc, etykieta
    for etykieta in ("Tytuł pracy", "Typ rekordu"):
        # Lista pól idzie przez ``json_script`` (znaki spoza ASCII jako \u).
        assert json.dumps(etykieta) not in tresc, etykieta


def test_formularz_po_polsku_bez_zmian(client, uczelnia):
    tresc = client.get(reverse("multiseek:index")).content.decode("utf-8")
    assert json.dumps("Tytuł pracy") in tresc
    assert json.dumps("Title") not in tresc


def test_widocznosc_pola_trzyma_polska_etykiete(client, uczelnia):
    """Ustawienia widoczności pól (panel, po polsku) nie przepisują się na
    angielską etykietę po wejściu na stronę w wersji angielskiej."""
    _jezyk(client, "en")
    assert client.get(reverse("multiseek:index")).status_code == 200
    pole = pole_po_etykiecie("Tytuł pracy")
    vis = BppMultiseekVisibility.objects.get(field_name=pole.field_name)
    assert vis.label == "Tytuł pracy"


def test_operatory_bpp_dzialaja_w_obu_jezykach():
    """Własne operatory BPP („równa+podrzędne”, „…+wspólna”) są tłumaczone;
    kod pola rozpoznaje je w języku bieżącym."""
    jednostka = baker.make("bpp.Jednostka")
    pole = pole_po_etykiecie("Jednostka")
    zapytania = {}
    for jezyk in ("pl", "en"):
        with translation.override(jezyk):
            zapytania[jezyk] = [
                str(pole.real_query(jednostka, str(op))) for op in pole.ops
            ]
    assert zapytania["pl"] == zapytania["en"]
