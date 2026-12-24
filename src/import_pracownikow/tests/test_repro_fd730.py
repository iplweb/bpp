"""FD 730: „Przepnij prace” w imporcie pracowników nie może przenosić afiliacji
z jednostki INNEJ uczelni federacji.

Scenariusz: autor zatrudniony w dwóch uczelniach jednej bazy (np. UAFM i Vizja)
ma aktualną jednostkę w UAFM. Import pracowników Vizji z zaznaczonym
„Przepnij prace” przenosił jego prace afiliowane w UAFM do jednostki Vizji.
Teraz przepięcie idzie tylko z jednostek uczelni importu — w podglądzie, przy
przełączniku, w akcji zbiorczej i w integracji (ten sam warunek).
"""

import pytest
from django.urls import reverse
from liveops.testing import MockProgress
from model_bakery import baker

from bpp.models import (
    Autor,
    Jednostka,
    Uczelnia,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Autor,
)
from import_pracownikow.models import (
    ImportPracownikow,
    ImportPracownikowRow,
    wiersz_kwalifikuje_do_przepiecia,
)
from import_pracownikow.pipeline.integrate import integruj
from przemapuj_prace_autora.models import PrzemapoaniePracAutora


def _autor_z_praca(jednostka_aktualna):
    autor = baker.make(Autor, nazwisko="Kluz", imiona="Maciej")
    autor.dodaj_jednostke(jednostka_aktualna)
    autor.refresh_from_db()
    assert autor.aktualna_jednostka_id == jednostka_aktualna.pk
    wc = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Art", rok=2023)
    praca = baker.make(
        Wydawnictwo_Ciagle_Autor, rekord=wc, autor=autor, jednostka=jednostka_aktualna
    )
    return autor, praca


def _federacja():
    """Dwie uczelnie w jednej bazie: uczelnia importu i „inna”."""
    uczelnia_importu = baker.make(Uczelnia, nazwa="Vizja", skrot="VIZ")
    inna = baker.make(Uczelnia, nazwa="UAFM", skrot="UAFM")
    return uczelnia_importu, inna


def _integruj_wiersz(owner, uczelnia_importu, autor, jednostka):
    imp = baker.make(
        ImportPracownikow,
        owner=owner,
        uczelnia=uczelnia_importu,
        stan=ImportPracownikow.STAN_ZATWIERDZONY,
    )
    row = ImportPracownikowRow.objects.create(
        parent=imp,
        autor=autor,
        jednostka=jednostka,
        zmiany_potrzebne=False,
        przepnij_prace=True,
    )
    p = MockProgress(imp)
    integruj(imp, p)
    row.refresh_from_db()
    return p, row


@pytest.mark.django_db
def test_commit_nie_przepina_prac_z_jednostki_innej_uczelni(admin_user):
    # Odtworzenie FD 730: na starym kodzie praca z UAFM lądowała w Vizji.
    vizja, uafm = _federacja()
    jednostka_uafm = baker.make(Jednostka, nazwa="Wydział UAFM", uczelnia=uafm)
    jednostka_vizji = baker.make(Jednostka, nazwa="Wydział Vizji", uczelnia=vizja)
    autor, praca = _autor_z_praca(jednostka_uafm)

    p, row = _integruj_wiersz(admin_user, vizja, autor, jednostka_vizji)

    praca.refresh_from_db()
    assert praca.jednostka_id == jednostka_uafm.pk
    assert not PrzemapoaniePracAutora.objects.filter(autor=autor).exists()
    assert p.result_context["przepieto_wierszy"] == 0
    assert "innej uczelni" in row.log_zmian["przepiecie_pominiete"]


@pytest.mark.django_db
def test_commit_przepina_w_obrebie_uczelni_importu(admin_user):
    # Strażnik: stara jednostka z uczelni importu — przepięcie jak dotąd.
    vizja, _uafm = _federacja()
    stara = baker.make(Jednostka, nazwa="Stara Vizji", uczelnia=vizja)
    nowa = baker.make(Jednostka, nazwa="Nowa Vizji", uczelnia=vizja)
    autor, praca = _autor_z_praca(stara)

    p, row = _integruj_wiersz(admin_user, vizja, autor, nowa)

    praca.refresh_from_db()
    assert praca.jednostka_id == nowa.pk
    assert p.result_context["przepieto_wierszy"] == 1
    assert "przepiecie" in row.log_zmian


