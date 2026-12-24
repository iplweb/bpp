"""Sekcja „Pokaż pełny rekord (Dublin Core)” na stronie rekordu."""

import pytest
from django.urls import reverse
from model_bakery import baker

from dspace_api.dublin_core import wiersze_dublin_core
from dspace_api.models import Mapowanie_Pola_DSpace


@pytest.fixture
def praca(db):
    jezyk = baker.make("bpp.Jezyk", skrot="en")
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="Tytuł pracy",
        rok=2024,
        jezyk=jezyk,
        doi="10.1234/abc",
    )
    for kolejnosc, nazwisko in enumerate(["Kowalski", "Nowak"]):
        autor = baker.make("bpp.Autor", nazwisko=nazwisko, imiona="Jan")
        baker.make(
            "bpp.Wydawnictwo_Ciagle_Autor",
            rekord=rec,
            autor=autor,
            kolejnosc=kolejnosc,
        )
    return rec


@pytest.mark.django_db
def test_dublin_core_rekordu_wiersze_posortowane_po_polu(praca):
    wiersze = wiersze_dublin_core(praca)

    assert ("dc.title", "Tytuł pracy") in wiersze
    assert ("dc.date.issued", "2024") in wiersze
    assert ("dc.identifier.doi", "10.1234/abc") in wiersze
    assert ("dc.language.iso", "en") in wiersze
    assert ("dc.type", "article") in wiersze

    pola = [pole for pole, _ in wiersze]
    assert pola == sorted(pola)

    autorzy = [w for p, w in wiersze if p == "dc.contributor.author"]
    assert autorzy == ["Kowalski, Jan", "Nowak, Jan"]


@pytest.mark.django_db
def test_dublin_core_rekordu_uwzglednia_mapowanie_uczelni(praca, uczelnia):
    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=uczelnia, zrodlo="doi", pole_dspace="dc.identifier.doi", wlaczone=False
    )
    Mapowanie_Pola_DSpace.objects.create(
        uczelnia=uczelnia, zrodlo="rok", pole_dspace="dc.date.created"
    )

    wiersze = wiersze_dublin_core(praca, uczelnia)

    assert not [p for p, _ in wiersze if p == "dc.identifier.doi"]
    assert ("dc.date.created", "2024") in wiersze


@pytest.mark.django_db
def test_dublin_core_rekordu_bez_rekordu():
    assert wiersze_dublin_core(None) == []


def _url_pelnego(praca):
    from bpp.models import Rekord

    return reverse(
        "bpp:browse_praca_pelny_rekord",
        args=(Rekord.objects.get_for_model(praca).slug,),
    )


@pytest.mark.django_db
def test_strona_rekordu_ma_link_do_pelnego_rekordu(client, praca, uczelnia):
    resp = client.get(praca.get_absolute_url(), follow=True)
    assert resp.status_code == 200
    tresc = resp.content.decode("utf-8")

    assert "Pokaż pełny rekord (Dublin Core)" in tresc
    assert f'href="{_url_pelnego(praca)}"' in tresc
    # Tabeli nie ma na stronie rekordu — jest na osobnej stronie.
    assert "dc.contributor.author" not in tresc


@pytest.mark.django_db
def test_strona_pelnego_rekordu(client, praca, uczelnia):
    resp = client.get(_url_pelnego(praca))
    assert resp.status_code == 200
    tresc = resp.content.decode("utf-8")

    assert "<td" in tresc
    assert "dc.contributor.author" in tresc
    assert "Kowalski, Jan" in tresc
    assert "dc.title" in tresc
    assert "Pokaż prosty rekord" in tresc
    prosty = reverse(
        "bpp:browse_praca_by_slug", args=(_url_pelnego(praca).split("/")[-3],)
    )
    assert f'href="{prosty}"' in tresc


@pytest.mark.django_db
def test_strona_pelnego_rekordu_nieznany_slug(client, uczelnia):
    resp = client.get(
        reverse("bpp:browse_praca_pelny_rekord", args=("nie-ma-takiego",))
    )
    assert resp.status_code == 404


@pytest.mark.django_db
def test_strona_pelnego_rekordu_ukryty_status(client, praca, uczelnia, mocker):
    mocker.patch(
        "bpp.views.browse.rekord.ukryte_statusy_dla",
        return_value=[praca.status_korekty_id],
    )
    resp = client.get(_url_pelnego(praca))
    assert resp.status_code == 403


@pytest.mark.django_db
def test_strona_pelnego_rekordu_stary_adres_przekierowuje(client, praca, uczelnia):
    """Po zmianie tytułu stary adres pełnego rekordu przekierowuje (301) na
    bieżący — tak jak zwykła strona rekordu."""
    stary = _url_pelnego(praca)
    praca.tytul_oryginalny = "Zupełnie inny tytuł"
    praca.save()
    nowy = _url_pelnego(praca)
    assert nowy != stary

    resp = client.get(stary)
    assert resp.status_code == 301
    assert resp["Location"] == nowy
