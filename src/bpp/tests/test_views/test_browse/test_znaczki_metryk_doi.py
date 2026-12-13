"""Znaczki Dimensions, PlumX i scite na publicznej stronie rekordu.

Każdy włączany osobno w Uczelni (``pokazuj_dimensions``, ``pokazuj_plumx``,
``pokazuj_scite``), domyślnie wyłączony. Sprawdzamy: domyślnie brak znaczków
i skryptów, po włączeniu znaczek z DOI, brak przy rekordzie bez DOI, domeny
serwisu w CSP tylko na stronach z jego znaczkiem, łączenie kilku dodatków
w jednym nagłówku — także przy odpowiedzi z cache'a i 304.
"""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.db import transaction
from django.urls import reverse
from model_bakery import baker

from bpp.models import Uczelnia, Wydawnictwo_Ciagle
from django_bpp.csp import NAGLOWEK_DODATKOW, NAGLOWEK_REPORT_ONLY

DOI = "10.1000/xyz-123"

#: nazwa → (pole Uczelni, znacznik w HTML, adres skryptu, źródła CSP)
ZNACZKI = {
    "dimensions": (
        "pokazuj_dimensions",
        'class="__dimensions_badge_embed__"',
        "https://badge.dimensions.ai/static/ai/badge.js",
        {
            "script-src": {"https://badge.dimensions.ai"},
            "style-src": {"https://badge.dimensions.ai"},
            "connect-src": {
                "https://badge.dimensions.ai",
                "https://metrics-api.dimensions.ai",
            },
        },
    ),
    "plumx": (
        "pokazuj_plumx",
        "<plumx-widget",
        "https://plumx.elsevier.com/widget/plumx-widget.js",
        {
            "script-src": {"https://plumx.elsevier.com"},
            "connect-src": {"https://api.plu.mx"},
        },
    ),
    "scite": (
        "pokazuj_scite",
        'class="scite-badge"',
        "https://cdn.scite.ai/badge/scite-badge-latest.min.js",
        {
            "script-src": {"https://cdn.scite.ai"},
            "connect-src": {"https://api.scite.ai"},
            "font-src": {"https://cdn.scite.ai"},
        },
    ),
}


@pytest.fixture(autouse=True)
def _csp_report_only(settings):
    settings.BPP_CSP_ENABLED = True
    settings.BPP_CSP_REPORT_ONLY = True
    settings.BPP_CSP_POLICY = ""
    settings.BPP_CSP_REPORT_URI = ""


def _zrodla(polityka, dyrektywa):
    """Zbiór źródeł jednej dyrektywy CSP (całe tokeny, nie podciągi —
    patrz ``test_znaczek_altmetric.py``)."""
    for wpis in polityka.split(";"):
        czesci = wpis.split()
        if czesci and czesci[0] == dyrektywa:
            return set(czesci[1:])
    return set()


def _wszystkie_zrodla(polityka):
    wynik = set()
    for wpis in polityka.split(";"):
        wynik.update(wpis.split()[1:])
    return wynik


def _ma_domeny(polityka, nazwa):
    return all(
        zrodla <= _zrodla(polityka, dyrektywa)
        for dyrektywa, zrodla in ZNACZKI[nazwa][3].items()
    )


def _url(praca):
    ct = ContentType.objects.get_for_model(praca)
    return reverse("bpp:browse_praca", args=(ct.pk, praca.pk))


def _pobierz(client, praca):
    res = client.get(_url(praca), follow=True)
    assert res.status_code == 200
    return res


