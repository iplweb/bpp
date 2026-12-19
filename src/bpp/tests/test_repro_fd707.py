"""FD#707: kolejność linków zewnętrznych na stronie pracy i etykieta linku
do repozytorium — ustawiane przez administratora uczelni w adminie."""

import importlib
import json

import pytest
from django.apps import apps as django_apps
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from bpp.linki_zewnetrzne import (
    DOMYSLNA_KOLEJNOSC,
    KOLEJNOSC_SPRZED_FD707,
    kolejnosc_widocznych,
    pozycje_dla_kolejnosci,
    waliduj_kolejnosc,
)
from bpp.models import Uczelnia

pytestmark = pytest.mark.django_db

HANDLE = "11315/707"
REPO = "https://erika.example/server/api"


# --- logika kolejności (bez bazy) ------------------------------------------


def test_domyslna_kolejnosc_repozytorium_na_gorze_pbn_na_dole():
    assert kolejnosc_widocznych(None) == [
        "repozytorium",
        "doi",
        "www",
        "dane_badawcze",
        "pubmed",
        "pmc",
        "profil_instytucji",
        "pbn",
    ]


def test_waliduj_odrzuca_nieznane_i_duplikaty():
    wynik = waliduj_kolejnosc(
        [
            {"klucz": "pbn", "widoczny": False},
            {"klucz": "nie-ma-takiego"},
            {"klucz": "pbn", "widoczny": True},
            "smieci",
        ]
    )
    assert wynik == [{"klucz": "pbn", "widoczny": False}]


def test_brakujace_rodzaje_doklejane_na_koncu():
    # Konfiguracja zapisana przed dodaniem nowego rodzaju linku — nowy
    # rodzaj nie może zniknąć po cichu.
    assert kolejnosc_widocznych([{"klucz": "pbn", "widoczny": True}]) == [
        "pbn",
        *[k for k in DOMYSLNA_KOLEJNOSC if k != "pbn"],
    ]


def test_ukryty_rodzaj_nie_jest_zwracany():
    konf = pozycje_dla_kolejnosci(DOMYSLNA_KOLEJNOSC)
    konf[-2]["widoczny"] = False  # profil_instytucji
    assert "profil_instytucji" not in kolejnosc_widocznych(konf)


# --- strona pracy -----------------------------------------------------------


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


@pytest.fixture
def praca_z_linkami(wydawnictwo_ciagle, uczelnia, fernet_key, denorms):
    from dspace_api.models import SentToDSpace

    uczelnia.dspace_api_endpoint = REPO
    uczelnia.save()

    wydawnictwo_ciagle.doi = "10.1234/fd707"
    wydawnictwo_ciagle.www = "https://wydawca.example/fd707"
    wydawnictwo_ciagle.pubmed_id = 707707
    wydawnictwo_ciagle.save()

    SentToDSpace.objects.create_or_update_before_upload(
        wydawnictwo_ciagle, uczelnia, {"x": 1}
    )
    SentToDSpace.objects.mark_as_successful(
        wydawnictwo_ciagle, uczelnia, dspace_handle=HANDLE
    )
    return wydawnictwo_ciagle


def _strona(client, praca):
    ct = ContentType.objects.get_for_model(praca)
    res = client.get(reverse("bpp:browse_praca", args=(ct.pk, praca.pk)), follow=True)
    assert res.status_code == 200
    return res.content.decode("utf-8")


def _kolejnosc_na_stronie(html):
    znaczniki = {
        "repozytorium": "link-dspace",
        "doi": "link-doi",
        "www": "link-www",
        "pubmed": "link-pubmed",
    }
    pozycje = {k: html.find(f"external-link-item {v}") for k, v in znaczniki.items()}
    assert all(p >= 0 for p in pozycje.values()), pozycje
    return sorted(pozycje, key=pozycje.get)


def test_strona_pracy_kolejnosc_domyslna(client, praca_z_linkami, uczelnia):
    uczelnia.kolejnosc_linkow_zewnetrznych = None
    uczelnia.save()

    html = _strona(client, praca_z_linkami)

    # Przed FD#707 repozytorium było zawsze na samym dole.
    assert _kolejnosc_na_stronie(html) == ["repozytorium", "doi", "www", "pubmed"]


def test_strona_pracy_kolejnosc_ustawiona_przez_uczelnie(
    client, praca_z_linkami, uczelnia
):
    uczelnia.kolejnosc_linkow_zewnetrznych = pozycje_dla_kolejnosci(
        ["pubmed", "www", "doi", "repozytorium"]
    )
    uczelnia.save()

    html = _strona(client, praca_z_linkami)

    assert _kolejnosc_na_stronie(html) == ["pubmed", "www", "doi", "repozytorium"]


def test_strona_pracy_ukryty_link_znika(client, praca_z_linkami, uczelnia):
    konf = pozycje_dla_kolejnosci(DOMYSLNA_KOLEJNOSC)
    for p in konf:
        if p["klucz"] == "doi":
            p["widoczny"] = False
    uczelnia.kolejnosc_linkow_zewnetrznych = konf
    uczelnia.save()

    html = _strona(client, praca_z_linkami)

    assert "external-link-item link-doi" not in html
    assert "external-link-item link-www" in html


