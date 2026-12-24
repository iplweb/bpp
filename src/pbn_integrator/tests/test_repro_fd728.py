"""FD 728: autor zatrudniony w uczelni wg PBN/POL-on, a w BPP „spoza uczelni”.

PBN podaje zatrudnienie tylko na poziomie uczelni. Autor utworzony z PBN
(kreator importu, importer autorów PBN) nie dostawał żadnej jednostki —
teraz trafia do jednostki domyślnej uczelni.
"""

from datetime import date
from io import StringIO

import pytest
from django.core.management import call_command
from model_bakery import baker

from bpp.models import Autor, Autor_Jednostka, Jednostka, Uczelnia
from pbn_api.models import Institution, Scientist
from pbn_integrator.utils.jednostka_domyslna import jednostka_domyslna_uczelni
from pbn_integrator.utils.scientists import utworz_wpis_dla_jednego_autora

KOMENDA = "przypisz_autorow_pbn_do_jednostki_domyslnej"


@pytest.fixture
def uczelnia_pbn(db):
    uczelnia = baker.make(
        Uczelnia, skrot="UX", pbn_uid=baker.make(Institution, mongoId="inst-ux")
    )
    uczelnia.obca_jednostka = baker.make(
        Jednostka,
        uczelnia=uczelnia,
        nazwa="Obca jednostka UX",
        skupia_pracownikow=False,
    )
    uczelnia.save()
    return uczelnia


@pytest.fixture
def jednostka_domyslna(uczelnia_pbn):
    return baker.make(
        Jednostka, uczelnia=uczelnia_pbn, nazwa="Jednostka Domyślna UX", skrot="JDUX"
    )


def _naukowiec(
    mongo_id, institution_id="inst-ux", od="2024-10-30", do=None, starsza=False
):
    zatrudnienia = []
    if institution_id:
        zatrudnienie = {"institutionId": institution_id, "from": od}
        if do:
            zatrudnienie["to"] = do
        zatrudnienia = [zatrudnienie]
    biezaca = {
        "current": True,
        "object": {
            "name": "Paulina",
            "lastName": "Tomsia",
            "currentEmployments": zatrudnienia,
        },
    }
    versions = [biezaca]
    if starsza:
        # Bieżąca wersja nie musi być pierwsza na liście.
        versions = [{"current": False, "object": {"name": "P"}}, biezaca]
    return baker.make(
        Scientist,
        mongoId=mongo_id,
        from_institution_api=True,
        status="ACTIVE",
        versions=versions,
    )


def test_import_z_pbn_przypisuje_do_jednostki_domyslnej(jednostka_domyslna):
    autor = utworz_wpis_dla_jednego_autora(_naukowiec("s1"))

    aj = Autor_Jednostka.objects.get(autor=autor)
    assert aj.jednostka == jednostka_domyslna
    assert aj.rozpoczal_prace == date(2024, 10, 30)


def test_import_z_pbn_bez_zatrudnienia_w_uczelni_bez_jednostki(jednostka_domyslna):
    autor = utworz_wpis_dla_jednego_autora(_naukowiec("s2", institution_id="inne"))

    assert not Autor_Jednostka.objects.filter(autor=autor).exists()


def test_brak_jednoznacznej_jednostki_domyslnej(uczelnia_pbn):
    for wydzial in ("A", "B"):
        baker.make(
            Jednostka, uczelnia=uczelnia_pbn, nazwa=f"Jednostka Domyślna - {wydzial}"
        )
    assert jednostka_domyslna_uczelni(uczelnia_pbn) is None

    autor = utworz_wpis_dla_jednego_autora(_naukowiec("s3"))
    assert not Autor_Jednostka.objects.filter(autor=autor).exists()


def _autor(naukowiec, *jednostki, zakonczyl=None):
    autor = baker.make(Autor, nazwisko="Tomsia", imiona="Paulina", pbn_uid=naukowiec)
    for jednostka in jednostki:
        Autor_Jednostka.objects.create(
            autor=autor, jednostka=jednostka, zakonczyl_prace=zakonczyl
        )
    return autor


def test_komenda_podglad_niczego_nie_zapisuje(jednostka_domyslna):
    autor = _autor(_naukowiec("s4"))
    out = StringIO()

    call_command(KOMENDA, stdout=out)

    assert not Autor_Jednostka.objects.filter(autor=autor).exists()
    assert "podgląd" in out.getvalue()
    assert "UX: 1" in out.getvalue()


