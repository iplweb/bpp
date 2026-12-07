"""robots.txt i nofollow: raporty, eksporty i API poza zasięgiem crawlerów.

Na UMLub (doba w grudniu 2026) raporty autorów i eksporty to ok. 18 tys.
żądań i ok. 3400 s pracy serwera — bez treści do indeksowania. Strony
publikacji i autorów muszą zostać otwarte (Google Scholar, wyszukiwarki).
"""

import re

import pytest
from django.template.loader import render_to_string
from django.urls import reverse


def _reguly_disallow(body):
    return [
        linia.split(":", 1)[1].strip()
        for linia in body.splitlines()
        if linia.startswith("Disallow:")
    ]


def _zablokowany(sciezka, reguly):
    """Dopasowanie jak w Google: prefiks, ``*`` = dowolny ciąg, ``$`` = koniec."""
    for regula in reguly:
        wzorzec = re.escape(regula).replace(r"\*", ".*")
        if wzorzec.endswith(r"\$"):
            wzorzec = wzorzec[:-2] + "$"
        if re.match(wzorzec, sciezka):
            return True
    return False


@pytest.fixture
def reguly(client, settings, tmp_path):
    # Pusty STATIC_ROOT: plik czytany przez finders z src/bpp/static/,
    # nie z (może nieaktualnego) staticroot/ po collectstatic.
    settings.STATIC_ROOT = str(tmp_path)
    body = client.get(reverse("robots_txt")).content.decode("utf-8")
    return _reguly_disallow(body)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "sciezka",
    [
        reverse("nowe_raporty:raport_form", args=["raport-autorow"]),
        reverse("nowe_raporty:raport_generuj", args=["raport-autorow", 5, 2026, 2026]),
        reverse("bpp:autor_eksport_bibtex", args=[5]),
        reverse("bpp:autor_eksport_ris", args=[5]),
        reverse("bpp:autor_eksport_start", args=[5, "xlsx"]),
        reverse("bpp:zapytanie_eksport", kwargs={"export_format": "bib"}),
        "/bpp/api/bibtex/wydawnictwo_ciagle/5/",
        "/bpp/eksport-autora/00000000-0000-0000-0000-000000000000/pobierz/",
    ],
)
def test_raporty_i_eksporty_zablokowane(reguly, sciezka):
    assert _zablokowany(sciezka, reguly), sciezka


@pytest.mark.django_db
@pytest.mark.parametrize(
    "sciezka",
    [
        "/",
        "/bpp/rekord/artykul-o-czyms-123/",
        reverse("bpp:browse_autor", args=["Jan-Kowalski"]),
        reverse("bpp:browse_autor", args=["eksport-Kowalski"]),
        "/bpp/zrodla/",
        "/sitemap.xml",
    ],
)
def test_strony_z_trescia_otwarte(reguly, sciezka):
    assert not _zablokowany(sciezka, reguly), sciezka


def test_linki_raportu_autora_nofollow():
    html = render_to_string(
        "browse/autor_sekcje/raport.html",
        {"raport_links": [{"url": "/nowe_raporty/x/", "label": "Raport"}]},
    )
    assert 'rel="nofollow"' in html
