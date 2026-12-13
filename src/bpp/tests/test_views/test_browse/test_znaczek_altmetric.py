"""Znaczek Altmetric na publicznej stronie rekordu (``Uczelnia.pokazuj_altmetric``).

Sprawdzamy: domyślnie brak znaczka i skryptu, po włączeniu znaczek z DOI
(albo PubMed ID), brak przy rekordzie bez identyfikatorów, domeny Altmetric
w CSP tylko na stronach ze znaczkiem — także przy odpowiedzi z cache'a.
"""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.db import transaction
from django.urls import reverse
from model_bakery import baker

from bpp.models import Uczelnia, Wydawnictwo_Ciagle
from django_bpp.csp import NAGLOWEK_DODATKOW, NAGLOWEK_REPORT_ONLY

EMBED_JS = "https://d1bxh8uas1mnw7.cloudfront.net/assets/embed.js"
DOI = "10.1000/xyz-123"


@pytest.fixture(autouse=True)
def _csp_report_only(settings):
    settings.BPP_CSP_ENABLED = True
    settings.BPP_CSP_REPORT_ONLY = True
    settings.BPP_CSP_POLICY = ""
    settings.BPP_CSP_REPORT_URI = ""


def _zrodla(polityka, dyrektywa):
    """Zbiór źródeł jednej dyrektywy CSP.

    Porównujemy całe tokeny, nie fragment tekstu — sprawdzanie adresu jako
    podciągu CodeQL bierze za dziurawą sanityzację URL-a.
    """
    for wpis in polityka.split(";"):
        czesci = wpis.split()
        if czesci and czesci[0] == dyrektywa:
            return set(czesci[1:])
    return set()


def _pobierz(client, praca):
    ct = ContentType.objects.get_for_model(praca)
    res = client.get(reverse("bpp:browse_praca", args=(ct.pk, praca.pk)), follow=True)
    assert res.status_code == 200
    return res


def _uczelnia(**kwargs):
    return baker.make(Uczelnia, **kwargs)


@pytest.mark.django_db
def test_altmetric_domyslnie_wylaczony(client):
    uczelnia = _uczelnia()
    assert uczelnia.pokazuj_altmetric is False
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)

    res = _pobierz(client, praca)

    tresc = res.content.decode()
    assert "altmetric-embed" not in tresc
    assert EMBED_JS not in tresc
    assert "altmetric.com" not in res[NAGLOWEK_REPORT_ONLY]
    assert "cloudfront" not in res[NAGLOWEK_REPORT_ONLY]
    assert NAGLOWEK_DODATKOW not in res


@pytest.mark.django_db
def test_altmetric_wlaczony_z_doi(client):
    _uczelnia(pokazuj_altmetric=True, altmetric_typ_znaczka="medium-donut")
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI, pubmed_id=12345)

    res = _pobierz(client, praca)

    tresc = res.content.decode()
    assert 'class="altmetric-embed"' in tresc
    assert f'data-doi="{DOI}"' in tresc
    # Przy DOI nie podajemy PubMed ID — Altmetric szuka po jednym.
    assert "data-pmid" not in tresc
    assert 'data-badge-type="medium-donut"' in tresc
    assert 'data-hide-no-mentions="true"' in tresc
    assert tresc.count(EMBED_JS) == 1

    polityka = res[NAGLOWEK_REPORT_ONLY]
    assert {
        "https://d1bxh8uas1mnw7.cloudfront.net",
        "https://embed.altmetric.com",
        "https://api.altmetric.com",
    } <= _zrodla(polityka, "script-src")
    assert {"https://embed.altmetric.com"} <= _zrodla(polityka, "style-src")
    # Nagłówek wewnętrzny nie wycieka do przeglądarki.
    assert NAGLOWEK_DODATKOW not in res


@pytest.mark.django_db
def test_altmetric_wlaczony_tylko_pubmed(client):
    _uczelnia(pokazuj_altmetric=True)
    praca = baker.make(Wydawnictwo_Ciagle, doi=None, pubmed_id=12345)

    tresc = _pobierz(client, praca).content.decode()

    assert 'data-pmid="12345"' in tresc
    assert "data-doi" not in tresc
    assert 'data-badge-type="donut"' in tresc


@pytest.mark.django_db
def test_altmetric_wlaczony_rekord_bez_identyfikatorow(client):
    _uczelnia(pokazuj_altmetric=True)
    praca = baker.make(Wydawnictwo_Ciagle, doi=None, pubmed_id=None)

    res = _pobierz(client, praca)

    tresc = res.content.decode()
    assert "altmetric-embed" not in tresc
    assert EMBED_JS not in tresc
    assert "altmetric.com" not in res[NAGLOWEK_REPORT_ONLY]


