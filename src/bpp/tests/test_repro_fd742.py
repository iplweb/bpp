"""FD#742 — „Nr zeszytu” = „0” (tryb ciągły w Crossrefie) po stronie BPP.

Crossref oznacza artykuły publikowane na bieżąco w ramach tomu numerem
zeszytu „0”. Importer przepisywał go do BPP, a BPP pokazywał „nr 0”
w opisie bibliograficznym, w metadanych cytowań i w COinS. Teraz „0”
jest traktowane jak brak numeru, a strona publikacji i formularz edycji
mówią, że to publikacja w trybie ciągłym.
"""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.metadane_cytowan import MetadaneCytowan
from bpp.models import Wydawnictwo_Ciagle, Zrodlo
from bpp.templatetags.prace import generate_coins


def _praca(**kw):
    kw.setdefault("tytul_oryginalny", "Artykuł testowy")
    kw.setdefault("rok", 2026)
    kw.setdefault("informacje", "")
    kw.setdefault("szczegoly", "")
    return baker.make(Wydawnictwo_Ciagle, **kw)


@pytest.mark.django_db
@pytest.mark.parametrize("nr,expected", [("0", True), ("00", True), ("3", False)])
def test_fd742_w_trybie_ciaglym(nr, expected):
    assert _praca(nr_zeszytu=nr).w_trybie_ciaglym() is expected


@pytest.mark.django_db
def test_fd742_w_trybie_ciaglym_puste_pole():
    assert _praca(nr_zeszytu="").w_trybie_ciaglym() is False


@pytest.mark.django_db
def test_fd742_numer_wydania_zero_to_brak():
    assert _praca(nr_zeszytu="0").numer_wydania() is None
    assert _praca(nr_zeszytu="", informacje="2026 vol. 7 nr 0").numer_wydania() is None
    # Strażnik:
    assert _praca(nr_zeszytu="3").numer_wydania() == "3"


@pytest.mark.django_db
def test_fd742_opis_bez_nr_0():
    assert _praca(tom="85", nr_zeszytu="0").informacje_z_pol_dla_opisu() == (
        "2026, t. 85"
    )
    # Strażnik:
    assert _praca(tom="85", nr_zeszytu="3").informacje_z_pol_dla_opisu() == (
        "2026, t. 85, nr 3"
    )


@pytest.mark.django_db
def test_fd742_coins_bez_issue_0():
    assert "rft.issue" not in generate_coins(_praca(nr_zeszytu="0"), [])
    assert "rft.issue=3" in generate_coins(_praca(nr_zeszytu="3"), [])


@pytest.mark.django_db
def test_fd742_metadane_cytowan_bez_zeszytu_0():
    assert MetadaneCytowan(_praca(nr_zeszytu="0"), []).zeszyt == ""
    assert MetadaneCytowan(_praca(nr_zeszytu="3"), []).zeszyt == "3"


@pytest.mark.django_db
def test_fd742_strona_publikacji_tryb_ciagly(client, denorms):
    zrodlo = baker.make(Zrodlo, nazwa="Folia Testowa")
    praca = _praca(zrodlo=zrodlo, tom="85", nr_zeszytu="0")
    zwykla = _praca(zrodlo=zrodlo, tom="85", nr_zeszytu="3")
    denorms.flush()
    praca.refresh_from_db()
    zwykla.refresh_from_db()

    res = client.get(reverse("bpp:browse_praca_by_slug", args=(praca.slug,)))
    assert "publikacja w trybie ciągłym" in res.content.decode()

    res = client.get(reverse("bpp:browse_praca_by_slug", args=(zwykla.slug,)))
    assert "publikacja w trybie ciągłym" not in res.content.decode()


@pytest.mark.django_db
def test_fd742_formularz_ma_podpowiedz(admin_client):
    praca = _praca(nr_zeszytu="0")
    res = admin_client.get(
        reverse("admin:bpp_wydawnictwo_ciagle_change", args=(praca.pk,))
    )
    assert "bpp-nr-zeszytu-tryb-ciagly" in res.content.decode()
