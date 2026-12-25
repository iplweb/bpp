"""Metadane SEO strony głównej uczelni, artykułów i stron ze stopki."""

from datetime import datetime, timedelta

import pytest
from cacheops import invalidate_all
from django.conf import settings
from django.contrib.sites.models import Site
from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils import timezone
from siteblog.models import Article, ArticleTranslation

from bpp.models import Uczelnia
from bpp.tests.test_views.seo_pomoc import Seo
from django_bpp.sitemaps import UczelniaSitemap

HOST = "http://testserver"
ROR = "https://ror.org/016f61126"


@pytest.fixture
def dwie_uczelnie(uczelnia1, uczelnia2, settings):
    """Jeden serwer, dwa hosty: uczelnia1.localhost i uczelnia2.localhost."""
    settings.ALLOWED_HOSTS = ["*"]
    invalidate_all()
    return uczelnia1, uczelnia2


def _strona_uczelni(uczelnia):
    return reverse("bpp:browse_uczelnia", args=(uczelnia.slug,))


def _adres_artykulu(uczelnia, slug="nowosc"):
    return reverse("bpp:browse_artykul", args=(uczelnia.slug, slug))


def _artykul(uczelnia, **kwargs):
    dane = {
        "title": "Nowość",
        "slug": "nowosc",
        "article_body": "<p>Pierwszy akapit.</p><p>Drugi.</p>",
        "status": Article.STATUS.published,
        **kwargs,
    }
    artykul = Article.objects.create(**dane)
    artykul.sites.set([uczelnia.site])
    invalidate_all()
    return artykul


@pytest.mark.django_db
@pytest.mark.parametrize("glowna", [True, False])
def test_strona_glowna(client, uczelnia, glowna):
    """„/” i strona gospodarza hosta to jedna strona: ten sam adres i opis."""
    uczelnia.nazwa = 'Uczelnia "Złota" & <b>Syn</b>'
    uczelnia.nazwa_dopelniacz_field = 'Uczelni "Złotej" & Syna'
    uczelnia.ror_id = ROR
    uczelnia.save()
    invalidate_all()

    adres = "/" if glowna else _strona_uczelni(uczelnia)
    seo = Seo(client.get(adres, {"utm_source": "smiec"}))

    assert seo.kanoniczny == f"{HOST}/"
    assert seo.meta["og:url"] == f"{HOST}/"
    assert seo.tytul.startswith("Uczelnia") and "Złota" in seo.tytul
    assert seo.tytul.endswith("- Bibliografia Publikacji TE")
    assert 'pracowników Uczelni "Złotej" & Syna.' in seo.meta["description"]

    wezel = seo.wezel("CollegeOrUniversity")
    assert wezel["@id"] == f"{HOST}/#uczelnia"
    assert wezel["name"] == 'Uczelnia "Złota" & Syn'
    assert wezel["alternateName"] == "TE"
    assert wezel["url"] == f"{HOST}/"
    assert wezel["identifier"]["value"] == wezel["sameAs"] == ROR
    assert "logo" not in wezel

    strona = seo.wezel("WebSite")
    assert strona["@id"] == f"{HOST}/#strona"
    assert strona["name"] == "Bibliografia Publikacji TE"
    assert strona["inLanguage"] == "pl"
    assert strona["publisher"] == {"@id": wezel["@id"]}
    assert "potentialAction" not in strona


@pytest.mark.django_db
def test_strona_glowna_bez_poprawnego_ror(client, uczelnia):
    """Błędny ROR (wpisany z pominięciem walidacji) nie trafia do węzła."""
    Uczelnia.objects.filter(pk=uczelnia.pk).update(ror_id="https://ror.org/zly")
    invalidate_all()
    wezel = Seo(client.get("/")).wezel("CollegeOrUniversity")
    assert "identifier" not in wezel
    assert "sameAs" not in wezel


