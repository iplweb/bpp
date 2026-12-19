"""Federacja: autor z aktualną jednostką obcą innej uczelni (np. „Obca
jednostka UAFM” w pracy importowanej dla UV) dostaje jednostkę obcą
uczelni pracy — z cudzą obcą jednostką praca nie dałaby się utworzyć."""

import pytest
from django.core.exceptions import ValidationError
from model_bakery import baker

from bpp.models import Autor, Jednostka
from bpp.views.api import jednostka_dla_uczelni
from importer_publikacji.models import ImportedAuthor, ImportSession
from importer_publikacji.views.publikacja import waliduj_afiliacje_sesji


@pytest.fixture
def obce(uczelnia1, uczelnia2):
    obca1 = baker.make(Jednostka, uczelnia=uczelnia1, skupia_pracownikow=False)
    obca2 = baker.make(Jednostka, uczelnia=uczelnia2, skupia_pracownikow=False)
    uczelnia1.obca_jednostka = obca1
    uczelnia1.save()
    uczelnia2.obca_jednostka = obca2
    uczelnia2.save()
    return obca1, obca2


@pytest.mark.django_db
def test_jednostka_dla_uczelni(obce, uczelnia1, jednostka_uczelnia2):
    obca1, obca2 = obce
    assert jednostka_dla_uczelni(obca2, uczelnia1) == obca1
    assert jednostka_dla_uczelni(obca1, uczelnia1) == obca1
    # Pracownik innej uczelni federacji — jednostka zostaje.
    assert jednostka_dla_uczelni(jednostka_uczelnia2, uczelnia1) == (
        jednostka_uczelnia2
    )
    assert jednostka_dla_uczelni(None, uczelnia1) is None


@pytest.mark.django_db
def test_dopasowanie_bierze_obca_jednostke_uczelni_pracy(obce, uczelnia1, admin_user):
    from importer_publikacji.views.authors import _jednostka_autora

    obca1, obca2 = obce
    autor = baker.make(Autor, nazwisko="Siedlar", imiona="Maciej")
    autor.aktualna_jednostka = obca2
    session = baker.make(ImportSession, created_by=admin_user, uczelnia=uczelnia1)
    wiersz = baker.make(ImportedAuthor, session=session, order=0)

    assert _jednostka_autora(wiersz, autor) == obca1


@pytest.mark.django_db
def test_komunikat_o_cudzej_obcej_jednostce(obce, uczelnia1, admin_user):
    obca1, obca2 = obce
    session = baker.make(ImportSession, created_by=admin_user, uczelnia=uczelnia1)
    baker.make(
        ImportedAuthor,
        session=session,
        order=0,
        matched_autor=baker.make(Autor, nazwisko="Siedlar", imiona="Maciej"),
        matched_jednostka=obca2,
        match_status=ImportedAuthor.MatchStatus.AUTO_EXACT,
    )

    with pytest.raises(ValidationError) as e:
        waliduj_afiliacje_sesji(session)

    assert "jednostkę obcą innej uczelni" in str(e.value)
    assert str(obca1) in str(e.value)
