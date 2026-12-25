"""Metadane SEO strony autora i indeksu autorów (``bpp.seo``)."""

import json
from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Autor_Jednostka, Tytul
from bpp.models.autor import Funkcja_Autora, Plec
from bpp.models.identyfikator_autora import KLUCZ_ORCID, Typ_Identyfikatora_Autora
from bpp.profil_autora import KLUCZ_AFILIACJA, KLUCZ_WIZYTOWKA
from bpp.tests.test_views.seo_pomoc import Seo

HOST = "http://testserver"
ORCID = "0000-0002-1825-0097"


def _autor(jednostka=None, funkcja=None, **kw):
    kw = {"nazwisko": "Kowalska", "imiona": "Zofia", **kw}
    autor = baker.make(Autor, **kw)
    if jednostka is not None:
        Autor_Jednostka.objects.create(
            autor=autor, jednostka=jednostka, funkcja=funkcja
        )
        Autor.objects.filter(pk=autor.pk).update(
            aktualna_jednostka=jednostka, aktualna_funkcja=funkcja
        )
        autor.refresh_from_db()
    return autor


def _seo(client, url, **kw):
    return Seo(client.get(url, **kw))


def _osoba(seo):
    return seo.wezel("ProfilePage")["mainEntity"]


@pytest.fixture
def profesor(uczelnia, jednostka):
    tytul = Tytul.objects.get_or_create(
        skrot="prof. test.", defaults={"nazwa": "profesor testowy"}
    )[0]
    funkcja = baker.make(
        Funkcja_Autora, nazwa="szef testów", skrot="sz.t.", pokazuj_za_nazwiskiem=True
    )
    return _autor(
        jednostka,
        funkcja,
        tytul=tytul,
        orcid=ORCID,
        zdjecie="autor_zdjecia/zofia.webp",
    )


@pytest.mark.django_db
def test_strona_autora_pelne_dane(client, uczelnia, jednostka, profesor):
    seo = _seo(client, profesor.get_absolute_url())
    adres = HOST + profesor.get_absolute_url()

    assert seo.tytul.startswith("Kowalska Zofia, prof. test. - ")
    assert seo.kanoniczny == adres
    assert seo.meta["description"] == (
        f"Zofia Kowalska, {jednostka.nazwa}, {uczelnia.nazwa}: "
        "publikacje naukowe w bibliografii uczelni."
    )
    assert seo.meta["og:type"] == "profile"
    assert seo.meta["og:url"] == adres
    assert seo.meta["og:title"] == "Kowalska Zofia, prof. test."
    assert seo.meta["og:description"] == seo.meta["description"]
    assert seo.meta["og:image"].startswith(HOST)
    assert seo.meta["og:image"].endswith("autor_zdjecia/zofia.webp")
    assert "robots" not in seo.meta

    assert seo.wezel("ProfilePage")["url"] == adres
    adres_jednostki = HOST + reverse("bpp:browse_jednostka", args=(jednostka.slug,))
    assert _osoba(seo) == {
        "@type": "Person",
        "@id": f"{adres}#osoba",
        "name": "Zofia Kowalska",
        "givenName": "Zofia",
        "familyName": "Kowalska",
        "honorificPrefix": "prof. test.",
        "jobTitle": "szef testów",
        "url": adres,
        "image": seo.meta["og:image"],
        "affiliation": [
            {
                "@type": "Organization",
                "@id": f"{adres_jednostki}#jednostka",
                "name": jednostka.nazwa,
                "url": adres_jednostki,
            },
            {
                "@type": "CollegeOrUniversity",
                "@id": f"{HOST}/#uczelnia",
                "name": uczelnia.nazwa,
                "url": f"{HOST}/",
            },
        ],
        "identifier": {
            "@type": "PropertyValue",
            "propertyID": "ORCID",
            "value": ORCID,
            "url": f"https://orcid.org/{ORCID}",
        },
        "sameAs": [f"https://orcid.org/{ORCID}"],
    }
    assert seo.okruszki[1:] == [
        ("Autorzy", HOST + reverse("bpp:browse_autorzy")),
        ("Kowalska Zofia, prof. test.", adres),
    ]


