"""``/bpp/autor/orcid/<ORCID>/`` → 302 na stronę autora; brak albo
schowany autor → 404."""

import pytest
from django.urls import reverse
from model_bakery import baker

pytestmark = pytest.mark.django_db

ORCID = "0000-0002-1825-009X"

#: Schowana strona autora wymaga też ukrycia w wyszukiwaniu i indeksie.
SCHOWANY = {
    "pokazuj_strone_autora": False,
    "pokazuj_w_wyszukiwaniu": False,
    "pokazuj_w_indeksie": False,
}


def _adres(orcid):
    return reverse("bpp:browse_autor_orcid", args=(orcid,))


@pytest.mark.parametrize(
    "zapis",
    [
        ORCID,
        ORCID + "/",
        ORCID.lower() + "/",
        f"https://orcid.org/{ORCID}/",
        f"https:/orcid.org/{ORCID}",
        f"http://www.ORCID.org/{ORCID.lower()}",
    ],
)
def test_przekierowanie_na_strone_autora(client, zapis):
    autor = baker.make("bpp.Autor", nazwisko="Kowalski", imiona="Jan", orcid=ORCID)
    resp = client.get(_adres(zapis))
    assert resp.status_code == 302
    assert resp["Location"] == autor.get_absolute_url()


def test_nieznany_orcid_404(client):
    assert client.get(_adres("0000-0001-2345-6789/")).status_code == 404


def test_niepoprawny_orcid_404(client):
    assert client.get(_adres("nie-orcid/")).status_code == 404


def test_schowany_autor_404(client):
    baker.make("bpp.Autor", orcid=ORCID, **SCHOWANY)
    assert client.get(_adres(ORCID + "/")).status_code == 404


def test_schowany_autor_widoczny_dla_redaktora(admin_client):
    autor = baker.make("bpp.Autor", orcid=ORCID, **SCHOWANY)
    resp = admin_client.get(_adres(ORCID + "/"))
    assert resp.status_code == 302
    assert resp["Location"] == autor.get_absolute_url()


def test_adres_publiczny():
    assert _adres(ORCID + "/") == f"/bpp/autor/orcid/{ORCID}/"