@pytest.mark.django_db
def test_znaczki_doi_domyslnie_wylaczone(client):
    uczelnia = baker.make(Uczelnia)
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)

    res = _pobierz(client, praca)

    tresc = res.content.decode()
    zrodla = _wszystkie_zrodla(res[NAGLOWEK_REPORT_ONLY])
    for nazwa, (pole, znacznik, skrypt, csp) in ZNACZKI.items():
        assert getattr(uczelnia, pole) is False
        assert znacznik not in tresc
        assert skrypt not in tresc
        for wartosci in csp.values():
            assert not (wartosci & zrodla), nazwa
    assert "znaczki-metryk" not in tresc
    assert NAGLOWEK_DODATKOW not in res


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa", list(ZNACZKI))
def test_znaczek_doi_wlaczony(client, nazwa):
    pole, znacznik, skrypt, _csp = ZNACZKI[nazwa]
    baker.make(Uczelnia, **{pole: True})
    praca = baker.make(Wydawnictwo_Ciagle, doi=f"  {DOI} ")

    res = _pobierz(client, praca)

    tresc = res.content.decode()
    assert znacznik in tresc
    assert tresc.count(skrypt) == 1
    # DOI obcięte z odstępów, jak dla Altmetric.
    if nazwa == "plumx":
        assert f'identifier="{DOI}"' in tresc
    else:
        assert f'data-doi="{DOI}"' in tresc
    # Pozostałe znaczki się nie pokazują.
    for inna, (_p, inny_znacznik, inny_skrypt, _c) in ZNACZKI.items():
        if inna != nazwa:
            assert inny_znacznik not in tresc
            assert inny_skrypt not in tresc
            assert not _ma_domeny(res[NAGLOWEK_REPORT_ONLY], inna)

    assert _ma_domeny(res[NAGLOWEK_REPORT_ONLY], nazwa)
    assert NAGLOWEK_DODATKOW not in res


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa", list(ZNACZKI))
def test_znaczek_doi_bez_doi(client, nazwa):
    pole, znacznik, skrypt, _csp = ZNACZKI[nazwa]
    baker.make(Uczelnia, **{pole: True})
    # PubMed ID nie wystarcza — te serwisy szukamy tylko po DOI.
    praca = baker.make(Wydawnictwo_Ciagle, doi=None, pubmed_id=12345)

    res = _pobierz(client, praca)

    tresc = res.content.decode()
    assert znacznik not in tresc
    assert skrypt not in tresc
    assert not _ma_domeny(res[NAGLOWEK_REPORT_ONLY], nazwa)


@pytest.mark.django_db
def test_znaczek_doi_escapuje_doi(client):
    baker.make(Uczelnia, pokazuj_dimensions=True, pokazuj_plumx=True)
    praca = baker.make(Wydawnictwo_Ciagle, doi='10.1000/a"><script>x</script>')

    tresc = _pobierz(client, praca).content.decode()

    assert "<script>x</script>" not in tresc
    assert 'data-doi="10.1000/a&quot;&gt;&lt;script&gt;' in tresc
    assert 'identifier="10.1000/a&quot;&gt;&lt;script&gt;' in tresc


@pytest.mark.django_db
def test_wszystkie_znaczki_naraz(client):
    baker.make(
        Uczelnia,
        pokazuj_altmetric=True,
        pokazuj_dimensions=True,
        pokazuj_plumx=True,
        pokazuj_scite=True,
    )
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)

    res = _pobierz(client, praca)

    tresc = res.content.decode()
    assert tresc.count('class="znaczki-metryk"') == 1
    assert 'class="altmetric-embed"' in tresc
    polityka = res[NAGLOWEK_REPORT_ONLY]
    assert {"https://api.altmetric.com"} <= _zrodla(polityka, "script-src")
    for nazwa, (_pole, znacznik, skrypt, _csp) in ZNACZKI.items():
        assert znacznik in tresc
        assert tresc.count(skrypt) == 1
        assert _ma_domeny(polityka, nazwa)
    assert NAGLOWEK_DODATKOW not in res


@pytest.fixture
def cache_locmem(settings):
    """LocMem zamiast DummyCache z ``settings/test.py``."""
    poprzednie = settings.CACHES
    settings.CACHES = {
        **poprzednie,
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-znaczki-metryk-doi",
        },
    }
    cache.clear()
    yield cache
    cache.clear()
    settings.CACHES = poprzednie


