"""„Problemy PBN”: panel „Działania” w szczegółach problemu (FD#514).

Dawniej przy „Publikacja nie istnieje w BPP” szczegóły tylko pisały,
że należy pracę zaimportować — bez odnośnika do importera.
"""

import pytest
from model_bakery import baker

from komparator_pbn_udzialy.models import BrakAutoraWPublikacji


def _brak(typ):
    naukowiec = baker.make(
        "pbn_api.Scientist", name="Grażyna", lastName="Testowa", orcid=""
    )
    oswiadczenie = baker.make(
        "pbn_api.OswiadczenieInstytucji",
        personId=naukowiec,
        publicationId=baker.make("pbn_api.Publication", year=2023, title="Praca"),
    )
    return BrakAutoraWPublikacji.objects.create(
        pbn_scientist=naukowiec, oswiadczenie_instytucji=oswiadczenie, typ=typ
    )


def _url(brak):
    return f"/komparator-pbn-udzialy/brakujacy-autorzy/{brak.pk}/"


@pytest.mark.django_db
def test_brak_publikacji_link_do_importera(admin_client):
    brak = _brak(BrakAutoraWPublikacji.TYP_BRAK_PUBLIKACJI)
    uid = brak.oswiadczenie_instytucji.publicationId.pk

    tresc = admin_client.get(_url(brak)).content.decode()

    assert "Zaimportuj pracę z PBN do BPP" in tresc
    assert f"/importer_publikacji/?provider=PBN&amp;identifier={uid}" in tresc
    # Autor może być w BPP — przy braku publikacji nie proponujemy nowego.
    assert "Utwórz autora w BPP" not in tresc


@pytest.mark.django_db
def test_brak_autora_formularz_nowego_autora(admin_client):
    brak = _brak(BrakAutoraWPublikacji.TYP_BRAK_AUTORA_W_BPP)

    tresc = admin_client.get(_url(brak)).content.decode()

    assert "Utwórz autora w BPP" in tresc
    assert "/admin/bpp/autor/add/?imiona=Gra%C5%BCyna&amp;nazwisko=Testowa" in tresc


@pytest.mark.django_db
def test_brak_powiazania_bez_importu_i_nowego_autora(admin_client):
    brak = _brak(BrakAutoraWPublikacji.TYP_BRAK_POWIAZANIA)
    # Brak powiązania = praca jest w BPP, tylko bez tego autora.
    brak.publikacja = baker.make("bpp.Wydawnictwo_Ciagle")
    brak.save()

    tresc = admin_client.get(_url(brak)).content.decode()

    assert "Działania" in tresc
    assert "Zaimportuj pracę z PBN do BPP" not in tresc
    assert "Utwórz autora w BPP" not in tresc