@pytest.mark.django_db
def test_strona_autora_bez_danych_dodatkowych(client, uczelnia):
    """Bez jednostki, tytułu, ORCID-u i zdjęcia: opis ma sens, a pustych
    pól nie ma. Uczelnia nie jest podana jako miejsce afiliacji."""
    autor = _autor()
    seo = _seo(client, autor.get_absolute_url())

    assert seo.meta["description"] == (
        f"Zofia Kowalska: publikacje naukowe w bibliografii uczelni: {uczelnia.nazwa}."
    )
    assert "og:image" not in seo.meta
    assert set(_osoba(seo)) == {
        "@type",
        "@id",
        "name",
        "givenName",
        "familyName",
        "url",
    }


@pytest.mark.django_db
def test_kanoniczny_ze_slugiem_bez_parametrow(client, uczelnia):
    autor = _autor()
    adres = HOST + autor.get_absolute_url()
    po_pk = reverse("bpp:browse_autor", args=(autor.pk,))

    assert po_pk != autor.get_absolute_url()
    assert _seo(client, po_pk).kanoniczny == adres
    smieci = _seo(client, autor.get_absolute_url() + "?utm_source=x&page=3")
    assert smieci.kanoniczny == adres
    assert "utm_source" not in json.dumps([smieci.meta, smieci.wezly])


@pytest.mark.django_db
def test_nazwisko_ze_znakami_specjalnymi(client, uczelnia):
    autor = _autor(nazwisko='O"Neil & Syn < Co</script>', imiona="Jan")
    res = client.get(autor.get_absolute_url())
    seo = Seo(res)

    assert _osoba(seo)["familyName"] == 'O"Neil & Syn < Co'
    assert seo.meta["og:title"] == 'O"Neil & Syn < Co Jan'
    assert seo.meta["description"].startswith('Jan O"Neil & Syn < Co')
    # ``<title>`` jest taki jak nagłówek strony: tekst zescapowany, nie usunięty.
    assert seo.tytul.startswith('O"Neil & Syn < Co</script> Jan - ')


@pytest.mark.django_db
@pytest.mark.parametrize("pokazuj", [True, False])
def test_dane_osobowe_nie_trafiaja_do_metadanych(client, uczelnia, jednostka, pokazuj):
    """Także te, które strona pokazuje w treści (poprzednie nazwiska).

    Wyjątek: ``<title>`` powtarza nagłówek strony, więc ma poprzednie nazwisko,
    gdy autor je pokazuje — żeby dało się po nim znaleźć stronę."""
    autor = _autor(
        jednostka,
        poprzednie_nazwiska="Panieńska",
        pokazuj_poprzednie_nazwiska=pokazuj,
        email="zofia@example.com",
        telefon="815556677",
        urodzony=date(1961, 2, 3),
        zmarl=date(2021, 4, 5),
        plec=baker.make(Plec, nazwa="płećtestowa", skrot="pt"),
        system_kadrowy_id=987123,
    )
    res = client.get(autor.get_absolute_url())
    # Kontrola testu: treść strony pokazuje poprzednie nazwisko wg flagi.
    assert ("Panieńska" in res.content.decode()) is pokazuj

    seo = Seo(res)
    assert ("Panieńska" in seo.tytul) is pokazuj
    metadane = json.dumps([seo.meta, seo.wezly], ensure_ascii=False)
    for wartosc in (
        "Panieńska",
        "zofia@example.com",
        "815556677",
        "1961",
        "2021",
        "płećtestowa",
        "987123",
    ):
        assert wartosc not in metadane
    assert seo.okruszki[-1][0] == "Kowalska Zofia"


@pytest.mark.django_db
def test_funkcja_niepokazywana_na_stronie_nie_jest_w_jsonld(client, profesor):
    Funkcja_Autora.objects.update(pokazuj_za_nazwiskiem=False)
    assert "jobTitle" not in _osoba(_seo(client, profesor.get_absolute_url()))


@pytest.mark.django_db
def test_orcid_schowany_przez_uczelnie(client, uczelnia, profesor):
    typ = Typ_Identyfikatora_Autora.objects.get(klucz_systemowy=KLUCZ_ORCID)
    uczelnia.kolejnosc_identyfikatorow_autora = [{"pk": typ.pk, "widoczny": False}]
    uczelnia.save()

    osoba = _osoba(_seo(client, profesor.get_absolute_url()))
    assert "identifier" not in osoba
    assert "sameAs" not in osoba


