"""API: autorzy, powiązania autor–jednostka, jednostki i uczelnie zawężone
do uczelni z domeny żądania (multi-hosted).

Hiperłącze z publikacji uczelni A do współautora z jednostki uczelni B
prowadzi wtedy do 404 — to akceptowane, ale serializacja publikacji nie może
się przez to wywracać.
"""

import pytest
from django.urls import reverse
from model_bakery import baker


@pytest.fixture
def dwie_uczelnie(
    uczelnia1,
    uczelnia2,
    jednostka_uczelnia1,
    jednostka_uczelnia2,
    autor_uczelnia1,
    autor_uczelnia2,
    settings,
):
    settings.ALLOWED_HOSTS = ["*"]


def _ids(res):
    dane = res.json()
    wyniki = dane["results"] if isinstance(dane, dict) else dane
    return {w["id"] for w in wyniki}


@pytest.mark.django_db
def test_lista_autorow_tylko_z_uczelni(
    client, site1, dwie_uczelnie, autor_uczelnia1, autor_uczelnia2
):
    res = client.get(reverse("api_v1:autor-list"), HTTP_HOST=site1.domain)

    assert res.status_code == 200
    assert _ids(res) == {autor_uczelnia1.pk}


@pytest.mark.django_db
def test_autor_innej_uczelni_404(
    client, site1, dwie_uczelnie, autor_uczelnia1, autor_uczelnia2
):
    def detail(autor):
        return client.get(
            reverse("api_v1:autor-detail", args=[autor.pk]), HTTP_HOST=site1.domain
        )

    assert detail(autor_uczelnia1).status_code == 200
    assert detail(autor_uczelnia2).status_code == 404


@pytest.mark.django_db
def test_autor_jednostka_tylko_z_uczelni(
    client, site1, dwie_uczelnie, autor_uczelnia1, autor_uczelnia2
):
    from bpp.models import Autor_Jednostka

    res = client.get(reverse("api_v1:autor_jednostka-list"), HTTP_HOST=site1.domain)

    assert res.status_code == 200
    moje = set(
        Autor_Jednostka.objects.filter(autor=autor_uczelnia1).values_list(
            "pk", flat=True
        )
    )
    assert _ids(res) == moje


@pytest.mark.django_db
def test_autor_jednostka_etat_w_innej_uczelni_niewidoczny(
    client, site1, dwie_uczelnie, autor_uczelnia1, jednostka_uczelnia2
):
    """Autor z dwoma etatami: na domenie uczelni A nie widać etatu w B."""
    from bpp.models import Autor_Jednostka

    obcy_etat = baker.make(
        Autor_Jednostka, autor=autor_uczelnia1, jednostka=jednostka_uczelnia2
    )

    res = client.get(reverse("api_v1:autor_jednostka-list"), HTTP_HOST=site1.domain)

    assert res.status_code == 200
    assert _ids(res) == set(
        Autor_Jednostka.objects.filter(autor=autor_uczelnia1)
        .exclude(pk=obcy_etat.pk)
        .values_list("pk", flat=True)
    )


@pytest.mark.django_db
def test_jednostki_tylko_z_uczelni(
    client, site1, dwie_uczelnie, jednostka_uczelnia1, jednostka_uczelnia2
):
    res = client.get(reverse("api_v1:jednostka-list"), HTTP_HOST=site1.domain)
    ids = _ids(res)

    assert jednostka_uczelnia1.pk in ids
    assert jednostka_uczelnia2.pk not in ids
    res = client.get(
        reverse("api_v1:jednostka-detail", args=[jednostka_uczelnia2.pk]),
        HTTP_HOST=site1.domain,
    )
    assert res.status_code == 404


@pytest.mark.django_db
def test_uczelnie_tylko_biezaca(client, site1, dwie_uczelnie, uczelnia1, uczelnia2):
    res = client.get(reverse("api_v1:uczelnia-list"), HTTP_HOST=site1.domain)

    assert _ids(res) == {uczelnia1.pk}
    res = client.get(
        reverse("api_v1:uczelnia-detail", args=[uczelnia2.pk]),
        HTTP_HOST=site1.domain,
    )
    assert res.status_code == 404


@pytest.mark.django_db
def test_publikacja_ze_wspolautorem_innej_uczelni_serializuje_sie(
    client,
    site1,
    dwie_uczelnie,
    jednostka_uczelnia1,
    jednostka_uczelnia2,
    autor_uczelnia1,
    autor_uczelnia2,
    typ_odpowiedzialnosci_autor,
):
    praca = baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="WSPOLNA-API", rok=2020
    )
    praca.dodaj_autora(autor_uczelnia1, jednostka_uczelnia1)
    praca.dodaj_autora(autor_uczelnia2, jednostka_uczelnia2)

    res = client.get(
        reverse("api_v1:wydawnictwo_ciagle-detail", args=[praca.pk]),
        HTTP_HOST=site1.domain,
    )
    assert res.status_code == 200

    res = client.get(
        reverse("api_v1:wydawnictwo_ciagle_autor-list"), HTTP_HOST=site1.domain
    )
    assert res.status_code == 200
    linki = [w["autor"] for w in res.json()["results"]]
    assert any(f"/autor/{autor_uczelnia2.pk}/" in link for link in linki)

    # Link do współautora innej uczelni — 404, nie 500.
    res = client.get(
        reverse("api_v1:autor-detail", args=[autor_uczelnia2.pk]),
        HTTP_HOST=site1.domain,
    )
    assert res.status_code == 404
