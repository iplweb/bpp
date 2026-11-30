import json

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Zrodlo

URL = "przemapuj_zrodlo:zrodlo-docelowe-autocomplete"


def _wyniki(klient, zrodlo=None, q=""):
    dane = {"q": q}
    if zrodlo is not None:
        dane["forward"] = json.dumps({"zrodlo_zrodlowe": zrodlo.pk})
    resp = klient.get(reverse(URL), dane)
    assert resp.status_code == 200
    return [int(w["id"]) for w in resp.json()["results"]]


def _zrodlo(nazwa, **kw):
    kw.setdefault("pbn_uid", None)
    return baker.make(Zrodlo, nazwa=nazwa, skrot=nazwa, issn="", e_issn="", **kw)


@pytest.mark.django_db
def test_bez_tekstu_podobne_do_10_bez_siebie(admin_client):
    zrodlo = _zrodlo("Roczniki Testowe")
    podobne = {_zrodlo(f"Roczniki Testowe {i}").pk for i in range(12)}
    _zrodlo("Zupełnie inny periodyk")

    wyniki = _wyniki(admin_client, zrodlo)

    assert len(wyniki) == 10
    assert set(wyniki) <= podobne


@pytest.mark.django_db
def test_bez_tekstu_najlepsze_dopasowanie_pierwsze(admin_client):
    zrodlo = _zrodlo("Roczniki Testowe")
    _zrodlo("Roczniki Testowe Dodatek")
    identyczne = _zrodlo("ROCZNIKI TESTOWE")

    assert _wyniki(admin_client, zrodlo)[0] == identyczne.pk


@pytest.mark.django_db
def test_bez_tekstu_zrodlo_ministerialne_tylko_to_samo_mnisw(admin_client):
    def journal(mnisw):
        return baker.make("pbn_api.Journal", mniswId=mnisw, status="ACTIVE")

    zrodlo = _zrodlo("Roczniki Testowe", pbn_uid=journal(7))
    to_samo = _zrodlo("Roczniki Testowe 1", pbn_uid=journal(7))
    _zrodlo("Roczniki Testowe 2", pbn_uid=journal(8))
    _zrodlo("Roczniki Testowe 3")

    assert _wyniki(admin_client, zrodlo) == [to_samo.pk]


@pytest.mark.django_db
def test_z_tekstem_wszystkie_pasujace_bez_siebie(admin_client):
    zrodlo = _zrodlo("Roczniki Testowe")
    inne = {_zrodlo(f"Inny periodyk {i}").pk for i in range(3)}
    _zrodlo("Roczniki Testowe 1")

    assert set(_wyniki(admin_client, zrodlo, "periodyk")) == inne
    assert zrodlo.pk not in _wyniki(admin_client, zrodlo, "Roczniki")


@pytest.mark.django_db
def test_z_tekstem_lista_nie_jest_ucinana(admin_client):
    zrodlo = _zrodlo("Roczniki")
    for i in range(25):
        _zrodlo(f"Periodyk {i:02}")
    dane = {"q": "Periodyk", "forward": json.dumps({"zrodlo_zrodlowe": zrodlo.pk})}

    znalezione = set()
    for strona in range(1, 4):
        resp = admin_client.get(reverse(URL), {**dane, "page": strona})
        znalezione |= {w["id"] for w in resp.json()["results"]}

    assert len(znalezione) == 25


@pytest.mark.django_db
def test_formularz_przekazuje_zrodlo_do_podpowiedzi(admin_client):
    zrodlo = _zrodlo("Roczniki Testowe")
    baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)

    tresc = admin_client.get(
        reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    ).content.decode()

    assert reverse(URL) in tresc
    assert f'"val": {zrodlo.pk}' in tresc.replace("&quot;", '"')


@pytest.mark.django_db
def test_podpowiedzi_tylko_dla_redakcji(client):
    assert client.get(reverse(URL)).status_code in (302, 403)
