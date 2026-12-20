"""FD#720: komparator publikacji PBN w instalacji wielouczelnianej pokazuje
tylko prace z autorem z jednostki uczelni z domeny."""

from io import BytesIO

import pytest
from model_bakery import baker
from openpyxl import load_workbook

from komparator_publikacji_pbn.core import przelicz

URL = "/komparator-publikacji-pbn/2026-2030/"
U1 = {"HTTP_HOST": "uczelnia1.localhost"}
U2 = {"HTTP_HOST": "uczelnia2.localhost"}


def _praca(tytul, *uczelnie):
    """Praca 2027 z różnicą tytułu względem PBN, z autorami z ``uczelnie``."""
    pbn = baker.make(
        "pbn_api.Publication",
        mongoId=f"pbn-{tytul}",
        title=f"{tytul} w PBN",
        year=2027,
        status="ACTIVE",
        versions=[{"current": True, "object": {"title": f"{tytul} w PBN"}}],
    )
    praca = baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny=tytul, rok=2027, pbn_uid=pbn
    )
    for kolejnosc, uczelnia in enumerate(uczelnie):
        baker.make(
            "bpp.Wydawnictwo_Ciagle_Autor",
            rekord=praca,
            kolejnosc=kolejnosc,
            autor=baker.make("bpp.Autor"),
            jednostka=baker.make("bpp.Jednostka", uczelnia=uczelnia),
        )
    return praca


def _tytuly(response):
    return {
        c["bpp_publication"].tytul_oryginalny for c in response.context["comparisons"]
    }


@pytest.fixture
def prace(uczelnia1, uczelnia2, settings):
    settings.ALLOWED_HOSTS = ["*"]
    _praca("Moja", uczelnia1)
    _praca("Cudza", uczelnia2)
    _praca("Wspólna", uczelnia1, uczelnia2)
    przelicz()


@pytest.mark.django_db
def test_lista_tylko_prac_biezacej_uczelni(admin_client, prace):
    """Dawniej obie uczelnie widziały na liście różnice wszystkich prac."""
    moje = admin_client.get(URL, **U1)
    cudze = admin_client.get(URL, **U2)

    assert _tytuly(moje) == {"Moja", "Wspólna"}
    assert _tytuly(cudze) == {"Cudza", "Wspólna"}
    assert moje.context["paginator"].count == 2
    tresc = moje.content.decode()
    assert "Pokazuję tylko prace uczelni" in tresc
    assert "Uczelnia Pierwsza" in tresc


@pytest.mark.django_db
def test_eksport_xlsx_tylko_prac_biezacej_uczelni(admin_client, prace):
    response = admin_client.get(URL, {"export": "xlsx"}, **U2)

    assert response.status_code == 200
    arkusz = load_workbook(BytesIO(b"".join(response.streaming_content))).active
    tresc = " ".join(str(c.value) for wiersz in arkusz.iter_rows() for c in wiersz)
    assert "Cudza" in tresc
    assert "Wspólna" in tresc
    assert "Moja" not in tresc.replace("Moja w PBN", "")


@pytest.mark.django_db
def test_jedna_uczelnia_bez_zawezania(admin_client, uczelnia1, settings):
    """Instalacja z jedną uczelnią: lista jak dotąd, także prace bez autorów."""
    settings.ALLOWED_HOSTS = ["*"]
    _praca("Moja", uczelnia1)
    _praca("Bez autorów")
    przelicz()

    response = admin_client.get(URL, **U1)

    assert _tytuly(response) == {"Moja", "Bez autorów"}
    assert "Pokazuję tylko prace uczelni" not in response.content.decode()