@pytest.mark.django_db
def test_commit_bez_ustalonej_uczelni_przepina_jak_dotad(admin_user):
    # Strażnik: uczelnia importu nieustalona (``uczelnia_do_integracji`` → None,
    # >1 uczelnia i import bez uczelni) — warunek uczelni się nie stosuje.
    vizja, uafm = _federacja()
    stara = baker.make(Jednostka, uczelnia=uafm)
    nowa = baker.make(Jednostka, uczelnia=vizja)
    autor, praca = _autor_z_praca(stara)

    p, _row = _integruj_wiersz(admin_user, None, autor, nowa)

    praca.refresh_from_db()
    assert praca.jednostka_id == nowa.pk
    assert p.result_context["przepieto_wierszy"] == 1


@pytest.mark.django_db
def test_jednostki_innej_uczelni():
    vizja, uafm = _federacja()
    j_vizji = baker.make(Jednostka, uczelnia=vizja)
    j_uafm = baker.make(Jednostka, uczelnia=uafm)
    imp = baker.make(ImportPracownikow, uczelnia=vizja)
    assert imp.jednostki_innej_uczelni([j_vizji.pk, j_uafm.pk, None]) == {j_uafm.pk}
    assert imp.jednostki_innej_uczelni([]) == set()

    imp_bez = baker.make(ImportPracownikow, uczelnia=None)
    assert imp_bez.jednostki_innej_uczelni([j_uafm.pk]) == set()


def test_wiersz_kwalifikuje_odrzuca_jednostke_innej_uczelni():
    assert (
        wiersz_kwalifikuje_do_przepiecia(1, 10, 20, set(), jednostki_innej_uczelni={10})
        is False
    )
    assert (
        wiersz_kwalifikuje_do_przepiecia(1, 10, 20, set(), jednostki_innej_uczelni={30})
        is True
    )


# --- podgląd (widoki) --------------------------------------------------------


def _import_w_podgladzie(admin_user, uczelnia_importu, autor, jednostka):
    imp = baker.make(
        ImportPracownikow,
        owner=admin_user,
        uczelnia=uczelnia_importu,
        stan=ImportPracownikow.STAN_PRZEANALIZOWANY,
        przepnij_wszystkie_prace=True,
    )
    row = ImportPracownikowRow.objects.create(
        parent=imp,
        autor=autor,
        jednostka=jednostka,
        zmiany_potrzebne=False,
        dane_z_xls={"__xls_loc_sheet__": 0, "__xls_loc_row__": 0},
    )
    ImportPracownikow.objects.filter(pk=imp.pk).update(finished_successfully=True)
    return imp, row


@pytest.fixture
def jednostki_federacji(uczelnia):
    """``uczelnia`` = bieżąca uczelnia requestu (i uczelnia importu)."""
    inna = baker.make(Uczelnia, nazwa="Inna Uczelnia Federacji", skrot="IUF")
    jednostka_innej = baker.make(Jednostka, nazwa="Wydział Obcy", uczelnia=inna)
    jednostka_importu = baker.make(Jednostka, nazwa="Wydział Swój", uczelnia=uczelnia)
    return jednostka_innej, jednostka_importu


@pytest.mark.django_db
def test_podglad_pokazuje_informacje_o_innej_uczelni(
    admin_client, admin_user, uczelnia, jednostki_federacji
):
    jednostka_innej, jednostka_importu = jednostki_federacji
    autor, _praca = _autor_z_praca(jednostka_innej)
    imp, _row = _import_w_podgladzie(admin_user, uczelnia, autor, jednostka_importu)

    url = reverse("import_pracownikow:importpracownikow-results", kwargs={"pk": imp.pk})
    content = admin_client.get(url).content.decode("utf-8")

    assert 'name="przepnij_prace"' not in content
    assert "należy do innej uczelni" in content
    assert "Inna Uczelnia Federacji" in content