def test_karta_znika_gdy_wszystkie_linki_pracy_ukryte(
    client, wydawnictwo_ciagle, uczelnia, denorms
):
    wydawnictwo_ciagle.doi = "10.1234/tylko-doi"
    wydawnictwo_ciagle.save()
    uczelnia.kolejnosc_linkow_zewnetrznych = [{"klucz": "doi", "widoczny": False}]
    uczelnia.save()

    html = _strona(client, wydawnictwo_ciagle)

    assert "external-links-card" not in html


def test_etykieta_i_podpis_linku_do_repozytorium(client, praca_z_linkami, uczelnia):
    uczelnia.etykieta_linku_repozytorium = "Repozytorium eRIKA"
    uczelnia.podpis_linku_repozytorium = "eRIKA"
    uczelnia.save()

    html = _strona(client, praca_z_linkami)

    assert "Repozytorium eRIKA" in html
    assert "Repozytorium DSpace" not in html
    assert f"https://erika.example/handle/{HANDLE}" in html


def test_etykieta_repozytorium_domyslna(client, praca_z_linkami, uczelnia):
    """Strażnik: bez ustawień etykieta i podpis jak dotąd."""
    html = _strona(client, praca_z_linkami)

    assert "Repozytorium DSpace" in html
    assert uczelnia.nazwa in html


# --- admin uczelni ----------------------------------------------------------


def test_admin_zapisuje_kolejnosc_i_etykiete(admin_app, uczelnia):
    url = reverse("admin:bpp_uczelnia_change", args=(uczelnia.pk,))
    res = admin_app.get(url)
    assert "kolejnosc-linkow-edytor" in res.text

    form = res.forms["uczelnia_form"]
    nowa = pozycje_dla_kolejnosci(
        ["pubmed", "nieznany", "repozytorium", "doi", "www", "pmc", "pbn"]
    )
    form["kolejnosc_linkow_zewnetrznych"] = json.dumps(nowa)
    form["etykieta_linku_repozytorium"] = "Repozytorium eRIKA"
    res2 = form.submit()
    assert res2.status_code == 302, res2.text[:2000]

    u = Uczelnia.objects.get(pk=uczelnia.pk)
    assert [p["klucz"] for p in u.kolejnosc_linkow_zewnetrznych] == [
        "pubmed",
        "repozytorium",
        "doi",
        "www",
        "pmc",
        "pbn",
    ]
    assert u.etykieta_linku_repozytorium == "Repozytorium eRIKA"


# --- migracja: istniejące uczelnie zachowują dotychczasową kolejność ----------


def test_migracja_zachowuje_kolejnosc_istniejacych_uczelni(uczelnia):
    migracja = importlib.import_module(
        "bpp.migrations.0566_uczelnia_kolejnosc_linkow_zewnetrznych"
    )
    assert migracja.KOLEJNOSC_SPRZED_FD707 == list(KOLEJNOSC_SPRZED_FD707)

    Uczelnia.objects.filter(pk=uczelnia.pk).update(kolejnosc_linkow_zewnetrznych=None)
    migracja.zachowaj_dotychczasowa_kolejnosc(django_apps, None)

    u = Uczelnia.objects.get(pk=uczelnia.pk)
    # Nowy rodzaj linku (surowe dane badawcze) doklejony na końcu.
    assert kolejnosc_widocznych(u.kolejnosc_linkow_zewnetrznych) == [
        *KOLEJNOSC_SPRZED_FD707,
        "dane_badawcze",
    ]


# --- surowe dane badawcze -----------------------------------------------------

DANE_DOI = "10.18150/FD707"
DANE_URL = f"https://doi.org/{DANE_DOI}"


@pytest.mark.parametrize(
    "wartosc", ["", DANE_DOI, DANE_URL, "https://repod.icm.edu.pl/dataset.xhtml"]
)
def test_dane_badawcze_walidator_przepuszcza(wartosc):
    from bpp.models.abstract.identifiers import waliduj_link_do_danych_badawczych

    waliduj_link_do_danych_badawczych(wartosc)


@pytest.mark.parametrize("wartosc", ["RepOD", "javascript:alert(1)", "ftp://x.pl/a"])
def test_dane_badawcze_walidator_odrzuca(wartosc):
    from django.core.exceptions import ValidationError

    from bpp.models.abstract.identifiers import waliduj_link_do_danych_badawczych

    with pytest.raises(ValidationError):
        waliduj_link_do_danych_badawczych(wartosc)


def test_dane_badawcze_url_z_samego_doi():
    from bpp.models import Wydawnictwo_Ciagle

    assert Wydawnictwo_Ciagle(dane_badawcze=DANE_DOI).dane_badawcze_url == DANE_URL
    assert Wydawnictwo_Ciagle(dane_badawcze=DANE_URL).dane_badawcze_url == DANE_URL
    assert Wydawnictwo_Ciagle().dane_badawcze_url == ""


