"""FD#720: pulpit komparatora PBN w instalacji wielouczelnianej pokazuje
liczniki tylko uczelni z domeny, a kafelki prowadzą do list admina
zawężonych tak samo (``?uczelnia=biezaca``)."""

import pytest
from model_bakery import baker

from bpp import const

URL = "/komparator_pbn/2026-2030/"
U1 = {"HTTP_HOST": "uczelnia1.localhost"}
U2 = {"HTTP_HOST": "uczelnia2.localhost"}


@pytest.fixture
def dwie_uczelnie(uczelnia1, uczelnia2, settings):
    settings.ALLOWED_HOSTS = ["*"]
    uczelnia1.pbn_uid = baker.make("pbn_api.Institution", mongoId="inst-1")
    uczelnia2.pbn_uid = baker.make("pbn_api.Institution", mongoId="inst-2")
    uczelnia1.save()
    uczelnia2.save()
    return uczelnia1, uczelnia2


def _praca(uczelnia, **kwargs):
    """Praca 2027 z autorem z jednostki ``uczelnia``, wysyłalna do PBN."""
    praca = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        rok=2027,
        doi="10.1/x",
        charakter_formalny=baker.make(
            "bpp.Charakter_Formalny", rodzaj_pbn=const.RODZAJ_PBN_ARTYKUL
        ),
        **kwargs,
    )
    baker.make(
        "bpp.Wydawnictwo_Ciagle_Autor",
        rekord=praca,
        autor=baker.make("bpp.Autor"),
        jednostka=baker.make("bpp.Jednostka", uczelnia=uczelnia),
    )
    return praca


def _publikacja_pbn(uczelnia, status="ACTIVE"):
    publikacja = baker.make(
        "pbn_api.Publication", year=2027, status=status, title="Tytuł PBN"
    )
    baker.make(
        "pbn_api.OswiadczenieInstytucji",
        institutionId=uczelnia.pbn_uid,
        publicationId=publikacja,
        personId=baker.make("pbn_api.Scientist"),
    )
    return publikacja


def _naukowiec_pbn(uczelnia):
    return baker.make(
        "pbn_api.Scientist",
        from_institution_api=True,
        status="ACTIVE",
        versions=[
            {
                "current": True,
                "object": {
                    "currentEmployments": [{"institutionId": str(uczelnia.pbn_uid_id)}]
                },
            }
        ],
    )


@pytest.fixture
def dane(dwie_uczelnie):
    u1, u2 = dwie_uczelnie
    for u in (u1, u2):
        _praca(u)  # nigdy nie wysłana do PBN
        _publikacja_pbn(u)  # w PBN, bez odpowiednika w BPP
        _praca(u, pbn_uid=_publikacja_pbn(u, status="DELETED"))
        _naukowiec_pbn(u)  # w PBN, bez odpowiednika w BPP
        autor = baker.make(
            "bpp.Autor",
            pbn_uid=baker.make("pbn_api.Scientist", status="DELETED"),
            aktualna_jednostka=baker.make("bpp.Jednostka", uczelnia=u),
        )
        assert autor.pbn_uid.status == "DELETED"
    return u1, u2


LICZNIKI_JEDNEJ_UCZELNI = {
    "ciagle_not_sent": 1,
    "pbn_publications_not_in_bpp": 1,
    "deleted_pbn_in_bpp": 1,
    "pbn_scientists_not_in_bpp": 1,
    "deleted_pbn_scientists_in_bpp": 1,
}


@pytest.mark.django_db
def test_pulpit_liczniki_tylko_biezacej_uczelni(admin_client, dane):
    """Dawniej każda uczelnia widziała na pulpicie sumę dla obu uczelni."""
    for host in (U1, U2):
        response = admin_client.get(URL, **host)
        assert response.status_code == 200
        ctx = response.context
        assert {k: ctx[k] for k in LICZNIKI_JEDNEJ_UCZELNI} == (LICZNIKI_JEDNEJ_UCZELNI)
        assert ctx["tylko_biezaca_uczelnia"] is True
        assert ctx["filtr_uczelni_admin"] == "&uczelnia=biezaca"
        assert b"uczelnia=biezaca" in response.content
        assert "Pokazuję tylko rekordy uczelni" in response.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "lista",
    [
        "/admin/pbn_api/publication/?odpowiednik=brak&status=ACTIVE",
        "/admin/pbn_api/publication/?odpowiednik=jest&status=DELETED",
        "/admin/pbn_api/scientist/?from_institution_api__exact=1&odpowiednik=brak",
        "/admin/pbn_api/scientist/?status=DELETED&odpowiednik=jest",
        "/admin/bpp/wydawnictwo_ciagle/?pbn_uid_id__isnull=True",
    ],
)
def test_listy_admina_z_kafelkow_zawezone_do_uczelni(admin_client, dane, lista):
    """Kafelek prowadzi do listy z tymi samymi rekordami, co licznik."""
    url = lista + "&uczelnia=biezaca"
    for host in (U1, U2):
        response = admin_client.get(url, **host)
        assert response.status_code == 200, response.content[:500]
        assert response.context["cl"].result_count == 1


@pytest.mark.django_db
def test_lista_admina_bez_parametru_pokazuje_wszystko(admin_client, dane):
    response = admin_client.get("/admin/pbn_api/scientist/?status=DELETED", **U1)
    assert response.context["cl"].result_count == 2


@pytest.mark.django_db
def test_jedna_uczelnia_bez_zawezania(admin_client, uczelnia1, settings):
    """Instalacja z jedną uczelnią: liczniki jak dotąd, bez napisu i parametru."""
    settings.ALLOWED_HOSTS = ["*"]
    _praca(uczelnia1)
    _praca(uczelnia1)
    response = admin_client.get(URL, **U1)
    assert response.context["ciagle_not_sent"] == 2
    assert response.context["tylko_biezaca_uczelnia"] is False
    assert response.context["filtr_uczelni_admin"] == ""
    assert "Pokazuję tylko rekordy uczelni" not in response.content.decode()


KAFELKI = {
    "pbn_publications_not_in_bpp": (
        "/admin/pbn_api/publication/?odpowiednik=brak&status=ACTIVE"
        "&year__gte=2026&year__lte=2030"
    ),
    "deleted_pbn_in_bpp": "/admin/pbn_api/publication/?odpowiednik=jest&status=DELETED",
    "deleted_pbn_scientists_in_bpp": (
        "/admin/pbn_api/scientist/?status=DELETED&odpowiednik=jest"
    ),
}


@pytest.mark.django_db
def test_licznik_rowny_liscie_z_kafelka_w_przypadkach_brzegowych(admin_client, dane):
    """Recenzja PR 1430: licznik i lista z kafelka liczą tą samą regułą."""
    u1, u2 = dane
    # Naukowiec skasowany w PBN, zatrudniony w U1, bez autora w BPP.
    skasowany = _naukowiec_pbn(u1)
    skasowany.status = "DELETED"
    skasowany.save()
    # Publikacja skasowana w PBN: w BPP tylko autorzy U2, w lustrze
    # oświadczenie U1 — należy do obu uczelni.
    wspolna = _publikacja_pbn(u1, status="DELETED")
    _praca(u2, pbn_uid=wspolna)

    for host in (U1, U2):
        ctx = admin_client.get(URL, **host).context
        for klucz, url in KAFELKI.items():
            lista = admin_client.get(url + "&uczelnia=biezaca", **host)
            assert ctx[klucz] == lista.context["cl"].result_count, (host, klucz)