@pytest.mark.django_db
def test_wylaczone_sekcje_profilu(client, uczelnia, jednostka, profesor):
    """Sekcja wyłączona w układzie uczelni nie zostawia danych w metadanych."""
    uczelnia.uklad_profilu_autora = [
        {"klucz": klucz, "widoczna": False}
        for klucz in (KLUCZ_AFILIACJA, KLUCZ_WIZYTOWKA)
    ]
    uczelnia.save()

    seo = _seo(client, profesor.get_absolute_url())
    assert not {"affiliation", "identifier", "sameAs", "image"} & set(_osoba(seo))
    assert "og:image" not in seo.meta
    assert jednostka.nazwa not in seo.meta["description"]


@pytest.mark.django_db
def test_jednostka_obca_nie_jest_afiliacja(
    client, uczelnia_z_obca_jednostka, obca_jednostka, jednostka
):
    """Były pracownik: aktualna jednostka to jednostka obca — strona jej nie
    pokazuje, a uczelnia nie jest już jego miejscem pracy."""
    autor = _autor(jednostka)
    Autor.objects.filter(pk=autor.pk).update(aktualna_jednostka=obca_jednostka)

    seo = _seo(client, autor.get_absolute_url())
    assert "affiliation" not in _osoba(seo)
    assert obca_jednostka.nazwa not in seo.meta["description"]


@pytest.mark.django_db
def test_jednostka_innej_uczelni(client, jednostka, jednostka_uczelnia2):
    """Instalacja wielouczelniana: jednostka innej uczelni nie robi z autora
    pracownika uczelni z bieżącego hosta."""
    autor = _autor(jednostka)
    Autor.objects.filter(pk=autor.pk).update(aktualna_jednostka=jednostka_uczelnia2)

    seo = _seo(client, autor.get_absolute_url())
    afiliacje = _osoba(seo)["affiliation"]
    assert [a["name"] for a in afiliacje] == [jednostka_uczelnia2.nazwa]


@pytest.mark.django_db
def test_strona_schowana_dla_redakcji(client, admin_client, profesor):
    Autor.objects.filter(pk=profesor.pk).update(
        pokazuj_w_wyszukiwaniu=False,
        pokazuj_w_indeksie=False,
        pokazuj_strone_autora=False,
    )
    assert client.get(profesor.get_absolute_url()).status_code == 404

    seo = _seo(admin_client, profesor.get_absolute_url())
    assert seo.meta["robots"] == "noindex"
    assert seo.wezly == []
    assert "og:image" not in seo.meta


@pytest.mark.django_db
def test_podglad_wlasnego_profilu(client, normal_django_user, profesor):
    normal_django_user.autor = profesor
    normal_django_user.save()
    client.force_login(normal_django_user)

    seo = _seo(client, reverse("bpp:profil-podglad"))
    assert seo.meta["robots"] == "noindex"
    assert seo.wezly == []


@pytest.mark.django_db
def test_autor_spoza_uczelni(client, uczelnia_z_obca_jednostka, obca_jednostka):
    autor = _autor(obca_jednostka, orcid=ORCID, poprzednie_nazwiska="Panieńska")
    seo = _seo(client, reverse("bpp:browse_autor", args=(autor.pk,)))
    assert "Panieńska" not in json.dumps(seo.meta, ensure_ascii=False)

    assert seo.meta["robots"] == "noindex"
    assert seo.wezly == []
    assert seo.tytul.startswith("Kowalska Zofia (Panieńska) (autor spoza uczelni) - ")
    assert seo.meta["description"] == (
        "Zofia Kowalska: prace napisane z autorami uczelni: "
        f"{uczelnia_z_obca_jednostka.nazwa}."
    )
    assert seo.kanoniczny == HOST + autor.get_absolute_url()


@pytest.mark.django_db
def test_metadane_autora_bez_dodatkowych_zapytan(client, profesor, monkeypatch):
    from bpp.views.browse.autor import AutorView

    url = profesor.get_absolute_url()
    client.get(url)  # rozgrzanie cache'y procesu

    def ile():
        from django.core.cache import cache

        cache.clear()
        with CaptureQueriesContext(connection) as ctx:
            assert client.get(url).status_code == 200
        return len(ctx)

    z_seo = ile()
    monkeypatch.setattr(AutorView, "_seo", lambda *a, **kw: None)
    assert z_seo == ile()


