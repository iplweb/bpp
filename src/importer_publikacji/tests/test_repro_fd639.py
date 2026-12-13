"""FD#639: mapowanie typów CrossRef na BPP podpowiada też typ MNiSW.

Zgłoszenie (z ekranu „Mapowania typów CrossRef na BPP"): „Dodanie mapowania
typu MNiSW ułatwiłoby import". Mapowanie pozwalało przypisać typowi CrossRef
(np. ``journal-article``) tylko charakter formalny i rodzaj rekordu, więc
„Typ MNiSW" operator wybierał ręcznie przy każdym imporcie.

Teraz wiersz mapowania ma pole „Typ MNiSW"; importer publikacji ustawia je
w sesji (krok „Weryfikacja"), a „Pobierz z CrossRef" w adminie — w formularzu
nowego rekordu. Puste pole = zachowanie jak dotąd (typ wybiera operator).
"""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Crossref_Mapper, Typ_KBN
from crossref_bpp.admin.helpers import convert_crossref_to_changeform_initial_data
from importer_publikacji.models import ImportSession
from importer_publikacji.providers.bibtex import BibTeXProvider
from importer_publikacji.tasks import _auto_match_type_and_language
from importer_publikacji.views.helpers import _get_crossref_mapper
from importer_publikacji.views.steps import _verify_context

BIBTEX_ARTICLE = """@article{Kowalska2026Artykul,
  author  = {Kowalska, Anna},
  title   = {Artykuł przykładowy},
  journal = {Przegląd Przykładowy},
  year    = {2026},
  volume  = {12},
  pages   = {1--10}
}
"""


@pytest.fixture
def typ_po(db):
    return baker.make(Typ_KBN, nazwa="Praca oryginalna FD639", skrot="PO639")


def _ustaw_typ_kbn(typ_crossref, typ_kbn):
    mapper = _get_crossref_mapper(typ_crossref)
    mapper.typ_kbn_bpp = typ_kbn
    mapper.save()
    return mapper


def _sesja_z_bibtex(importer_user, bibtex):
    result = BibTeXProvider().fetch(bibtex)
    session = ImportSession(
        created_by=importer_user,
        provider_name="BibTeX",
        identifier=bibtex,
        raw_data=result.raw_data,
        normalized_data={
            "title": result.title,
            "year": result.year,
            "publication_type": result.publication_type,
        },
    )
    _auto_match_type_and_language(session, result)
    session.save()
    return session


@pytest.mark.django_db
def test_import_ustawia_typ_mnisw_z_mapowania(importer_user, typ_po):
    """Sedno zgłoszenia: typ MNiSW z mapowania trafia do sesji importu."""
    _ustaw_typ_kbn("journal-article", typ_po)

    session = _sesja_z_bibtex(importer_user, BIBTEX_ARTICLE)

    assert session.typ_kbn == typ_po


@pytest.mark.django_db
def test_weryfikacja_podpowiada_typ_mnisw(importer_user, typ_po, rf):
    """Krok „Weryfikacja" (także dla sesji pobranej przed ustawieniem
    mapowania) ma „Typ MNiSW" wybrany z mapowania i o tym informuje."""
    _ustaw_typ_kbn("journal-article", typ_po)
    session = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="BibTeX",
        identifier=BIBTEX_ARTICLE,
        raw_data={"bibtex_type": "article"},
        normalized_data={
            "title": "x",
            "year": 2026,
            "publication_type": "journal-article",
        },
    )
    request = rf.get("/")
    request.user = importer_user

    ctx = _verify_context(request, session)

    assert ctx["form"].initial["typ_kbn"] == typ_po.pk
    assert ctx["auto_typ_kbn"] == typ_po


@pytest.mark.django_db
def test_weryfikacja_html_pokazuje_typ_mnisw(importer_client, importer_user, typ_po):
    _ustaw_typ_kbn("journal-article", typ_po)
    session = _sesja_z_bibtex(importer_user, BIBTEX_ARTICLE)
    url = reverse("importer_publikacji:klasyfikacja", kwargs={"session_id": session.pk})

    html = importer_client.get(url).content.decode()

    assert "typ MNiSW <strong>Praca oryginalna FD639</strong>" in html


@pytest.mark.django_db
def test_pobierz_z_crossref_w_adminie_ustawia_typ_mnisw(typ_po):
    """„Pobierz z CrossRef" (dodawanie rekordu w adminie) — ta sama podpowiedź."""
    _ustaw_typ_kbn("journal-article", typ_po)

    ret = convert_crossref_to_changeform_initial_data({"type": "journal-article"})

    assert ret["typ_kbn"] == typ_po.pk


@pytest.mark.django_db
def test_admin_mapowania_ma_kolumne_typ_mnisw(admin_client, typ_po):
    _ustaw_typ_kbn("journal-article", typ_po)

    html = admin_client.get("/admin/bpp/crossref_mapper/").content.decode()

    assert "Typ MNiSW" in html
    assert "Praca oryginalna FD639" in html


# --- Strażnicy: zachowanie, które ma się NIE zmienić ---------------------------


@pytest.mark.django_db
def test_bez_typu_w_mapowaniu_typ_mnisw_pusty(importer_user, rf):
    """Puste pole w mapowaniu = jak dotąd, typ MNiSW wybiera operator."""
    _ustaw_typ_kbn("journal-article", None)

    session = _sesja_z_bibtex(importer_user, BIBTEX_ARTICLE)
    request = rf.get("/")
    request.user = importer_user
    ctx = _verify_context(request, session)

    assert session.typ_kbn is None
    assert ctx["form"].initial["typ_kbn"] is None
    assert ctx["auto_typ_kbn"] is None
    assert (
        convert_crossref_to_changeform_initial_data({"type": "journal-article"})[
            "typ_kbn"
        ]
        is None
    )


@pytest.mark.django_db
def test_wybor_operatora_nie_jest_nadpisywany(importer_user, typ_po, rf):
    """Typ MNiSW zapisany w sesji (wybrany przez operatora) wygrywa
    z mapowaniem."""
    _ustaw_typ_kbn("journal-article", typ_po)
    inny = baker.make(Typ_KBN, nazwa="Inny typ FD639", skrot="IN639")
    session = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="BibTeX",
        identifier=BIBTEX_ARTICLE,
        raw_data={"bibtex_type": "article"},
        normalized_data={"publication_type": "journal-article"},
        typ_kbn=inny,
    )
    request = rf.get("/")
    request.user = importer_user

    assert _verify_context(request, session)["form"].initial["typ_kbn"] == inny.pk


@pytest.mark.django_db
def test_usuniecie_typu_mnisw_nie_kasuje_mapowania(typ_po):
    mapper = _ustaw_typ_kbn("journal-article", typ_po)

    typ_po.delete()

    mapper.refresh_from_db()
    assert mapper.typ_kbn_bpp is None
    assert Crossref_Mapper.objects.filter(pk=mapper.pk).exists()


@pytest.mark.django_db
def test_nieznany_typ_crossref_bez_typu_mnisw():
    ret = convert_crossref_to_changeform_initial_data({"type": "nieznany-typ"})
    assert ret["typ_kbn"] is None
