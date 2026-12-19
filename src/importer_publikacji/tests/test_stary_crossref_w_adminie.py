"""Dawny ekran „Pobierz z CrossRef” w adminie → importer publikacji.

Ekran (``…/pobierz-z-crossref/``, ``…/pobierz-z-crossref-pbn/``) i formularz
„Dodaj” wypełniany po ``?identyfikator_doi=`` usunięto; stare adresy
przekierowują do importera na źródle CrossRef, z DOI z adresu.
"""

from urllib.parse import parse_qs, urlsplit

import pytest
from django.urls import NoReverseMatch, reverse

MODELE = ["wydawnictwo_ciagle", "wydawnictwo_zwarte"]
DOI = "10.1234/fd-stary-crossref"


def _cel(res):
    """(ścieżka, parametry) adresu, na który przekierowuje odpowiedź."""
    assert res.status_code == 302, res.status_code
    adres = urlsplit(res["Location"])
    return adres.path, parse_qs(adres.query)


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa", MODELE)
@pytest.mark.parametrize("sciezka", ["pobierz-z-crossref/", "pobierz-z-crossref-pbn/"])
def test_stary_ekran_przekierowuje_do_importera(admin_client, nazwa, sciezka):
    url = reverse(f"admin:bpp_{nazwa}_changelist") + sciezka

    sciezka_celu, parametry = _cel(admin_client.get(url))

    assert sciezka_celu == reverse("importer_publikacji:index")
    assert parametry == {"provider": ["CrossRef"]}


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa", MODELE)
@pytest.mark.parametrize("sciezka", ["pobierz-z-crossref/", "pobierz-z-crossref-pbn/"])
def test_stary_ekran_przekazuje_doi_do_importera(admin_client, nazwa, sciezka):
    url = reverse(f"admin:bpp_{nazwa}_changelist") + sciezka

    _, parametry = _cel(admin_client.get(url, {"identyfikator_doi": DOI}))

    assert parametry == {"provider": ["CrossRef"], "identifier": [DOI]}


@pytest.mark.django_db
def test_stary_ekran_przekazuje_doi_wyslane_formularzem(admin_client):
    """Karta otwarta przed aktualizacją wysyła DOI POST-em."""
    url = reverse("admin:bpp_wydawnictwo_zwarte_changelist") + "pobierz-z-crossref/"

    _, parametry = _cel(admin_client.post(url, {"identyfikator_doi": DOI}))

    assert parametry == {"provider": ["CrossRef"], "identifier": [DOI]}


@pytest.mark.django_db
def test_doi_ze_znakami_specjalnymi_dochodzi_bez_zmian(admin_client):
    doi = "10.1002/(SICI)1097-4636(199706)35:4<1::AID-JBM1>3.0.CO;2-#&x=1"
    url = reverse("admin:bpp_wydawnictwo_ciagle_add")

    _, parametry = _cel(admin_client.get(url, {"identyfikator_doi": doi}))

    assert parametry["identifier"] == [doi]


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa", MODELE)
def test_dodaj_z_doi_w_adresie_przekierowuje_do_importera(admin_client, nazwa):
    url = reverse(f"admin:bpp_{nazwa}_add")

    sciezka_celu, parametry = _cel(admin_client.get(url, {"identyfikator_doi": DOI}))

    assert sciezka_celu == reverse("importer_publikacji:index")
    assert parametry == {"provider": ["CrossRef"], "identifier": [DOI]}


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa", MODELE)
def test_strazniczy_dodaj_bez_doi_pokazuje_formularz(admin_client, nazwa):
    res = admin_client.get(reverse(f"admin:bpp_{nazwa}_add"))

    assert res.status_code == 200
    assert f'id="{nazwa}_form"' in res.content.decode()


@pytest.mark.django_db
def test_strazniczy_post_formularza_z_doi_w_adresie_nie_jest_przekierowany(
    admin_client,
):
    """Formularz otwarty przed aktualizacją wysyła POST na adres
    z ``?identyfikator_doi=`` — zapis nie może trafić do importera."""
    url = reverse("admin:bpp_wydawnictwo_ciagle_add") + f"?identyfikator_doi={DOI}"

    res = admin_client.post(url, {})

    # Pusty formularz: błędy walidacji, nie przekierowanie.
    assert res.status_code == 200


@pytest.mark.django_db
def test_przekierowanie_otwiera_importer_z_wpisanym_doi(importer_client, importer_user):
    # Redaktor wchodzi tu z modułu redagowania — ma dostęp do admina.
    importer_user.is_staff = True
    importer_user.save()
    url = reverse("admin:bpp_wydawnictwo_ciagle_changelist") + "pobierz-z-crossref/"

    res = importer_client.get(url, {"identyfikator_doi": DOI}, follow=True)

    tresc = res.content.decode()
    assert '<input type="hidden" name="provider" value="CrossRef"' in tresc
    assert f'value="{DOI}"' in tresc


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa", MODELE)
def test_przycisk_dodaj_z_crossref_otwiera_importer(admin_client, nazwa):
    tresc = admin_client.get(reverse(f"admin:bpp_{nazwa}_changelist")).content
    tresc = tresc.decode()

    adres = reverse("importer_publikacji:index") + "?provider=CrossRef"
    assert f'href="{adres}"' in tresc
    assert "Dodaj z CrossRef API" in tresc
    assert "pobierz-z-crossref" not in tresc


@pytest.mark.parametrize(
    "nazwa",
    [
        "api_ustaw_orcid",
        "api_ustaw_strony",
        "api_ustaw_tom",
        "api_ustaw_nr_zeszytu",
        "api_ustaw_streszczenie",
    ],
)
def test_api_ustawiania_pol_z_porownania_usuniete(nazwa):
    with pytest.raises(NoReverseMatch):
        reverse(f"bpp:{nazwa}")
