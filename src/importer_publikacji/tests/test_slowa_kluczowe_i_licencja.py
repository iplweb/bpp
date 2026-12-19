"""Słowa kluczowe i licencja z importu trafiają do utworzonego rekordu."""

import pytest
from model_bakery import baker

from bpp.models import Licencja_OpenAccess
from importer_publikacji.providers.crossref import _wybierz_licencje
from importer_publikacji.providers.pbn import _extract_keywords, _keywords_wg_jezyka
from importer_publikacji.views.publikacja import _create_publication, _resolve_jezyk
from importer_publikacji.zrodla import uzupelnij_brakujace_pola

from .test_fd512_laczenie_zrodel import _sesja

CC_BY = "https://creativecommons.org/licenses/by/4.0/"


@pytest.fixture
def utworz(
    importer_user,
    uczelnia,
    charaktery_formalne,
    jezyki,
    statusy_korekt,
    typy_kbn,
    zrodlo,
):
    def _utworz(jezyk="en", **dane):
        from bpp.models import Charakter_Formalny, Typ_KBN

        sesja = _sesja(importer_user, uczelnia=uczelnia)
        sesja.normalized_data = {"title": "Praca", "year": 2024, **dane}
        sesja.jezyk = _resolve_jezyk(jezyk)
        assert sesja.jezyk is not None
        sesja.charakter_formalny = Charakter_Formalny.objects.first()
        sesja.typ_kbn = Typ_KBN.objects.first()
        sesja.zrodlo = zrodlo
        sesja.save()
        rekord = _create_publication(sesja)
        rekord.refresh_from_db()
        return rekord

    return _utworz


def _tagi(rekord):
    return sorted(rekord.slowa_kluczowe.values_list("name", flat=True))


@pytest.mark.django_db
def test_bez_jezyka_slow_decyduje_jezyk_pracy(utworz):
    angielska = utworz("en", keywords=["audit", "risk", "audit"])
    assert angielska.slowa_kluczowe_eng == ["audit", "risk"]
    assert _tagi(angielska) == []

    polska = utworz("pl", keywords=["audyt", "ryzyko"])
    assert _tagi(polska) == ["audyt", "ryzyko"]
    assert not polska.slowa_kluczowe_eng


@pytest.mark.django_db
def test_jezyki_slow_z_pbn(utworz):
    rekord = utworz(
        "pl",
        keywords=["audyt", "audit"],
        keyword_languages={"audyt": "pol", "audit": "eng"},
    )
    assert _tagi(rekord) == ["audyt"]
    assert rekord.slowa_kluczowe_eng == ["audit"]


@pytest.mark.django_db
def test_za_dlugie_slowa_nie_przerywaja_tworzenia(utworz):
    rekord = utworz("en", keywords=["x" * 300, "audit"])
    assert rekord.slowa_kluczowe_eng == ["audit"]
    assert "x" * 300 in rekord.adnotacje

    rekord = utworz("pl", keywords=["y" * 200, "audyt"])
    assert _tagi(rekord) == ["audyt"]
    assert "y" * 200 in rekord.adnotacje


@pytest.mark.django_db
def test_licencja_w_rekordzie(utworz):
    licencja = Licencja_OpenAccess.objects.filter(skrot="CC-BY").first() or baker.make(
        Licencja_OpenAccess, skrot="CC-BY", nazwa="Creative Commons BY"
    )
    assert utworz(license_url=CC_BY).openaccess_licencja == licencja


@pytest.mark.django_db
@pytest.mark.parametrize("url", [None, "", "https://www.elsevier.com/tdm/userlicense/"])
def test_nieznana_licencja_nie_przeszkadza(utworz, url):
    assert utworz(license_url=url).openaccess_licencja is None


def test_crossref_licencja_cc_przed_tdm():
    tdm = "https://www.elsevier.com/tdm/userlicense/1.0/"
    assert _wybierz_licencje([{"URL": tdm}, {"URL": CC_BY}]) == CC_BY
    assert _wybierz_licencje([{"delay-in-days": 0}, {"URL": tdm}]) == tdm
    assert _wybierz_licencje([]) is None


def test_pbn_slowa_z_jezykiem():
    obj = {"keywords": {"pol": ["audyt", "ryzyko"], "eng": "audit; risk"}}
    assert _keywords_wg_jezyka(obj) == {
        "audyt": "pol",
        "ryzyko": "pol",
        "audit": "eng",
        "risk": "eng",
    }
    assert _extract_keywords(obj) == ["audyt", "ryzyko", "audit", "risk"]
    assert _keywords_wg_jezyka({"keywords": None}) == {}


@pytest.mark.django_db
def test_slowa_uzupelnione_z_pbn_zachowuja_jezyk():
    from importer_publikacji.providers import FetchedPublication

    glowne = FetchedPublication(raw_data={}, title="Praca")
    z_pbn = FetchedPublication(
        raw_data={},
        title="Praca",
        keywords=["audit"],
        extra={"keyword_languages": {"audit": "eng"}},
    )
    uzupelnij_brakujace_pola(glowne, z_pbn)
    assert glowne.keywords == ["audit"]
    assert glowne.extra["keyword_languages"] == {"audit": "eng"}
