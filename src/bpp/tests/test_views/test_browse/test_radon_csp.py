"""CSP strony autora: domena RAD-on w ``connect-src`` tylko u autorów z ORCID.

Sekcja „Osiągnięcia (RAD-on)” pobiera dane z ``radon.nauka.gov.pl`` w
przeglądarce. Bez tej domeny w ``connect-src`` wymuszana polityka CSP
zablokowałaby pobieranie, a sekcja po cichu by znikła.
"""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Uczelnia
from django_bpp.csp import NAGLOWEK_DODATKOW, NAGLOWEK_WYMUSZAJACY

RADON = "https://radon.nauka.gov.pl"


@pytest.fixture(autouse=True)
def _csp_wymuszana(settings):
    settings.BPP_CSP_ENABLED = True
    settings.BPP_CSP_REPORT_ONLY = False
    settings.BPP_CSP_POLICY = ""
    settings.BPP_CSP_REPORT_URI = ""


def _zrodla(polityka, dyrektywa):
    for wpis in polityka.split(";"):
        czesci = wpis.split()
        if czesci and czesci[0] == dyrektywa:
            return set(czesci[1:])
    return set()


def _pobierz(client, autor):
    res = client.get(reverse("bpp:browse_autor", args=(autor.pk,)), follow=True)
    assert res.status_code == 200
    return res


@pytest.mark.django_db
def test_radon_w_csp_autora_z_orcid(client):
    baker.make(Uczelnia)
    autor = baker.make(Autor, orcid="0000-0002-1825-0097")

    res = _pobierz(client, autor)

    assert RADON in _zrodla(res[NAGLOWEK_WYMUSZAJACY], "connect-src")
    assert NAGLOWEK_DODATKOW not in res


@pytest.mark.django_db
def test_radon_poza_csp_autora_bez_orcid(client):
    baker.make(Uczelnia)
    autor = baker.make(Autor, orcid=None)

    res = _pobierz(client, autor)

    assert RADON not in _zrodla(res[NAGLOWEK_WYMUSZAJACY], "connect-src")
