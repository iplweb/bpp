"""Metadane dla wyszukiwarek: strona jednostki oraz indeksy jednostek
i wydziałów."""

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Jednostka
from bpp.tests.test_views.seo_pomoc import Seo

HOST = "http://testserver"
ROR = "https://ror.org/016f61126"


def _seo(client, sciezka, **kw):
    return Seo(client.get(sciezka, **kw))


def _jednostka(uczelnia, nazwa, **kw):
    kw.setdefault("skrot", nazwa)
    return Jednostka.objects.create(uczelnia=uczelnia, nazwa=nazwa, **kw)


@pytest.fixture
def redaktor_client(client, django_user_model):
    user = django_user_model.objects.create_user(username="red-seo")
    user.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    client.force_login(user)
    return client


@pytest.mark.django_db
def test_jednostka_metadane(client, uczelnia):
    uczelnia.uzywaj_wydzialow = True
    uczelnia.save()
    wydzial = _jednostka(uczelnia, "Wydział Lekarski", skrot="WL")
    katedra = _jednostka(uczelnia, "Katedra Chemii", skrot="KCh", parent=wydzial)
    zaklad = _jednostka(
        uczelnia,
        'Zakład "Q" & R < S',
        skrot="ZQ",
        parent=katedra,
        ror_id=ROR,
        telefon="81 123 45 67",
        email="zaklad@example.com",
        www="https://zaklad.example.com/",
    )
    sciezka = zaklad.get_absolute_url()

    seo = _seo(client, sciezka + "?utm_source=x&page=7")

    adres = HOST + sciezka
    assert seo.kanoniczny == seo.meta["og:url"] == adres
    assert seo.tytul.startswith('Zakład "Q" & R < S')
    assert seo.meta["og:title"] == 'Zakład "Q" & R < S (WL)'
    assert seo.meta["description"] == (
        'Zakład "Q" & R < S — Testowa uczelnia. Pracownicy i publikacje naukowe.'
    )
    assert "robots" not in seo.meta
    adres_katedry = HOST + katedra.get_absolute_url()
    assert seo.wezel("Organization") == {
        "@type": "Organization",
        "@id": adres + "#jednostka",
        "name": 'Zakład "Q" & R < S',
        "alternateName": "ZQ",
        "url": adres,
        # E-maila i WWW strona nie pokazuje, więc nie ma ich też tutaj.
        "telephone": "81 123 45 67",
        "identifier": {"@type": "PropertyValue", "propertyID": "ROR", "value": ROR},
        "sameAs": ROR,
        "parentOrganization": {
            "@type": "Organization",
            "@id": adres_katedry + "#jednostka",
            "name": "Katedra Chemii",
            "url": adres_katedry,
            "parentOrganization": {
                "@type": "CollegeOrUniversity",
                "@id": HOST + "/#uczelnia",
                "name": "Testowa uczelnia",
                "url": HOST + "/",
            },
        },
    }
    assert seo.okruszki == [
        ("TE", HOST + "/"),
        ("Wydział Lekarski", HOST + wydzial.get_absolute_url()),
        ('Zakład "Q" & R < S (WL)', adres),
    ]


@pytest.mark.django_db
def test_wydzial_nalezy_wprost_do_uczelni(client, uczelnia):
    wydzial = _jednostka(uczelnia, "Wydział Lekarski")

    seo = _seo(client, wydzial.get_absolute_url())

    nadrzedna = seo.wezel("Organization")["parentOrganization"]
    assert nadrzedna["@type"] == "CollegeOrUniversity"
    assert [nazwa for nazwa, _ in seo.okruszki] == ["TE", "Wydział Lekarski"]


@pytest.mark.django_db
@pytest.mark.parametrize("pokazuj", [True, False])
def test_opis_jednostki_tylko_gdy_pokazywany(client, uczelnia, pokazuj):
    j = _jednostka(
        uczelnia,
        "Zakład Opisany",
        opis="<p>Badamy <b>białka</b></p><p>i&nbsp;kwasy.</p>",
        pokazuj_opis=pokazuj,
    )

    opis = _seo(client, j.get_absolute_url()).meta["description"]

    if pokazuj:
        assert opis == "Badamy białka i kwasy."
    else:
        assert "Badamy" not in opis
        assert opis.startswith("Zakład Opisany — Testowa uczelnia.")


@pytest.mark.django_db
@pytest.mark.parametrize("jako_redaktor", [False, True])
def test_ukryta_nadrzedna_nie_wycieka(request, client, uczelnia, jako_redaktor):
    """Także redaktor dostaje metadane takie jak anonim."""
    if jako_redaktor:
        request.getfixturevalue("redaktor_client")
    uczelnia.uzywaj_wydzialow = True
    uczelnia.save()
    ukryta = _jednostka(uczelnia, "Wydział Tajny", skrot="WTAJNY", widoczna=False)
    j = _jednostka(uczelnia, "Zakład Jawny", parent=ukryta)

    seo = _seo(client, j.get_absolute_url())

    wezel = seo.wezel("Organization")
    assert wezel["parentOrganization"]["@type"] == "CollegeOrUniversity"
    calosc = str([seo.wezly, seo.meta])
    assert "Tajny" not in calosc
    assert "WTAJNY" not in calosc


