"""Metadane dla wyszukiwarek: źródła, wydawcy i ich indeksy."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Jezyk, Rodzaj_Zrodla, Wydawca, Zrodlo
from bpp.tests.test_views.seo_pomoc import Seo
from bpp.tests.util import any_zwarte

HOST = "http://testserver"


def _seo(client, sciezka, **kw):
    return Seo(client.get(sciezka, **kw))


def _rodzaj(nazwa, pk=None):
    if pk is None:
        return baker.make(Rodzaj_Zrodla, nazwa=nazwa)
    return Rodzaj_Zrodla.objects.update_or_create(pk=pk, defaults={"nazwa": nazwa})[0]


@pytest.fixture
def pokazuj_puste_zrodla(uczelnia):
    uczelnia.pokazuj_zrodla_bez_prac_w_przegladaniu_danych = True
    uczelnia.save()


@pytest.mark.django_db
def test_czasopismo_metadane(client, uczelnia):
    zrodlo = baker.make(
        Zrodlo,
        nazwa='Acta "Q" & R < S',
        nazwa_alternatywna="Acta QR",
        rodzaj=_rodzaj("periodyk", Rodzaj_Zrodla.PK_PERIODYK),
        issn="1234-5679",
        e_issn="2049-3630",
        wydawca="Wydawnictwo X",
        www="https://acta.example.com/",
        jezyk=baker.make(Jezyk, nazwa="testowy", skrot="tst", kod_bcp47="en-GB"),
    )
    sciezka = zrodlo.get_absolute_url()
    adres = HOST + sciezka

    seo = _seo(client, sciezka + "?utm_source=x")

    assert seo.kanoniczny == seo.meta["og:url"] == adres
    assert seo.tytul.startswith('Acta "Q" & R < S')
    assert seo.meta["description"] == (
        'Acta "Q" & R < S (ISSN 1234-5679, e-ISSN 2049-3630) — źródło '
        "w bibliografii publikacji: Testowa uczelnia."
    )
    assert seo.wezel("Periodical") == {
        "@type": "Periodical",
        "@id": adres + "#zrodlo",
        "name": 'Acta "Q" & R < S',
        "alternateName": "Acta QR",
        "url": adres,
        "issn": ["1234-5679", "2049-3630"],
        "publisher": {"@type": "Organization", "name": "Wydawnictwo X"},
        "sameAs": "https://acta.example.com/",
        "inLanguage": "en-GB",
    }
    assert seo.okruszki == [
        ("TE", HOST + "/"),
        ("Źródła", HOST + reverse("bpp:browse_zrodla")),
        ('Acta "Q" & R < S', adres),
    ]


@pytest.mark.django_db
def test_zrodlo_bez_dodatkowych_danych(client, uczelnia):
    """Puste pola nie trafiają do JSON-LD ani do opisu."""
    zrodlo = baker.make(
        Zrodlo,
        nazwa="Puste Źródło",
        rodzaj=_rodzaj("periodyk", Rodzaj_Zrodla.PK_PERIODYK),
        issn="",
        e_issn="",
        nazwa_alternatywna=None,
        wydawca="",
        www=None,
        jezyk=None,
    )

    seo = _seo(client, zrodlo.get_absolute_url())

    assert set(seo.wezel("Periodical")) == {"@type", "@id", "name", "url"}
    assert "ISSN" not in seo.meta["description"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa,pk,typ",
    [
        ("Czasopismo", None, "Periodical"),
        ("magazyn (dawniej periodyk)", Rodzaj_Zrodla.PK_PERIODYK, "Periodical"),
        ("wydawnictwo", None, "CreativeWorkSeries"),
        (
            "źródło nieindeksowane",
            Rodzaj_Zrodla.PK_NIEINDEKSOWANE,
            "CreativeWorkSeries",
        ),
    ],
)
def test_typ_wg_rodzaju_zrodla(client, uczelnia, nazwa, pk, typ):
    # Wpis startowy o tej samej (unikalnej) nazwie by przeszkadzał.
    if pk is None:
        rodzaj = Rodzaj_Zrodla.objects.get_or_create(nazwa=nazwa)[0]
    else:
        rodzaj = _rodzaj(nazwa, pk)
    zrodlo = baker.make(Zrodlo, nazwa="Zeszyty", rodzaj=rodzaj)

    assert _seo(client, zrodlo.get_absolute_url()).wezel(typ)["name"] == "Zeszyty"


@pytest.mark.django_db
def test_wydawca_metadane_i_alias(client, uczelnia):
    wydawca = baker.make(Wydawca, nazwa='Wyd. "Q" & R < S', alias_dla=None)
    alias = baker.make(Wydawca, nazwa="Wydawca Alias", alias_dla=wydawca)
    sciezka = wydawca.get_absolute_url()
    adres = HOST + sciezka

    # Alias i stary adres po pk przekierowują na stronę wydawcy głównego.
    for stary in (
        reverse("bpp:browse_wydawca", args=(alias.slug,)),
        reverse("bpp:browse_wydawca_pk", args=(wydawca.pk,)),
    ):
        res = client.get(stary)
        assert (res.status_code, res["Location"]) == (301, sciezka)

    seo = _seo(client, sciezka + "?smiec=1")

    assert seo.kanoniczny == adres
    assert seo.tytul.startswith('Wyd. "Q" & R < S')
    assert seo.meta["description"] == (
        'Wyd. "Q" & R < S — wydawca w bibliografii publikacji: Testowa uczelnia.'
    )
    assert seo.wezel("Organization") == {
        "@type": "Organization",
        "@id": adres + "#wydawca",
        "name": 'Wyd. "Q" & R < S',
        "url": adres,
    }
    assert seo.okruszki == [
        ("TE", HOST + "/"),
        ("Wydawcy", HOST + reverse("bpp:browse_wydawcy")),
        ('Wyd. "Q" & R < S', adres),
    ]


@pytest.fixture
def dane_indeksow(pokazuj_puste_zrodla, monkeypatch):
    """Po dwa źródła i dwóch wydawców na „A”, jeden wpis na stronie."""
    from bpp.views.browse import WydawcyView, ZrodlaView

    for widok in (WydawcyView, ZrodlaView):
        monkeypatch.setattr(widok, "paginate_by", 1)
    for nazwa in ("Acta Pierwsza", "Acta Druga"):
        baker.make(Zrodlo, nazwa=nazwa)
        any_zwarte(wydawca=baker.make(Wydawca, nazwa=nazwa, alias_dla=None))


INDEKSY = pytest.mark.parametrize(
    "nazwa_url,tytul,okruszek",
    [
        ("bpp:browse_zrodla", "Indeks źródeł", "Źródła"),
        ("bpp:browse_wydawcy", "Indeks wydawców", "Wydawcy"),
    ],
)


@pytest.mark.django_db
@INDEKSY
def test_indeks_litera_i_strona(
    client, denorms, dane_indeksow, nazwa_url, tytul, okruszek
):
    denorms.flush()
    lista = HOST + reverse(nazwa_url)
    litera = HOST + reverse(nazwa_url + "_literka", args=("A",))

    seo = _seo(client, lista + "?smiec=1")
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
        ("Litera A", litera),
    ]
    opisy.add(seo.meta["description"])

    seo = _seo(client, litera + "?page=1")
    assert seo.kanoniczny == litera
    opisy.add(seo.meta["description"])
    assert len(opisy) == 3
    assert all("Testowa uczelnia" in opis for opis in opisy)


@pytest.mark.django_db
@INDEKSY
def test_indeks_wyszukiwanie_kanoniczny_bez_frazy(
    client, denorms, dane_indeksow, nazwa_url, tytul, okruszek
):
    denorms.flush()
    lista = reverse(nazwa_url)

    seo = _seo(client, lista + "?search=acta&page=2")

    assert seo.kanoniczny == HOST + lista
    assert seo.meta["og:title"] == tytul
