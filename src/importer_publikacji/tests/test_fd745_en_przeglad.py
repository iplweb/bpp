"""FD 745: kroki importera (dane pracy, klasyfikacja, punktacja, przegląd,
utworzenie pracy) po angielsku.

Wersja polska (domyślna) ma zostać po polsku.
"""

import pytest
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import translation
from model_bakery import baker

from bpp.models import Wydawnictwo_Ciagle
from importer_publikacji import openaccess_pbn
from importer_publikacji.models import ImportSession
from importer_publikacji.porzadkowanie import MAX_AUTOROW, ZbytDuzoDanych

DANE = {
    "title": "Praca z importu",
    "year": 2024,
    "doi": "10.1234/fd745",
    "license_url": "https://example.com/licencja",
    "dostep_dnia": "2024-05-01",
    "abstract": "Streszczenie pracy",
}


def _sesja(user, status, praca=None):
    kw = {}
    if praca is not None:
        kw["created_record_content_type"] = ContentType.objects.get_for_model(praca)
        kw["created_record_id"] = praca.pk
    return baker.make(
        ImportSession,
        created_by=user,
        status=status,
        provider_name="BibTeX",
        normalized_data=dict(DANE),
        raw_data={},
        matched_data={},
        **kw,
    )


def _pobierz(client, nazwa, session, jezyk):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    url = reverse(f"importer_publikacji:{nazwa}", args=[session.pk])
    odpowiedz = client.get(url)
    assert odpowiedz.status_code == 200, url
    return odpowiedz.content.decode("utf-8")


KROKI = {
    "verify": (
        # (angielski, polski)
        ("Work data", "Dane pracy"),
        ("Data from BibTeX", "Dane z BibTeX"),
        ("Licence", "Licencja"),
        ("Accessed on", "Dostęp dnia"),
        ("(paid access — no Creative Commons licence)", "(płatny dostęp"),
        (">Show</summary>", ">Pokaż</summary>"),
        ("Next", "Dalej"),
        ("Processing...", "Przetwarzanie..."),
    ),
    "klasyfikacja": (
        ("Publication classification", "Klasyfikacja publikacji"),
        (
            "* required fields (for journal articles and books or chapters)",
            "* pola wymagane (dla wydawnictwa ciągłego/zwartego)",
        ),
        ("Next", "Dalej"),
    ),
    "punktacja": (
        ('<span class="fi-graph-bar"></span> Scoring', "Punktacja"),
        ("Source:", "Źródło:"),
        ("— none —", "— brak —"),
        ("No source score data for 2024.", "Brak danych punktacji źródła za 2024."),
        ("MNiSW points", "Punkty MNiSW"),
    ),
    "review": (
        ("Final review", "Przegląd końcowy"),
        ("Publication data", "Dane publikacji"),
        ("Record type", "Typ rekordu"),
        ("Journal article", "Wydawnictwo ciągłe"),
        ("none — the record will not be linked to PBN", "nie zostanie powiązany"),
        ("choose a counterpart", "wskaż odpowiednik"),
        ("will not be saved in the record", "nie zostanie zapisana w rekordzie"),
        ("Create work", "Utwórz pracę"),
        ("Creating the publication record...", "Tworzenie rekordu publikacji..."),
    ),
}


@pytest.mark.django_db
@pytest.mark.parametrize("krok", list(KROKI))
def test_krok_po_angielsku(importer_user, importer_client, krok):
    session = _sesja(importer_user, ImportSession.Status.REVIEW)
    html = _pobierz(importer_client, krok, session, "en")
    for angielski, polski in KROKI[krok]:
        assert angielski in html, angielski
        assert polski not in html, polski


@pytest.mark.django_db
@pytest.mark.parametrize("krok", list(KROKI))
def test_krok_po_polsku_bez_zmian(importer_user, importer_client, krok):
    session = _sesja(importer_user, ImportSession.Status.REVIEW)
    html = _pobierz(importer_client, krok, session, "pl")
    for _angielski, polski in KROKI[krok]:
        assert polski in html, polski