@pytest.mark.django_db
def test_toggle_odrzuca_jednostke_innej_uczelni(
    admin_client, admin_user, uczelnia, jednostki_federacji
):
    jednostka_innej, jednostka_importu = jednostki_federacji
    autor, _praca = _autor_z_praca(jednostka_innej)
    imp, row = _import_w_podgladzie(admin_user, uczelnia, autor, jednostka_importu)

    url = reverse(
        "import_pracownikow:przepnij-prace",
        kwargs={"pk": imp.pk, "row_pk": row.pk},
    )
    resp = admin_client.post(url, {"przepnij_prace": "on"})
    assert resp.status_code == 400
    row.refresh_from_db()
    assert row.przepnij_prace is False


@pytest.mark.django_db
def test_bulk_pomija_jednostke_innej_uczelni(
    admin_client, admin_user, uczelnia, jednostki_federacji
):
    jednostka_innej, jednostka_importu = jednostki_federacji
    autor_obcy, _ = _autor_z_praca(jednostka_innej)
    imp, row_obcy = _import_w_podgladzie(
        admin_user, uczelnia, autor_obcy, jednostka_importu
    )
    # Strażnik: wiersz ze starą jednostką uczelni importu nadal się zaznacza.
    stara_swoja = baker.make(Jednostka, nazwa="Stara Swoja", uczelnia=uczelnia)
    autor_swoj = baker.make(Autor, nazwisko="Nowak", imiona="Anna")
    autor_swoj.dodaj_jednostke(stara_swoja)
    row_swoj = ImportPracownikowRow.objects.create(
        parent=imp,
        autor=autor_swoj,
        jednostka=jednostka_importu,
        zmiany_potrzebne=False,
    )

    url = reverse("import_pracownikow:zaznacz-przepiecia", kwargs={"pk": imp.pk})
    assert admin_client.post(url).status_code == 302

    row_obcy.refresh_from_db()
    row_swoj.refresh_from_db()
    assert row_obcy.przepnij_prace is False
    assert row_swoj.przepnij_prace is True


@pytest.mark.django_db
def test_analiza_nie_pre_zaznacza_przepiecia_z_innej_uczelni(
    admin_client, admin_user, uczelnia, jednostki_federacji
):
    # „Przepnij wszystkie” na starcie: analiza nie zaznacza wiersza, którego
    # aktualna jednostka jest z innej uczelni (podgląd nie daje go odznaczyć).
    from django.core.files.uploadedfile import SimpleUploadedFile

    from bpp.models import Autor_Jednostka, Tytul

    jednostka_innej, jednostka_importu = jednostki_federacji
    Tytul.objects.get_or_create(skrot="dr", defaults={"nazwa": "doktor"})
    autor = baker.make(Autor, nazwisko="Zielinski", imiona="Adam")
    baker.make(Autor_Jednostka, autor=autor, jednostka=jednostka_innej)
    autor.refresh_from_db()
    assert autor.aktualna_jednostka_id == jednostka_innej.pk

    csv = f"Osoba;Nazwa jednostki\ndr Adam Zielinski;{jednostka_importu.nazwa}\n"
    imp = ImportPracownikow(
        owner=admin_user,
        uczelnia=uczelnia,
        stan=ImportPracownikow.STAN_UTWORZONY,
        przepnij_wszystkie_prace=True,
    )
    imp.plik_xls = SimpleUploadedFile("p.csv", csv.encode())
    imp.save()
    resp = admin_client.post(
        reverse("import_pracownikow:mapowanie", kwargs={"pk": imp.pk}),
        {
            "kol__osoba": "osoba_sklejona",
            "kol__nazwa_jednostki": "nazwa_jednostki",
            "zapisz_profil": False,
            "nazwa_profilu": "",
        },
    )
    assert resp.status_code == 302
    row = imp.importpracownikowrow_set.get()
    assert row.autor_id == autor.pk
    assert row.jednostka_id == jednostka_importu.pk
    assert row.przepnij_prace is False
