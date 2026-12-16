"""Eksport propozycji odpowiedników w DSpace do XLSX (link „Eksport” na liście
propozycji w panelu administracyjnym)."""

from io import BytesIO

import openpyxl
import pytest
from django.urls import reverse
from model_bakery import baker

API = "https://repo.example/server/api"


@pytest.fixture
def uczelnia_dspace(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()
    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = API
    u.save()
    return u


def _propozycja(dopasowanie, rec, handle, **kw):
    from dspace_api.models import PEWNOSC, Propozycja_Odpowiednika_DSpace

    return Propozycja_Odpowiednika_DSpace.objects.create(
        dopasowanie=dopasowanie,
        rekord=rec,
        tytul_bpp=rec.tytul_oryginalny,
        rok_bpp=rec.rok,
        handle=handle,
        url=f"https://repo.example/items/{handle}",
        pewnosc=kw.pop("pewnosc", PEWNOSC.PRAWDOPODOBNE),
        **kw,
    )


def _wiersze(content):
    ws = openpyxl.load_workbook(BytesIO(content)).active
    naglowki = [c.value for c in ws[1]]
    return [
        dict(zip(naglowki, [c.value for c in row], strict=True))
        for row in ws.iter_rows(2)
    ]


@pytest.mark.django_db
def test_eksport_propozycji_xlsx_wg_filtrow(admin_client, uczelnia_dspace):
    from dspace_api.models import Dopasowanie_DSpace, Propozycja_Odpowiednika_DSpace

    d = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    inne = Dopasowanie_DSpace.objects.create(uczelnia=uczelnia_dspace)
    rec = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="Tytuł <i>pracy</i>",
        rok=2021,
        doi="10.1/abc",
    )
    _propozycja(d, rec, "11315/7", tytul_dspace="Tytuł pracy", rok_dspace="2021")
    _propozycja(
        d,
        baker.make("bpp.Wydawnictwo_Zwarte", tytul_oryginalny="Odrzucona"),
        "11315/8",
        decyzja=Propozycja_Odpowiednika_DSpace.DECYZJA.ODRZUCONO,
    )
    _propozycja(
        inne,
        baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny="Inny przebieg"),
        "11315/9",
    )

    lista = reverse("admin:dspace_api_propozycja_odpowiednika_dspace_changelist")
    filtry = f"?dopasowanie__id__exact={d.pk}&decyzja__exact=czeka"
    eksport = reverse("admin:dspace_api_propozycja_odpowiednika_dspace_export")

    # Link „Eksport” na liście niesie bieżące filtry.
    res = admin_client.get(lista + filtry)
    assert res.status_code == 200
    assert eksport in res.content.decode()

    res = admin_client.get(eksport + filtry)
    assert res.status_code == 200, res.content[:500]
    assert "propozycje-odpowiednikow-dspace-" in res["Content-Disposition"]

    wiersze = _wiersze(res.content)
    assert len(wiersze) == 1
    w = wiersze[0]
    assert w["Tytuł w BPP"] == "Tytuł pracy"
    assert str(w["Rok w BPP"]) == "2021"
    assert w["DOI w BPP"] == "10.1/abc"
    assert w["Rekord w BPP (strona)"].endswith(
        reverse("bpp:browse_praca", args=("wydawnictwo_ciagle", rec.pk))
    )
    assert w["Rekord w BPP (redagowanie)"].endswith(
        reverse("admin:bpp_wydawnictwo_ciagle_change", args=[rec.pk])
    )
    assert w["Tytuł w repozytorium"] == "Tytuł pracy"
    assert w["Handle w repozytorium"] == "11315/7"
    assert w["Rekord w repozytorium (adres)"] == "https://repo.example/handle/11315/7"
    assert w["Pewność dopasowania"] == "prawdopodobne (zgodny tytuł i rok)"
    assert w["Decyzja"] == "czeka na decyzję"

    # Adresy są klikalnymi linkami z pełnym adresem widocznym w komórce
    # (nie formułą HYPERLINK z napisem „[link]”).
    ws = openpyxl.load_workbook(BytesIO(res.content)).active
    naglowki = [c.value for c in ws[1]]
    for kolumna in (
        "Rekord w BPP (strona)",
        "Rekord w BPP (redagowanie)",
        "Rekord w repozytorium (adres)",
    ):
        komorka = ws.cell(row=2, column=naglowki.index(kolumna) + 1)
        assert komorka.hyperlink is not None
        assert komorka.hyperlink.target == komorka.value
        assert komorka.value.startswith("http")

    # Bez filtrów — wszystkie propozycje.
    res = admin_client.get(eksport)
    assert len(_wiersze(res.content)) == 3


@pytest.mark.django_db
def test_eksport_propozycji_wymaga_prawa_podgladu(client, uczelnia_dspace):
    from django.contrib.auth import get_user_model

    staff = get_user_model().objects.create_user(
        "bez_praw", password="x", is_staff=True
    )
    client.force_login(staff)
    res = client.get(reverse("admin:dspace_api_propozycja_odpowiednika_dspace_export"))
    assert res.status_code == 403