def test_komenda_wykonaj(uczelnia_pbn, jednostka_domyslna):
    tylko_obca = _autor(_naukowiec("s5"), uczelnia_pbn.obca_jednostka)
    bez_jednostki = _autor(_naukowiec("s6"))
    wydzial = baker.make(Jednostka, uczelnia=uczelnia_pbn, nazwa="Wydział Prawa")
    byly_pracownik = _autor(_naukowiec("s7"), wydzial, zakonczyl=date(2020, 1, 1))
    spoza = _autor(_naukowiec("s8", institution_id="inne"))

    call_command(KOMENDA, "--wykonaj", stdout=StringIO())

    for autor in (tylko_obca, bez_jednostki):
        assert Autor_Jednostka.objects.filter(
            autor=autor, jednostka=jednostka_domyslna
        ).exists()
    for autor in (byly_pracownik, spoza):
        assert not Autor_Jednostka.objects.filter(
            autor=autor, jednostka=jednostka_domyslna
        ).exists()

    # Drugie uruchomienie niczego już nie dokłada.
    out = StringIO()
    call_command(KOMENDA, "--wykonaj", stdout=out)
    assert "nikogo" in out.getvalue()


def test_importer_autorow_pbn_dane_zatrudnienia(rf, jednostka_domyslna):
    from importer_autorow_pbn.views import ImporterAutorowPBNView

    view = ImporterAutorowPBNView()
    view.request = rf.get("/")

    dane = view._get_employment_data(_naukowiec("s9"))

    assert dane == {"jednostka_id": jednostka_domyslna.pk, "od": "2024-10-30"}


def test_import_z_pbn_historia_i_aktualna_jednostka(jednostka_domyslna):
    from reversion.models import Version

    autor = utworz_wpis_dla_jednego_autora(_naukowiec("s10", do="2027-06-30"))

    aj = Autor_Jednostka.objects.get(autor=autor)
    assert aj.zakonczyl_prace == date(2027, 6, 30)
    assert autor.aktualna_jednostka == jednostka_domyslna
    pierwsza = Version.objects.get_for_object(autor).last()
    assert pierwsza.field_dict["aktualna_jednostka_id"] == jednostka_domyslna.pk


@pytest.fixture
def druga_uczelnia(db):
    uczelnia = baker.make(
        Uczelnia, skrot="UY", pbn_uid=baker.make(Institution, mongoId="inst-uy")
    )
    jednostka = baker.make(
        Jednostka, uczelnia=uczelnia, nazwa="Jednostka Domyślna UY", skrot="JDUY"
    )
    return uczelnia, jednostka


def test_komenda_uczelnia_i_wersja_nie_pierwsza(jednostka_domyslna, druga_uczelnia):
    _, jednostka_uy = druga_uczelnia
    w_ux = _autor(_naukowiec("s11", starsza=True))
    w_uy = _autor(_naukowiec("s12", institution_id="inst-uy"))

    call_command(KOMENDA, "--uczelnia", "UX", "--wykonaj", stdout=StringIO())

    assert Autor_Jednostka.objects.filter(
        autor=w_ux, jednostka=jednostka_domyslna
    ).exists()
    assert not Autor_Jednostka.objects.filter(autor=w_uy).exists()

    call_command(KOMENDA, "--wykonaj", stdout=StringIO())
    assert Autor_Jednostka.objects.filter(autor=w_uy, jednostka=jednostka_uy).exists()


def test_komenda_pokazuje_zmiane_aktualnej_jednostki(
    jednostka_domyslna, druga_uczelnia
):
    uczelnia_uy, _ = druga_uczelnia
    wydzial_uy = baker.make(Jednostka, uczelnia=uczelnia_uy, nazwa="Wydział UY")
    autor = _autor(_naukowiec("s13"))
    Autor_Jednostka.objects.create(
        autor=autor, jednostka=wydzial_uy, rozpoczal_prace=date(2020, 1, 1)
    )
    out = StringIO()

    call_command(KOMENDA, stdout=out)

    assert f"aktualna jednostka: {wydzial_uy.skrot} → JDUX" in out.getvalue()
    autor.refresh_from_db()
    assert autor.aktualna_jednostka == wydzial_uy  # podgląd wycofany


def test_komenda_bez_uczelni_z_pbn_uid(db):
    baker.make(Autor)
    out = StringIO()

    call_command(KOMENDA, stdout=out)

    assert "Żadna uczelnia" in out.getvalue()
