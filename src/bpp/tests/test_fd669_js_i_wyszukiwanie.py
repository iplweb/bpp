"""FD 669: teksty JS, szybkie wyszukiwanie i drobne teksty z Pythona po angielsku."""

import json

import pytest
from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from django.utils.http import urlencode

from bpp.linki_zewnetrzne import DOMYSLNA_ETYKIETA_REPOZYTORIUM
from bpp.management.commands.generuj_jsi18n_en import DOMYSLNY_PLIK, tresc_pliku
from bpp.models.autor import Autor
from bpp.models.cache.rekord import NAZWY_TYPOW_REKORDU
from bpp.rekord_usuniety import KOMUNIKAT_DOMYSLNY, RekordUsuniety
from bpp.templatetags.linki_zewnetrzne import etykieta_linku_repozytorium


def test_jsi18n_en_aktualny():
    """Plik w repo = wynik generatora (inaczej bundle wozi stare tłumaczenia).

    Po zmianie ``djangojs.po``: ``compilemessages`` i ``generuj_jsi18n_en``.
    """
    assert DOMYSLNY_PLIK.read_text(encoding="utf-8") == tresc_pliku()


def test_jsi18n_en_tlumaczy_i_dziala_tylko_po_angielsku():
    tresc = tresc_pliku()
    assert "documentElement.lang === 'en'" in tresc
    # Teksty skryptów BPP mają polskie msgid i angielskie tłumaczenia…
    assert json.dumps("Switch to dark mode") in tresc
    assert json.dumps("Cookie settings in Chrome") in tresc
    # …a polskie tłumaczenia multiseeka (msgid angielskie) nie trafiają do
    # katalogu EN — po angielsku zostają teksty źródłowe pakietu.
    assert '"and": "i"' not in tresc
    assert "(n != 1)" in tresc


@pytest.mark.django_db
def test_bundle_dostaje_jezyk_datatables_tylko_po_polsku(client):
    tresc = client.get("/").content.decode("utf-8")
    assert "bpp/js/Polish." in tresc

    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    tresc = client.get("/").content.decode("utf-8")
    assert "bpp/js/Polish." not in tresc
    assert "datatables-domyslne" in tresc


@pytest.mark.django_db
@pytest.mark.parametrize(
    "jezyk,grupa", [(None, "Autor"), ("pl", "Autor"), ("en", "Author")]
)
def test_grupy_szybkiego_wyszukiwania_w_jezyku_strony(
    client, autor_jan_kowalski, jezyk, grupa
):
    if jezyk:
        client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    url = reverse("bpp:navigation-autocomplete") + "?" + urlencode({"q": "Kowalski"})
    wyniki = client.get(url).json()["results"]
    grupy = {g["klucz"]: g["text"] for g in wyniki}
    # Stały klucz grupy (ikona w JS) niezależnie od języka.
    assert grupy["autor"] == grupa


def test_nazwy_typow_rekordu_po_polsku_bez_zmian():
    from django.apps import apps

    with translation.override("pl"):
        for model_name, nazwa in NAZWY_TYPOW_REKORDU.items():
            model = apps.get_model("bpp", model_name)
            assert str(nazwa) == model._meta.verbose_name
    with translation.override("en"):
        assert str(NAZWY_TYPOW_REKORDU["praca_doktorska"]) == "doctoral thesis"


@pytest.mark.parametrize(
    "tytul,pl,en",
    [
        ("", "Biogram", "Biography"),
        ("O mnie", "O mnie", "About me"),
        ("Moja droga naukowa", "Moja droga naukowa", "Moja droga naukowa"),
    ],
)
def test_tytul_biogramu(tytul, pl, en):
    autor = Autor(biogram_tytul=tytul)
    with translation.override("pl"):
        assert autor.biogram_tytul_wyswietlany == pl
    with translation.override("en"):
        assert autor.biogram_tytul_wyswietlany == en


def test_etykieta_repozytorium():
    class Uczelnia:
        etykieta_linku_repozytorium = ""

    with translation.override("pl"):
        assert etykieta_linku_repozytorium(Uczelnia()) == DOMYSLNA_ETYKIETA_REPOZYTORIUM
    with translation.override("en"):
        assert etykieta_linku_repozytorium(Uczelnia()) == "DSpace repository"

    wlasna = Uczelnia()
    wlasna.etykieta_linku_repozytorium = "Repozytorium UAFM"
    with translation.override("en"):
        assert etykieta_linku_repozytorium(wlasna) == "Repozytorium UAFM"


def test_komunikat_rekordu_usunietego():
    with translation.override("pl"):
        assert (
            str(RekordUsuniety(Autor).komunikat)
            == "Autor, którego szukasz, został usunięty i nie jest już dostępny."
        )
        assert str(KOMUNIKAT_DOMYSLNY).startswith("Rekord, którego szukasz")
    with translation.override("en"):
        assert str(RekordUsuniety(Autor).komunikat).startswith(
            "The author you are looking for"
        )


def test_strona_503_po_angielsku():
    with translation.override("en"):
        tresc = render_to_string("503.html", {"retry_after": 5})
    assert '<html lang="en">' in tresc
    assert "The server is temporarily overloaded" in tresc
    assert "in about 5 s" in tresc

    with translation.override("pl"):
        tresc = render_to_string("503.html", {"retry_after": 5})
    assert '<html lang="pl">' in tresc
    assert "za około 5 s" in tresc
