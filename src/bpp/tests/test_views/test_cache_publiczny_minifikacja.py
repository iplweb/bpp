"""``cache_publiczny`` minifikuje stronę raz, przed zapisem do cache'a.

Wcześniej cache trzymał surowy HTML, a middleware minifikujące przerabiało
go przy KAŻDYM trafieniu (na bazie UML 3–5 ms na stronę, czyli więcej niż
samo trafienie).
"""

import pytest
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import reverse

from bpp.views.cache_publiczny import _odtworz
from django_bpp.minifikacja import (
    ZMINIFIKOWANA,
    minifikuj_odpowiedz,
    powinna_byc_zminifikowana,
)

from .test_cache_publiczny import cache_locmem  # noqa: F401  (fixture)


@pytest.fixture(autouse=True)
def _zezwol_na_hosty_testowe(settings):
    settings.ALLOWED_HOSTS = ["*"]


@pytest.mark.django_db
def test_trafienie_dostaje_strone_zminifikowana_przed_zapisem(
    client,
    cache_locmem,  # noqa: F811
    settings,
    site1,
    uczelnia1,
):
    settings.BPP_MINIFIKACJA_HTML = True
    url = reverse("bpp:browse_lata")

    pierwsza = client.get(url, HTTP_HOST=site1.domain)
    assert pierwsza["X-BPP-Cache"] == "MISS"
    assert getattr(pierwsza, ZMINIFIKOWANA, False)

    druga = client.get(url, HTTP_HOST=site1.domain)
    assert druga["X-BPP-Cache"] == "HIT"
    # Middleware minifikujące ma ją pominąć — treść już jest zminifikowana.
    assert getattr(druga, ZMINIFIKOWANA, False)
    assert not powinna_byc_zminifikowana(druga.wsgi_request, druga)
    assert druga.content == pierwsza.content
    assert druga["ETag"] == pierwsza["ETag"]


@pytest.mark.django_db
def test_bez_minifikacji_trafienie_nie_jest_oznaczone(
    client,
    cache_locmem,  # noqa: F811
    settings,
    site1,
    uczelnia1,
):
    """Bez ``BPP_MINIFIKACJA_HTML`` (dev, testy) nic się nie minifikuje —
    a gdyby middleware było włączone, zrobi to jak dawniej."""
    settings.BPP_MINIFIKACJA_HTML = False
    url = reverse("bpp:browse_lata")

    client.get(url, HTTP_HOST=site1.domain)
    druga = client.get(url, HTTP_HOST=site1.domain)
    assert druga["X-BPP-Cache"] == "HIT"
    assert not getattr(druga, ZMINIFIKOWANA, False)


def test_wpis_sprzed_zmiany_jest_traktowany_jak_niezminifikowany():
    """Wpisy zapisane przed wdrożeniem mają trzy elementy — middleware
    musi je zminifikować, a nie podać surowe do końca TTL."""
    request = RequestFactory().get("/")
    odpowiedz = _odtworz(
        request, (200, {"Content-Type": "text/html; charset=utf-8"}, b"<p>x</p>")
    )
    assert not getattr(odpowiedz, ZMINIFIKOWANA, False)
    assert powinna_byc_zminifikowana(request, odpowiedz)


def test_minifikuj_odpowiedz_pomija_fragmenty_htmx():
    request = RequestFactory().get("/", HTTP_HX_REQUEST="true")
    odpowiedz = HttpResponse("<div>\n   <p>x</p>\n</div>")
    minifikuj_odpowiedz(request, odpowiedz)
    assert odpowiedz.content == b"<div>\n   <p>x</p>\n</div>"
    assert not getattr(odpowiedz, ZMINIFIKOWANA, False)


def test_minifikuj_odpowiedz_robi_to_raz():
    request = RequestFactory().get("/")
    odpowiedz = HttpResponse("<html><body>\n   <p>x</p>\n</body></html>")
    minifikuj_odpowiedz(request, odpowiedz)
    zminifikowana = odpowiedz.content
    assert getattr(odpowiedz, ZMINIFIKOWANA, False)
    assert b"\n   " not in zminifikowana
    assert not powinna_byc_zminifikowana(request, odpowiedz)