@pytest.mark.django_db
def test_znaczki_doi_csp_z_cache_publicznego_i_304(client, cache_locmem):
    baker.make(
        Uczelnia,
        pokazuj_altmetric=True,
        pokazuj_dimensions=True,
        pokazuj_plumx=True,
        pokazuj_scite=True,
    )
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)
    transaction.get_connection().run_on_commit.clear()

    pierwsza = _pobierz(client, praca)
    druga = _pobierz(client, praca)

    assert pierwsza["X-BPP-Cache"] == "MISS"
    assert druga["X-BPP-Cache"] == "HIT"
    assert "<plumx-widget" in druga.content.decode()
    for nazwa in ZNACZKI:
        assert _ma_domeny(druga[NAGLOWEK_REPORT_ONLY], nazwa)
    assert NAGLOWEK_DODATKOW not in druga

    url = pierwsza.redirect_chain[-1][0] if pierwsza.redirect_chain else _url(praca)
    res = client.get(url, headers={"if-none-match": pierwsza["ETag"]})

    assert res.status_code == 304
    for nazwa in ZNACZKI:
        assert _ma_domeny(res[NAGLOWEK_REPORT_ONLY], nazwa)
    assert {"https://api.altmetric.com"} <= _zrodla(
        res[NAGLOWEK_REPORT_ONLY], "script-src"
    )
    assert NAGLOWEK_DODATKOW not in res


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa", list(ZNACZKI))
def test_znaczek_doi_wlaczenie_uniewaznia_cache(
    client, cache_locmem, django_capture_on_commit_callbacks, nazwa
):
    pole, znacznik, _skrypt, _csp = ZNACZKI[nazwa]
    uczelnia = baker.make(Uczelnia)
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)
    transaction.get_connection().run_on_commit.clear()

    assert znacznik not in _pobierz(client, praca).content.decode()
    assert _pobierz(client, praca)["X-BPP-Cache"] == "HIT"

    with django_capture_on_commit_callbacks(execute=True):
        setattr(uczelnia, pole, True)
        uczelnia.save()

    res = _pobierz(client, praca)
    assert res["X-BPP-Cache"] == "MISS"
    assert znacznik in res.content.decode()
    assert _ma_domeny(res[NAGLOWEK_REPORT_ONLY], nazwa)


@pytest.mark.django_db
def test_znaczki_doi_w_ostrej_polityce_raportujacej(client, settings):
    settings.BPP_CSP_RAPORT_PROCENT = 100
    settings.BPP_CSP_OSTRA_RAPORTUJ = True
    settings.SENTRY_CLIENT_DSN = "https://klucz@glitchtip.example.com/1"
    baker.make(Uczelnia, pokazuj_dimensions=True, pokazuj_plumx=True, pokazuj_scite=True)
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)

    res = _pobierz(client, praca)

    lagodna, ostra = (p.strip() for p in res[NAGLOWEK_REPORT_ONLY].split(","))
    for polityka in (lagodna, ostra):
        for nazwa in ZNACZKI:
            assert _ma_domeny(polityka, nazwa)
    assert "'unsafe-inline'" not in _zrodla(ostra, "script-src")


@pytest.mark.django_db
@pytest.mark.parametrize("wyglad", ["plumprint", "badge", "summary", "details"])
def test_plumx_wyglad(client, wyglad):
    baker.make(Uczelnia, pokazuj_plumx=True, plumx_wyglad=wyglad)
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI)

    tresc = _pobierz(client, praca).content.decode()

    assert f'display="{wyglad}"' in tresc


@pytest.mark.django_db
def test_karta_metryk_osobno_od_linkow(client):
    """Znaczki są w osobnej karcie „Cytowania i wzmianki” — także wtedy, gdy rekord nie
    ma żadnych linków zewnętrznych (wcześniej siedziały w karcie linków
    i bez linków się nie pokazywały)."""
    baker.make(Uczelnia, pokazuj_scite=True)
    praca = baker.make(Wydawnictwo_Ciagle, doi=DOI, www="", public_www="")

    tresc = _pobierz(client, praca).content.decode()

    assert 'class="external-links-card karta-metryk"' in tresc
    assert "bpp/js/znaczki-metryk." in tresc
    karta = tresc[tresc.index("karta-metryk") :]
    assert 'class="scite-badge"' in karta
    assert "Cytowania i wzmianki" in karta[: karta.index("scite-badge")]