@pytest.mark.django_db
def test_ukryta_jednostka_noindex_bez_jsonld(redaktor_client, uczelnia):
    j = _jednostka(uczelnia, "Zakład Ukryty", widoczna=False)

    seo = _seo(redaktor_client, j.get_absolute_url())

    assert seo.meta["robots"] == "noindex"
    assert seo.wezly == []


@pytest.mark.django_db
def test_obca_jednostka_bez_naszej_uczelni(client, uczelnia):
    obca = _jednostka(uczelnia, "Obca jednostka", skupia_pracownikow=False)
    uczelnia.obca_jednostka = obca
    uczelnia.save()

    seo = _seo(client, obca.get_absolute_url())

    assert "parentOrganization" not in seo.wezel("Organization")
    assert "Testowa uczelnia" not in seo.meta["description"]


@pytest.mark.django_db
def test_host_bez_uczelni_nie_przypisuje_uczelni(
    client, jednostka_uczelnia1, uczelnia2, settings
):
    """Host nieprzypisany do żadnej z dwóch uczelni pokazuje jednostkę, ale
    bez zgadywania uczelni."""
    settings.ALLOWED_HOSTS = ["*"]
    baker.make("sites.Site", domain="nieznany.localhost")

    seo = _seo(
        client,
        jednostka_uczelnia1.get_absolute_url(),
        HTTP_HOST="nieznany.localhost",
    )

    nadrzedna = seo.wezel("Organization")["parentOrganization"]
    assert nadrzedna["name"] == "Wydział Pierwszy U1"
    assert "parentOrganization" not in nadrzedna


@pytest.mark.django_db
def test_kazdy_host_ma_wlasny_kanoniczny(
    client, site1, site2, jednostka_uczelnia1, jednostka_uczelnia2, settings
):
    settings.ALLOWED_HOSTS = ["*"]
    for site, nazwa in ((site1, "Uczelnia Pierwsza"), (site2, "Uczelnia Druga")):
        seo = _seo(client, reverse("bpp:browse_jednostki"), HTTP_HOST=site.domain)
        assert seo.kanoniczny == f"http://{site.domain}/bpp/jednostki/"
        assert nazwa in seo.meta["description"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa_url,tytul,okruszek",
    [
        ("bpp:browse_jednostki", "Indeks jednostek", "jednostki"),
        ("bpp:browse_wydzialy", "Indeks wydziałów", "wydziały"),
    ],
)
def test_indeks_litera_i_strona(client, uczelnia, nazwa_url, tytul, okruszek):
    uczelnia.ilosc_jednostek_na_strone = 1
    uczelnia.save()
    _jednostka(uczelnia, "Anatomia")
    _jednostka(uczelnia, "Alergologia")
    lista = HOST + reverse(nazwa_url)
    litera = HOST + reverse(nazwa_url + "_literka", args=("A",))

    seo = _seo(client, lista)
    assert seo.kanoniczny == lista
    assert seo.meta["og:title"] == tytul
    assert seo.okruszki == [("TE", HOST + "/"), (okruszek, lista)]
    opisy = {seo.meta["description"]}

    seo = _seo(client, litera + "?page=2&smiec=1&literka=A")
    assert seo.kanoniczny == litera + "?page=2"
    assert seo.tytul.startswith(tytul + " - litera A - strona 2")
    wezel = seo.wezel("CollectionPage")
    assert wezel["url"] == seo.kanoniczny
    assert wezel["name"] == tytul + " - litera A - strona 2"
    assert seo.okruszki == [
        ("TE", HOST + "/"),
        (okruszek, lista),
        ("litera A", litera),
    ]
    opisy.add(seo.meta["description"])

    seo = _seo(client, litera + "?page=1")
    assert seo.kanoniczny == litera
    opisy.add(seo.meta["description"])
    assert len(opisy) == 3
    assert all("Testowa uczelnia" in opis for opis in opisy)


@pytest.mark.django_db
def test_indeks_wyszukiwanie_kanoniczny_bez_frazy(client, uczelnia):
    uczelnia.ilosc_jednostek_na_strone = 1
    uczelnia.save()
    _jednostka(uczelnia, "Zakład Pierwszy")
    _jednostka(uczelnia, "Zakład Drugi")
    lista = reverse("bpp:browse_jednostki")

    seo = _seo(client, lista + "?search=zakład&page=2")

    assert seo.kanoniczny == HOST + lista
    assert seo.meta["og:title"] == "Indeks jednostek"
