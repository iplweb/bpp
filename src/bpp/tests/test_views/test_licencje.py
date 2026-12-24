"""Publiczna strona /licencje/ (#1196)."""

import pytest
from django.urls import reverse

from bpp.licencje import parsuj_spis

PRZYKLADOWY_SPIS = """\
THIRD-PARTY SOFTWARE LICENSES
BPP (Bibliografia Publikacji Pracownikow)
=========================================

BPP itself is distributed under the MIT License.

Python packages (/app/.venv)
============================
* Django 5.2.19 -- BSD-3-Clause -- texts: #1
    https://www.djangoproject.com/
* bez-tekstu 1.0 -- MIT -- texts: NONE FOUND

Components bundled in the BPP repository or copied into the image
=================================================================
* Foundation Icons -- MIT -- texts: #2
    https://github.com/zurb/foundation-icon-fonts
    Files: src/bpp/static/foundation-icons/


LICENCE TEXTS
=============

------------------------------------------------------------------------------
#1
Applies to:
  - Django 5.2.19 [python] (django-5.2.19.dist-info/licenses/LICENSE)
------------------------------------------------------------------------------

Copyright (c) Django Software Foundation and individual contributors.
------------------------------------------------------------------------------
Redistribution and use in source and binary forms <b>are</b> permitted.

------------------------------------------------------------------------------
#2
Applies to:
  - Foundation Icons [bundled] (licenses/foundation-icons.txt)
------------------------------------------------------------------------------

The MIT License (MIT) for Foundation Icons
"""


@pytest.fixture
def spis_licencji(tmp_path, settings):
    plik = tmp_path / "THIRD_PARTY_LICENSES.txt"
    plik.write_text(PRZYKLADOWY_SPIS, encoding="utf-8")
    settings.BPP_THIRD_PARTY_LICENSES_PATH = str(plik)
    return plik


@pytest.fixture
def brak_spisu(tmp_path, settings):
    settings.BPP_THIRD_PARTY_LICENSES_PATH = str(tmp_path / "nie-ma.txt")


def test_parsuj_spis_sekcje_i_skladniki():
    spis = parsuj_spis(PRZYKLADOWY_SPIS)

    assert spis.rozpoznany
    assert [s.tytul for s in spis.sekcje if s.skladniki] == [
        "Python packages (/app/.venv)",
        "Components bundled in the BPP repository or copied into the image",
    ]
    django = spis.sekcje[1].skladniki[0]
    assert django.nazwa == "Django 5.2.19"
    assert django.licencja == "BSD-3-Clause"
    assert django.teksty == [1]
    assert django.adresy == ["https://www.djangoproject.com/"]
    assert spis.sekcje[1].skladniki[1].teksty == []
    assert spis.sekcje[2].skladniki[0].uwagi == [
        "Files: src/bpp/static/foundation-icons/"
    ]


def test_parsuj_spis_teksty_licencji():
    spis = parsuj_spis(PRZYKLADOWY_SPIS)

    assert [t.numer for t in spis.teksty] == [1, 2]
    pierwszy = spis.teksty[0]
    assert pierwszy.dotyczy == [
        "Django 5.2.19 [python] (django-5.2.19.dist-info/licenses/LICENSE)"
    ]
    # Linia kresek wewnątrz tekstu licencji nie dzieli go na pół.
    assert "Django Software Foundation" in pierwszy.tresc
    assert "are</b> permitted" in pierwszy.tresc
    assert spis.teksty[1].tresc == "The MIT License (MIT) for Foundation Icons"


def test_parsuj_spis_nieznany_format():
    spis = parsuj_spis("Jakiś zupełnie inny plik\nbez składników\n")

    assert not spis.rozpoznany
    assert spis.teksty == []


@pytest.mark.django_db
def test_licencje_bez_logowania(client, spis_licencji):
    res = client.get(reverse("licencje"))

    assert res.status_code == 200
    tresc = res.content.decode()
    assert "Licencja BPP" in tresc
    assert "Django 5.2.19" in tresc
    assert 'id="tekst-1"' in tresc
    assert 'href="#tekst-1"' in tresc
    assert "Django Software Foundation" in tresc
    # Treść pliku jest escapowana, nie wstawiana jako HTML.
    assert "&lt;b&gt;are&lt;/b&gt;" in tresc
    assert reverse("licencje_txt") in tresc


@pytest.mark.django_db
def test_licencje_bez_pliku_spisu(client, brak_spisu):
    res = client.get(reverse("licencje"))

    assert res.status_code == 200
    tresc = res.content.decode()
    assert "Licencja BPP" in tresc
    assert "nie jest" in tresc and "dostępny w tej instalacji" in tresc
    assert reverse("licencje_txt") not in tresc


@pytest.mark.django_db
def test_licencje_nieznany_format_pokazuje_caly_plik(client, tmp_path, settings):
    plik = tmp_path / "THIRD_PARTY_LICENSES.txt"
    plik.write_text("Django -- jakiś nowy format pliku\n", encoding="utf-8")
    settings.BPP_THIRD_PARTY_LICENSES_PATH = str(plik)

    res = client.get(reverse("licencje"))

    assert res.status_code == 200
    assert "Django -- jakiś nowy format pliku" in res.content.decode()


@pytest.mark.django_db
def test_licencje_bez_pliku_licencji_bpp(client, brak_spisu, tmp_path, settings):
    settings.BPP_LICENSE_PATH = str(tmp_path / "LICENSE")

    res = client.get(reverse("licencje"))

    assert res.status_code == 200
    assert "github.com/iplweb/bpp/blob/dev/LICENSE" in res.content.decode()


@pytest.mark.django_db
def test_licencje_pokazuje_licencje_bpp(client, brak_spisu, tmp_path, settings):
    plik = tmp_path / "LICENSE"
    plik.write_text("Licencja MIT dla oprogramowania <BPP>\n", encoding="utf-8")
    settings.BPP_LICENSE_PATH = str(plik)

    res = client.get(reverse("licencje"))

    assert "Licencja MIT dla oprogramowania &lt;BPP&gt;" in res.content.decode()


@pytest.mark.django_db
def test_licencje_txt(client, spis_licencji):
    res = client.get(reverse("licencje_txt"))

    assert res.status_code == 200
    assert res["Content-Type"] == "text/plain; charset=utf-8"
    assert b"".join(res.streaming_content).decode() == PRZYKLADOWY_SPIS


@pytest.mark.django_db
def test_licencje_txt_bez_pliku(client, brak_spisu):
    assert client.get(reverse("licencje_txt")).status_code == 404


@pytest.mark.django_db
def test_stopka_linkuje_licencje(client, spis_licencji):
    res = client.get(reverse("licencje"))

    assert f'href="{reverse("licencje")}">licencje</a>' in res.content.decode()


@pytest.mark.django_db
def test_licencje_znaki_towarowe(client, brak_spisu):
    """Nota o znakach nie zależy od pliku ze spisem składników."""
    tresc = client.get(reverse("licencje")).content.decode()

    for nazwa in ("CiteScore", "Elsevier B.V.", "Clarivate", "Web of Science"):
        assert nazwa in tresc
