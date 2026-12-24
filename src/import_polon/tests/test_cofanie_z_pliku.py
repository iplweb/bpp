"""Cofanie importów z plików XLSX (absencje) — ten sam mechanizm co z API."""

import pytest
from django.core.files import File
from django.urls import reverse
from liveops.testing import MockProgress
from model_bakery import baker

from bpp.models import Autor
from import_polon import cofanie
from import_polon.models import ImportPlikuAbsencji, ImportPlikuPolon


@pytest.mark.django_db
def test_cofniecie_importu_absencji_z_pliku(admin_user, fn_test_import_absencji):
    jan = baker.make(Autor, imiona="Jan", nazwisko="Kowalski")
    jan.autor_absencja_set.create(rok=2017, ile_dni=50)
    imp = baker.make(ImportPlikuAbsencji, owner=admin_user, zapisz_zmiany_do_bazy=True)
    with open(fn_test_import_absencji, "rb") as f:
        imp.plik.save("test_import_absencji.xlsx", File(f))
    imp.run(MockProgress(imp))
    assert jan.autor_absencja_set.get(rok=2017).ile_dni == 141
    assert imp.mozna_cofnac

    cofanie.cofnij(imp, admin_user, "test")
    assert dict(jan.autor_absencja_set.values_list("rok", "ile_dni")) == {2017: 50}


@pytest.mark.django_db
def test_wyniki_dyscyplin_bez_zmian_nie_maja_przycisku_cofnij(admin_client, admin_user):
    imp = baker.make(
        ImportPlikuPolon,
        owner=admin_user,
        rok=2024,
        zapisz_zmiany_do_bazy=True,
        finished_successfully=True,
    )
    url = reverse("import_polon:importplikupolon-results", args=[imp.pk])
    assert "Cofnij ten import" not in admin_client.get(url).content.decode()
    tresc = admin_client.get(imp.url_cofniecia).content.decode()
    assert "nie ma zmian do cofnięcia" in tresc