# --- Indeks autorów ---------------------------------------------------------


@pytest.fixture
def indeks(uczelnia, monkeypatch):
    from bpp.views.browse import AutorzyView

    monkeypatch.setattr(AutorzyView, "paginate_by", 2)
    uczelnia.pokazuj_autorow_bez_prac_w_przegladaniu_danych = True
    uczelnia.save()
    for i in range(5):
        _autor(nazwisko=f"Kowalska{i}")
    return reverse("bpp:browse_autorzy")


@pytest.mark.django_db
def test_indeks_pierwsza_strona(client, uczelnia, indeks):
    seo = _seo(client, indeks)

    assert seo.tytul.startswith("Indeks autorów - ")
    assert "strona" not in seo.tytul
    assert seo.kanoniczny == HOST + indeks
    assert seo.meta["description"] == (
        f"Indeks autorów. Autorzy publikacji naukowych: {uczelnia.nazwa}."
    )
    wezel = seo.wezel("CollectionPage")
    assert wezel["url"] == HOST + indeks
    assert wezel["name"] == "Indeks autorów"
    assert seo.okruszki[1:] == [("Autorzy", HOST + indeks)]


@pytest.mark.django_db
def test_indeks_z_litera_i_numerem_strony(client, indeks):
    """``&literka=`` dokładają linki stronicowania; widok go nie czyta."""
    adres = HOST + reverse("bpp:browse_autorzy_literka", args=("K",))
    seo = _seo(client, adres + "?page=2&literka=K&utm_source=x")

    assert seo.tytul.startswith("Indeks autorów - litera K - strona 2 - ")
    assert seo.meta["description"].startswith("Indeks autorów - litera K - strona 2.")
    assert seo.kanoniczny == adres + "?page=2"
    assert seo.wezel("CollectionPage")["url"] == adres + "?page=2"
    assert seo.okruszki[1:] == [("Autorzy", HOST + indeks), ("litera K", adres)]


@pytest.mark.django_db
def test_indeks_podstrony_maja_rozne_opisy(client, uczelnia, indeks):
    """Także przy nazwie uczelni, na której kończy się limit długości opisu."""
    uczelnia.nazwa = "Bardzo długa nazwa uczelni " * 10
    uczelnia.save()
    litera = reverse("bpp:browse_autorzy_literka", args=("K",))
    adresy = [indeks, indeks + "?page=2", litera, litera + "?page=2"]

    strony = [_seo(client, a) for a in adresy]
    assert len({s.meta["description"] for s in strony}) == len(adresy)
    assert len({s.tytul for s in strony}) == len(adresy)
    assert [s.kanoniczny for s in strony] == [HOST + a for a in adresy]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "parametry,koncowka",
    [("?page=1", ""), ("?page=last", "?page=3"), ("?page=2&search=", "?page=2")],
)
def test_indeks_postaci_numeru_strony(client, indeks, parametry, koncowka):
    assert _seo(client, indeks + parametry).kanoniczny == HOST + indeks + koncowka


@pytest.mark.django_db
def test_indeks_wyszukiwanie_wskazuje_liste(client, indeks):
    seo = _seo(client, indeks + "?search=Zofia&page=2")

    assert seo.kanoniczny == HOST + indeks
    metadane = json.dumps([seo.tytul, seo.meta, seo.wezly], ensure_ascii=False)
    assert "Zofia" not in metadane
    assert "strona 2" not in metadane


@pytest.mark.django_db
def test_indeks_adresy_z_hosta_zadania(client, uczelnia, uczelnia2, site2, settings):
    """Wspólny cache stron nie miesza metadanych uczelni między hostami."""
    settings.ALLOWED_HOSTS = ["*"]
    url = reverse("bpp:browse_autorzy")
    pierwsza = _seo(client, url)
    druga = _seo(client, url, headers={"host": site2.domain})

    assert pierwsza.kanoniczny == HOST + url
    assert druga.kanoniczny == f"http://{site2.domain}{url}"
    assert uczelnia2.nazwa in druga.meta["description"]
    assert uczelnia.nazwa not in druga.meta["description"]