@pytest.mark.django_db
def test_przeglad_datatables_bez_polskiego_pliku_po_angielsku(
    importer_user, importer_client
):
    session = _sesja(importer_user, ImportSession.Status.REVIEW)
    baker.make(
        "importer_publikacji.ImportedAuthor",
        session=session,
        order=0,
        matched_autor=baker.make("bpp.Autor"),
    )
    en = _pobierz(importer_client, "review", session, "en")
    assert "bpp/js/Polish" not in en
    assert 'data-tekst-wszystkie="All"' in en
    assert "Authors to assign (1)" in en

    pl = _pobierz(importer_client, "review", session, "pl")
    assert "bpp/js/Polish" in pl
    assert 'data-tekst-wszystkie="Wszystkie"' in pl
    assert "Autorzy do przypisania (1)" in pl


@pytest.fixture
def praca(db):
    return baker.make(Wydawnictwo_Ciagle, tytul_oryginalny="Praca z importu")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "jezyk,teksty",
    [
        (
            "en",
            (
                "The publication has been created",
                "has been created successfully.",
                "Edit in the editing module",
                "Show in BPP",
                "Create work again…",
                "Import another publication",
            ),
        ),
        (
            "pl",
            (
                "Publikacja została utworzona",
                "został pomyślnie utworzony.",
                "Edytuj w module redagowania",
                "Pokaż w BPP",
                "Utwórz pracę ponownie…",
                "Importuj kolejną publikację",
            ),
        ),
    ],
)
def test_ekran_utworzenia(importer_user, importer_client, praca, jezyk, teksty):
    session = _sesja(importer_user, ImportSession.Status.COMPLETED, praca)
    html = _pobierz(importer_client, "done", session, jezyk)
    for tekst in teksty:
        assert tekst in html, tekst
    if jezyk == "en":
        assert "Publikacja została utworzona" not in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    "jezyk,teksty",
    [
        (
            "en",
            (
                "This session has already created a work",
                "This import session created the work",
                "The work is still in BPP",
                "Create it again from this session's data?",
                "Create work again",
            ),
        ),
        (
            "pl",
            (
                "Ta sesja utworzyła już pracę",
                "Z tej sesji importu utworzono pracę",
                "Praca nadal jest w BPP",
                "Utworzyć ją ponownie z danych tej sesji?",
                "Utwórz pracę ponownie",
            ),
        ),
    ],
)
def test_ponowne_utworzenie(importer_user, importer_client, praca, jezyk, teksty):
    session = _sesja(importer_user, ImportSession.Status.COMPLETED, praca)
    html = _pobierz(importer_client, "create-again", session, jezyk)
    for tekst in teksty:
        assert tekst in html, tekst


def test_komunikaty_python_po_angielsku():
    from importer_publikacji.porzadkowanie import uporzadkuj_wynik

    class Wynik:
        title = "x"
        year = 2024
        authors = [{"family": "A"}] * (MAX_AUTOROW + 1)
        keywords = []
        raw_data = {}
        extra = {}

    for pole in ("doi", "issn", "e_issn", "isbn", "e_isbn", "url", "license_url"):
        setattr(Wynik, pole, None)

    with translation.override("en"):
        with pytest.raises(ZbytDuzoDanych, match="the importer accepts at most"):
            uporzadkuj_wynik(Wynik())
        assert str(openaccess_pbn.ETYKIETY["data"]) == "Release date"

    with translation.override("pl"):
        with pytest.raises(ZbytDuzoDanych, match="importer przyjmuje najwyżej"):
            uporzadkuj_wynik(Wynik())
        assert str(openaccess_pbn.ETYKIETY["data"]) == "Data udostępnienia"


@pytest.mark.django_db
def test_brak_roku_po_angielsku(importer_user):
    from importer_publikacji.views.publikacja import _create_publication

    session = _sesja(importer_user, ImportSession.Status.REVIEW)
    session.normalized_data = {"title": "Bez roku"}
    session.save()
    with translation.override("en"), pytest.raises(ValidationError) as blad:
        _create_publication(session, importer_user)
    assert "The source data has no publication year" in " ".join(blad.value.messages)
