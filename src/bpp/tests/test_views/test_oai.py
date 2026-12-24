"""Endpoint OAI-PMH.

Wszystkie testy biorą fixture ``uczelnia``: to z uczelni wynika identyfikator
repozytorium i to ona decyduje, czy endpoint jest w ogóle udostępniany —
bez niej ``/oai/`` odpowiada 404 (patrz ``test_oai_identyfikator.py``).
"""

import xml.etree.ElementTree as ET

import pytest
from django.urls.base import reverse


@pytest.mark.django_db
def test_proper_content_type(uczelnia, client):
    url = reverse("bpp:oai")
    url += "/oai-pmh-repository.xml?verb=Identify"
    res = client.get(url)
    assert "xml" in res["Content-type"]


@pytest.mark.django_db
def test_identify(uczelnia, wydawnictwo_ciagle, client):
    identify = reverse("bpp:oai") + "?verb=Identify"
    res = client.get(identify)
    assert res.status_code == 200


def toXML(response):
    return ET.fromstring(response.content.decode("utf-8"))


@pytest.mark.django_db
def test_listRecords(uczelnia, ksiazka, client):
    listRecords = reverse("bpp:oai") + "?verb=ListRecords&metadataPrefix=oai_dc"
    res = client.get(listRecords)

    ET.fromstring(res.content.decode("utf-8"))
    assert "Tytul Wydawnictwo" in toXML(res)[2][0][1][0][1].text


@pytest.mark.django_db
def test_listRecords_status_korekty(
    ksiazka, client, uczelnia, przed_korekta, po_korekcie
):
    uczelnia.ukryj_status_korekty_set.create(status_korekty=przed_korekta)

    ksiazka.status_korekty = przed_korekta
    ksiazka.save()

    listRecords = reverse("bpp:oai") + "?verb=ListRecords&metadataPrefix=oai_dc"
    res = toXML(client.get(listRecords))

    with pytest.raises(IndexError):
        assert "Tytul Wydawnictwo" in res[2][0][1][0][1].text

    ksiazka.status_korekty = po_korekcie
    ksiazka.save()
    listRecords = reverse("bpp:oai") + "?verb=ListRecords&metadataPrefix=oai_dc"
    res = toXML(client.get(listRecords))

    assert "Tytul Wydawnictwo" in res[2][0][1][0][1].text


@pytest.mark.django_db
def test_listRecords_no_queries_zwarte(
    uczelnia, ksiazka, client, django_assert_max_num_queries
):
    listRecords = reverse("bpp:oai") + "?verb=ListRecords&metadataPrefix=oai_dc"
    with django_assert_max_num_queries(9):
        res = client.get(listRecords)
    assert "Tytul Wydawnictwo" in toXML(res)[2][0][1][0][1].text


@pytest.mark.django_db
def test_listRecords_no_queries_ciagle(
    uczelnia, artykul, client, django_assert_max_num_queries
):
    listRecords = reverse("bpp:oai") + "?verb=ListRecords&metadataPrefix=oai_dc"
    with django_assert_max_num_queries(10):
        res = client.get(listRecords)
    assert "Tytul Wydawnictwo" in toXML(res)[2][0][1][0][1].text


def _slowa_z_oai(client):
    res = client.get(reverse("bpp:oai") + "?verb=ListRecords&metadataPrefix=oai_dc")
    return [
        e.text for e in toXML(res).iter("{http://purl.org/dc/elements/1.1/}subject")
    ]


@pytest.mark.django_db
def test_listRecords_kazde_slowo_kluczowe_to_osobny_subject(uczelnia, ksiazka, client):
    """Dawniej praca z polskim słowem kluczowym wywracała całą odpowiedź."""
    ksiazka.slowa_kluczowe.add("rak", "serce")
    assert sorted(_slowa_z_oai(client)) == ["rak", "serce"]


@pytest.mark.django_db
def test_listRecords_slowa_polskie_i_angielskie(uczelnia, ksiazka, client):
    ksiazka.slowa_kluczowe.add("rak", "DNA")
    ksiazka.slowa_kluczowe_eng = ["cancer", "DNA"]
    ksiazka.save()
    slowa = _slowa_z_oai(client)
    # polskie najpierw, to samo słowo w obu językach tylko raz
    assert sorted(slowa[:2]) == ["DNA", "rak"]
    assert slowa[2:] == ["cancer"]


@pytest.mark.django_db
def test_listRecords_bez_slow_kluczowych(uczelnia, ksiazka, client):
    assert _slowa_z_oai(client) == []


@pytest.mark.django_db
def test_slowa_bez_zapytania_na_rekord(
    uczelnia, ksiazka, artykul, client, django_assert_max_num_queries
):
    for praca in (ksiazka, artykul):
        praca.slowa_kluczowe_eng = ["cancer"]
        praca.save()
        praca.slowa_kluczowe.add("rak", "serce", "płuco")
    with django_assert_max_num_queries(11):
        slowa = _slowa_z_oai(client)
    assert sorted(slowa) == sorted(["rak", "serce", "płuco", "cancer"] * 2)