@pytest.mark.parametrize(
    "fixture",
    [
        "wydawnictwo_ciagle",
        "wydawnictwo_zwarte",
        "praca_doktorska",
        "praca_habilitacyjna",
    ],
)
def test_strona_pracy_pokazuje_dane_badawcze(
    client, request, fixture, uczelnia, denorms
):
    praca = request.getfixturevalue(fixture)
    praca.dane_badawcze = DANE_DOI
    praca.save()

    html = _strona(client, praca)

    assert "external-link-item link-dane-badawcze" in html
    assert "Surowe dane badawcze" in html
    assert f'href="{DANE_URL}"' in html
    # Metadane strony: schema.org i Dublin Core.
    assert '"isBasedOn"' in html
    assert f'<meta name="DC.relation" content="{DANE_URL}"' in html


def test_dane_badawcze_ukryte_przez_uczelnie(
    client, wydawnictwo_ciagle, uczelnia, denorms
):
    wydawnictwo_ciagle.dane_badawcze = DANE_DOI
    wydawnictwo_ciagle.doi = "10.1234/inne"
    wydawnictwo_ciagle.save()
    uczelnia.kolejnosc_linkow_zewnetrznych = [
        {"klucz": "dane_badawcze", "widoczny": False}
    ]
    uczelnia.save()

    html = _strona(client, wydawnictwo_ciagle)

    assert "link-dane-badawcze" not in html
    assert "external-link-item link-doi" in html


def test_dane_badawcze_w_kolejnosci(client, praca_z_linkami, uczelnia):
    praca_z_linkami.dane_badawcze = DANE_URL
    praca_z_linkami.save()
    uczelnia.kolejnosc_linkow_zewnetrznych = pozycje_dla_kolejnosci(
        ["dane_badawcze", "repozytorium"]
    )
    uczelnia.save()

    html = _strona(client, praca_z_linkami)

    assert html.find("link-dane-badawcze") < html.find("external-link-item link-dspace")


@pytest.mark.parametrize(
    "fixture,nazwa_url",
    [
        ("wydawnictwo_ciagle", "api_v1:wydawnictwo_ciagle-detail"),
        ("wydawnictwo_zwarte", "api_v1:wydawnictwo_zwarte-detail"),
        ("praca_doktorska", "api_v1:praca_doktorska-detail"),
        ("praca_habilitacyjna", "api_v1:praca_habilitacyjna-detail"),
    ],
)
def test_api_zwraca_dane_badawcze(client, request, fixture, nazwa_url):
    praca = request.getfixturevalue(fixture)
    praca.dane_badawcze = DANE_DOI
    praca.save()

    res = client.get(reverse(nazwa_url, args=(praca.pk,)))

    assert res.status_code == 200
    assert res.json()["dane_badawcze"] == DANE_DOI


@pytest.mark.parametrize(
    "model",
    [
        "wydawnictwo_ciagle",
        "wydawnictwo_zwarte",
        "praca_doktorska",
        "praca_habilitacyjna",
    ],
)
def test_admin_formularz_ma_pole_dane_badawcze(admin_app, model):
    res = admin_app.get(reverse(f"admin:bpp_{model}_add"))
    assert "dane_badawcze" in res.forms[f"{model}_form"].fields


def test_dspace_eksportuje_dane_badawcze():
    from model_bakery import baker

    from dspace_api.adapters.wydawnictwo_ciagle import WydawnictwoCiagleDSpaceAdapter

    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="X", rok=2024, dane_badawcze=DANE_DOI
    )
    d = WydawnictwoCiagleDSpaceAdapter(rec).to_dspace_dict()
    assert d["dc.relation.uri"][0]["value"] == DANE_URL

    rec.dane_badawcze = ""
    assert "dc.relation.uri" not in WydawnictwoCiagleDSpaceAdapter(rec).to_dspace_dict()


def test_karta_linkow_to_zwykle_linki(client, praca_z_linkami, uczelnia):
    """Nazwa linku i „Otwórz” to <a href> (nie przycisk z JS) — działa
    środkowy przycisk myszy i „otwórz w nowej karcie”."""
    uczelnia.kolejnosc_linkow_zewnetrznych = None
    uczelnia.save()

    html = _strona(client, praca_z_linkami)

    karta = html[html.find('class="external-links-grid"') :]
    karta = karta[: karta.find("</ul>")]
    assert "data-open-url" not in karta
    assert f'href="https://doi.org/{praca_z_linkami.doi}"' in karta
    assert (
        f'href="https://www.ncbi.nlm.nih.gov/pubmed/{praca_z_linkami.pubmed_id}"'
        in karta
    )
    # Każdy wiersz ma ikonę w kafelku; repozytorium jako jedyne ma domek.
    assert karta.count("link-icon fi-home") == karta.count("link-dspace")
