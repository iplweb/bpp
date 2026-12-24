"""Scalenie autora z nim samym jest odrzucane i niczego nie kasuje."""

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Autor, Wydawnictwo_Ciagle_Autor
from deduplikator_autorow.utils import scal_autora
from deduplikator_autorow.utils.merge import BLAD_SCALANIA_Z_SAMYM_SOBA


@pytest.fixture
def redaktor(db):
    user = baker.make("bpp.BppUser", is_active=True)
    grp, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    user.groups.add(grp)
    return user


@pytest.mark.django_db
def test_scal_autora_z_samym_soba_nic_nie_kasuje(
    autor_jan_kowalski, wydawnictwo_ciagle, jednostka, redaktor
):
    wydawnictwo_ciagle.dodaj_autora(autor_jan_kowalski, jednostka)

    wynik = scal_autora(autor_jan_kowalski, autor_jan_kowalski, redaktor, skip_pbn=True)

    assert wynik["success"] is False
    assert wynik["error"] == BLAD_SCALANIA_Z_SAMYM_SOBA
    assert Autor.objects.filter(pk=autor_jan_kowalski.pk).exists()
    assert Wydawnictwo_Ciagle_Autor.objects.filter(autor=autor_jan_kowalski).exists()


@pytest.mark.django_db
def test_widok_scalania_z_samym_soba_400(
    client, autor_jan_kowalski, wydawnictwo_ciagle, jednostka, redaktor
):
    wydawnictwo_ciagle.dodaj_autora(autor_jan_kowalski, jednostka)
    client.force_login(redaktor)

    res = client.post(
        reverse("deduplikator_autorow:scal_autorow"),
        {
            "main_autor_id": autor_jan_kowalski.pk,
            "duplicate_autor_id": autor_jan_kowalski.pk,
            "skip_pbn": "true",
        },
    )

    assert res.status_code == 400
    assert res.json()["error"] == BLAD_SCALANIA_Z_SAMYM_SOBA
    assert Autor.objects.filter(pk=autor_jan_kowalski.pk).exists()
    assert Wydawnictwo_Ciagle_Autor.objects.filter(autor=autor_jan_kowalski).exists()