@pytest.mark.django_db
def test_logo(client, uczelnia, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    uczelnia.logo_www.save("logo.png", ContentFile(b"x"), save=False)
    Uczelnia.objects.filter(pk=uczelnia.pk).update(logo_www=uczelnia.logo_www.name)
    invalidate_all()

    seo = Seo(client.get("/"))
    adres = f"{HOST}/media/{uczelnia.logo_www.name}"
    assert seo.wezel("CollegeOrUniversity")["logo"] == adres
    assert seo.meta["og:image"] == adres

    # Plik zniknął z dysku: strona pokazuje obrazek zastępczy, więc i tu brak.
    uczelnia.logo_www.storage.delete(uczelnia.logo_www.name)
    seo = Seo(client.get("/", {"bez": "cache"}))
    assert "logo" not in seo.wezel("CollegeOrUniversity")
    assert "og:image" not in seo.meta


@pytest.mark.django_db
def test_wiele_uczelni(client, dwie_uczelnie):
    """Każdy host opisuje swoją uczelnię; cudza ma własny adres i ``@id``."""
    uczelnia1, uczelnia2 = dwie_uczelnie
    for uczelnia, host in [
        (uczelnia1, "uczelnia1.localhost"),
        (uczelnia2, "uczelnia2.localhost"),
    ]:
        seo = Seo(client.get("/", HTTP_HOST=host))
        assert seo.kanoniczny == f"http://{host}/"
        wezel = seo.wezel("CollegeOrUniversity")
        assert wezel["name"] == uczelnia.nazwa
        assert wezel["@id"] == f"http://{host}/#uczelnia"

    adres = _strona_uczelni(uczelnia2)
    seo = Seo(client.get(adres, HTTP_HOST="uczelnia1.localhost"))
    assert seo.kanoniczny == f"http://uczelnia1.localhost{adres}"
    wezel = seo.wezel("CollegeOrUniversity")
    assert wezel["name"] == uczelnia2.nazwa
    assert wezel["@id"] == f"{seo.kanoniczny}#uczelnia"
    assert [w["@type"] for w in seo.wezly] == ["CollegeOrUniversity"]


@pytest.mark.django_db
def test_artykul(client, uczelnia):
    # Zapisany przed datą publikacji (zaplanowany) — data zmiany nie może
    # być wcześniejsza niż data publikacji.
    artykul = _artykul(
        uczelnia,
        title='Tytuł "A" & B </script>',
        article_body='<p>Treść "x" &amp; y.</p><!-- tutaj --><p>Reszta 1 &lt; 2.</p>',
        published_on=timezone.make_aware(datetime(2024, 3, 1, 12)),
    )
    Article.objects.filter(pk=artykul.pk).update(
        modified=timezone.make_aware(datetime(2024, 2, 1, 12))
    )
    invalidate_all()

    adres = _adres_artykulu(uczelnia)
    res = client.get(adres, {"smiec": "1"})
    seo = Seo(res)
    assert seo.kanoniczny == HOST + adres
    assert seo.tytul.startswith('Tytuł "A" & B')
    assert seo.meta["og:type"] == "article"
    assert seo.meta["description"] == 'Treść "x" & y. Reszta 1 < 2.'
    assert "robots" not in seo.meta

    wezel = seo.wezel("NewsArticle")
    assert wezel["headline"] == seo.meta["og:title"]
    assert wezel["headline"].startswith('Tytuł "A" & B')
    assert wezel["description"] == seo.meta["description"]
    assert wezel["datePublished"] == "2024-03-01T12:00:00+01:00"
    assert wezel["dateModified"] == wezel["datePublished"]
    assert wezel["inLanguage"] == "pl"
    assert wezel["mainEntityOfPage"] == seo.kanoniczny
    assert wezel["publisher"] == wezel["author"]
    assert wezel["publisher"]["@id"] == f"{HOST}/#uczelnia"
    assert seo.okruszki == [
        ("TE", f"{HOST}/"),
        (wezel["headline"], seo.kanoniczny),
    ]


@pytest.mark.django_db
def test_artykul_bez_tresci_ma_opis_z_tytulu(client, uczelnia):
    _artykul(uczelnia, article_body="<p></p>")
    seo = Seo(client.get(_adres_artykulu(uczelnia)))
    assert seo.meta["description"] == "Nowość"


@pytest.mark.django_db
def test_artykul_innej_uczelni(client, dwie_uczelnie):
    uczelnia1, uczelnia2 = dwie_uczelnie
    _artykul(uczelnia2)
    adres = _adres_artykulu(uczelnia2)
    host = "http://uczelnia1.localhost"
    seo = Seo(client.get(adres, HTTP_HOST="uczelnia1.localhost"))
    strona_uczelni = host + _strona_uczelni(uczelnia2)
    assert seo.kanoniczny == host + adres
    assert seo.okruszki == [
        (uczelnia1.skrot, f"{host}/"),
        (uczelnia2.nazwa, strona_uczelni),
        ("Nowość", host + adres),
    ]
    wydawca = seo.wezel("NewsArticle")["publisher"]
    assert wydawca["name"] == uczelnia2.nazwa
    assert wydawca["@id"] == f"{strona_uczelni}#uczelnia"


@pytest.mark.django_db
def test_artykul_jezyk_faktycznej_tresci(client, uczelnia):
    """Metadane idą za pokazywaną treścią, nie za językiem interfejsu."""
    artykul = _artykul(uczelnia)
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"

    seo = Seo(client.get(_adres_artykulu(uczelnia)))
    assert seo.wezel("NewsArticle")["inLanguage"] == "pl"
    assert seo.tytul.startswith("Nowość")

    ArticleTranslation.objects.create(
        article=artykul,
        language="en",
        title="News",
        slug="news",
        article_body="Body",
    )
    invalidate_all()
    seo = Seo(client.get(_adres_artykulu(uczelnia, "news")))
    wezel = seo.wezel("NewsArticle")
    assert (wezel["inLanguage"], wezel["headline"]) == ("en", "News")
    assert seo.meta["description"] == "Body"
    assert seo.kanoniczny == HOST + _adres_artykulu(uczelnia, "news")


@pytest.mark.django_db
@pytest.mark.parametrize("szkic", [True, False])
def test_podglad_redaktora(client, admin_client, uczelnia, szkic):
    """Szkic i artykuł z przyszłą datą: noindex, bez metadanych strony."""
    if szkic:
        _artykul(uczelnia, status=Article.STATUS.draft)
    else:
        _artykul(uczelnia, published_on=timezone.now() + timedelta(days=3))
    adres = _adres_artykulu(uczelnia)

    seo = Seo(admin_client.get(adres))
    assert seo.meta["robots"] == "noindex"
    assert seo.tytul.startswith("Nowość")
    assert seo.wezly == []
    assert seo.kanoniczny is None
    assert client.get(adres).status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa_url,tytul,fragment_opisu",
    [
        (
            "bpp:browse_deklaracja_dostepnosci",
            "Deklaracja dostępności",
            "pracowników Testowej uczelni.",
        ),
        ("bpp:browse_ulatwienia_dostepu", "Ułatwienia dostępu", "nawigację"),
        ("licencje", "Licencje", "Licencja systemu BPP"),
    ],
)
def test_strony_ze_stopki(client, uczelnia, nazwa_url, tytul, fragment_opisu):
    uczelnia.nazwa_dopelniacz_field = "Testowej uczelni"
    uczelnia.save()
    invalidate_all()

    adres = reverse(nazwa_url)
    seo = Seo(client.get(adres, {"smiec": "1"}))
    assert seo.tytul == f"{tytul} - Bibliografia Publikacji TE"
    assert fragment_opisu in seo.meta["description"]
    assert seo.kanoniczny == HOST + adres
    assert seo.okruszki == [("TE", f"{HOST}/"), (tytul, HOST + adres)]
    assert [w["@type"] for w in seo.wezly] == ["BreadcrumbList"]


@pytest.mark.django_db
def test_sitemapa_podaje_adresy_kanoniczne(client, dwie_uczelnie):
    """Mapa powstaje dla domeny z ``SITE_ID`` (tu: uczelnia1)."""
    _, uczelnia2 = dwie_uczelnie
    Site.objects.clear_cache()
    adresy = [u["location"] for u in UczelniaSitemap().get_urls()]
    assert sorted(adresy) == sorted(
        [
            "https://uczelnia1.localhost/",
            "https://uczelnia1.localhost" + _strona_uczelni(uczelnia2),
        ]
    )
    for adres in adresy:
        sciezka = adres.removeprefix("https://uczelnia1.localhost")
        seo = Seo(client.get(sciezka, HTTP_HOST="uczelnia1.localhost"))
        assert seo.kanoniczny == f"http://uczelnia1.localhost{sciezka}"