@pytest.fixture
def cache_locmem(settings):
    """LocMem zamiast DummyCache z ``settings/test.py`` (jak w
    ``test_cache_publiczny.py``)."""
    poprzednie = settings.CACHES
    settings.CACHES = {
        **poprzednie,
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-znaczek-altmetric",
        },
    }
    cache.clear()
    yield cache
    cache.clear()
    settings.CACHES = poprzednie


@pytest.mark.django_db
def test_altmetric_csp_takze_z_cache_publicznego(client, cache_locmem):
    _uczelnia(pokazuj_altmetric=True)
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)
    transaction.get_connection().run_on_commit.clear()

    pierwsza = _pobierz(client, praca)
    druga = _pobierz(client, praca)

    assert pierwsza["X-BPP-Cache"] == "MISS"
    assert druga["X-BPP-Cache"] == "HIT"
    assert f'data-doi="{DOI}"' in druga.content.decode()
    assert {"https://api.altmetric.com"} <= _zrodla(
        druga[NAGLOWEK_REPORT_ONLY], "script-src"
    )
    assert NAGLOWEK_DODATKOW not in druga


@pytest.mark.django_db
def test_altmetric_wlaczenie_uniewaznia_cache(
    client, cache_locmem, django_capture_on_commit_callbacks
):
    uczelnia = _uczelnia()
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)
    transaction.get_connection().run_on_commit.clear()

    assert "altmetric-embed" not in _pobierz(client, praca).content.decode()
    assert _pobierz(client, praca)["X-BPP-Cache"] == "HIT"

    with django_capture_on_commit_callbacks(execute=True):
        uczelnia.pokazuj_altmetric = True
        uczelnia.save()

    res = _pobierz(client, praca)
    assert res["X-BPP-Cache"] == "MISS"
    assert f'data-doi="{DOI}"' in res.content.decode()


@pytest.mark.django_db
def test_altmetric_csp_w_odpowiedzi_304(client, cache_locmem):
    """304 z cache'a też niesie domeny Altmetric — przeglądarka podmienia
    zapamiętane nagłówki (w tym CSP) tymi z odpowiedzi 304."""
    _uczelnia(pokazuj_altmetric=True)
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)
    transaction.get_connection().run_on_commit.clear()

    pierwsza = _pobierz(client, praca)
    if pierwsza.redirect_chain:
        url = pierwsza.redirect_chain[-1][0]
    else:
        ct = ContentType.objects.get_for_model(praca)
        url = reverse("bpp:browse_praca", args=(ct.pk, praca.pk))
    res = client.get(url, headers={"if-none-match": pierwsza["ETag"]})

    assert res.status_code == 304
    assert {"https://api.altmetric.com"} <= _zrodla(
        res[NAGLOWEK_REPORT_ONLY], "script-src"
    )
    assert NAGLOWEK_DODATKOW not in res


@pytest.mark.django_db
def test_altmetric_w_ostrej_polityce_raportujacej(client, settings):
    """Ostra polityka (Report-Only, z raportami do GlitchTip) też dopuszcza
    znaczek — inaczej raporty zalałyby go fałszywymi naruszeniami."""
    settings.BPP_CSP_RAPORT_PROCENT = 100
    settings.BPP_CSP_OSTRA_RAPORTUJ = True
    settings.SENTRY_CLIENT_DSN = "https://klucz@glitchtip.example.com/1"
    _uczelnia(pokazuj_altmetric=True)
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)

    res = _pobierz(client, praca)

    lagodna, ostra = (p.strip() for p in res[NAGLOWEK_REPORT_ONLY].split(","))
    for polityka in (lagodna, ostra):
        assert {"https://api.altmetric.com"} <= set(_zrodla(polityka, "script-src"))
    assert "'unsafe-inline'" not in _zrodla(ostra, "script-src")
    assert "https://glitchtip.example.com/api/1/security/?sentry_key=klucz" in (
        _zrodla(ostra, "report-uri")
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "typ,atrybut",
    [
        ("large-bar", 'data-badge-type="large-bar"'),
        ("1", 'data-badge-type="1"'),
        ("text", 'data-badge-type="text"'),
        # „badge” to znaczek domyślny Altmetric — bez atrybutu
        ("badge", None),
    ],
)
def test_altmetric_ksztalty_znaczka(client, typ, atrybut):
    _uczelnia(pokazuj_altmetric=True, altmetric_typ_znaczka=typ)
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)

    tresc = _pobierz(client, praca).content.decode()

    assert 'class="altmetric-embed"' in tresc
    if atrybut:
        assert atrybut in tresc
    else:
        assert "data-badge-type" not in tresc
