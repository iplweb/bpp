"""Zgłoszenie zaczęte od pliku PDF (zalogowany, GROBID włączony).

Pierwszy ekran „Masz plik PDF pracy?”, odczyt pliku (``pdf-start``),
rozpoznanie rodzaju i formy dostępu (``rozpoznanie``) i ekran „Sprawdź
dane”, a potem zwykłe kroki kreatora z danymi z pliku.
"""

from unittest.mock import patch

import pytest
import requests
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from model_bakery import baker

from import_common.grobid import MetadanePdf, OsobaPdf, parsuj_tei
from import_common.tests.grobid_tei_przyklad import PDF_BAJTY, TEI_ARTYKUL
from importer_publikacji.providers import FetchedPublication
from zglos_publikacje import const
from zglos_publikacje.models import Zgloszenie_Publikacji
from zglos_publikacje.pdf_metadane import KLUCZ_LICZNIKA, LIMIT_ODCZYTOW_NA_SESJE
from zglos_publikacje.rozpoznanie import doi_po_tytule, rodzaj_z_typu, rozpoznaj

URL_KREATORA = "zglos_publikacje:nowe_zgloszenie"
URL_START = "zglos_publikacje:pdf-start"
CURRENT_STEP = "zgloszenie__publikacji_wizard-current_step"
KLUCZ_KREATORA = "wizard_zgloszenie__publikacji_wizard"
GROBID = "zglos_publikacje.pdf_metadane.metadane_z_pdf"
CROSSREF = "importer_publikacji.zrodla._pobierz_z_crossref"
SZUKAJ_CROSSREF = "zglos_publikacje.rozpoznanie._szukaj_w_crossref"
CC_BY = "https://creativecommons.org/licenses/by/4.0/"


@pytest.fixture
def grobid(settings, tmp_path):
    settings.GROBID_URL = "http://grobid:8070"
    settings.ZGLOS_CAPTCHA_ENABLED = False
    settings.MEDIA_ROOT = str(tmp_path)


@pytest.fixture
def zalogowany(client, normal_django_user):
    normal_django_user.email = "test@test.pl"
    normal_django_user.save()
    client.force_login(normal_django_user)


@pytest.fixture(autouse=True)
def bez_sieci():
    """PBN bez konfiguracji, CrossRef nie zna DOI ani tytułu."""
    with (
        patch(
            "importer_publikacji.providers.pbn._get_pbn_client",
            side_effect=ValueError("Brak konfiguracji PBN"),
        ),
        patch(CROSSREF, return_value=None),
        patch(SZUKAJ_CROSSREF, return_value=[]),
    ):
        yield


def _z_crossref(**kw):
    dane = {
        "raw_data": {},
        "title": "Tytuł z CrossRef",
        "doi": "10.1234/test.2023.001",
        "year": 2023,
        "publication_type": "journal-article",
        "license_url": CC_BY,
    }
    dane.update(kw)
    return FetchedPublication(**dane)


@pytest.fixture
def kowalski_uczelni(autor_jan_kowalski, aktualna_jednostka):
    autor_jan_kowalski.aktualna_jednostka = aktualna_jednostka
    autor_jan_kowalski.save()
    return autor_jan_kowalski


def _publikacja(**kw):
    dane = {"raw_data": {}, "title": "Tytuł"}
    dane.update(kw)
    return FetchedPublication(**dane)


# --- Mapowanie typów CrossRef i licencji ---------------------------------------


@pytest.mark.parametrize(
    "typ,rodzaj",
    [
        ("journal-article", "ARTYKUL"),
        ("book", "MONOGRAFIA"),
        ("monograph", "MONOGRAFIA"),
        ("edited-book", "MONOGRAFIA"),
        ("book-chapter", "ROZDZIAL"),
        ("book-part", "ROZDZIAL"),
        ("dissertation", "POZOSTALE"),
        ("posted-content", "POZOSTALE"),
        ("nieznany-typ", None),
        (None, None),
    ],
)
def test_rodzaj_z_typu(typ, rodzaj):
    assert rodzaj_z_typu(typ) == rodzaj


@pytest.mark.parametrize(
    "issn,isbn,rodzaj",
    [
        (None, "978-83-0000-000-0", "ROZDZIAL"),
        ("1234-5678", None, "ARTYKUL"),
        (None, None, None),
    ],
)
def test_material_konferencyjny(issn, isbn, rodzaj):
    assert rodzaj_z_typu("proceedings-article", issn=issn, isbn=isbn) == rodzaj


def test_licencja_cc_to_otwarty_dostep():
    wynik = rozpoznaj(_publikacja(license_url=CC_BY))
    assert wynik.forma == "OTWARTY"
    assert CC_BY in wynik.forma_powod
    assert rozpoznaj(_publikacja(license_url="https://wydawca.pl/tdm")).forma is None


def test_typ_ze_zrodla_wygrywa_z_podpowiedzia_z_pliku():
    wynik = rozpoznaj(
        _publikacja(publication_type="book-chapter", source_title="Czasopismo"),
        "CrossRef",
    )
    assert wynik.rodzaj == "ROZDZIAL"
    assert wynik.rodzaj_powod == "typ pracy w CrossRef: book-chapter"


def test_podpowiedz_z_pliku_issn_to_artykul():
    wynik = rozpoznaj(_publikacja(issn="1234-5678"))
    assert wynik.rodzaj == "ARTYKUL"
    assert "ISSN" in wynik.rodzaj_powod


def test_podpowiedz_z_pliku_isbn_nierozstrzygniety():
    wynik = rozpoznaj(_publikacja(isbn="978-83-0000-000-0", source_title="Książka"))
    assert wynik.rodzaj is None
    assert wynik.rodzaje_pasujace == ["MONOGRAFIA", "ROZDZIAL"]


def test_bez_podpowiedzi():
    wynik = rozpoznaj(_publikacja())
    assert wynik.rodzaj is None
    assert wynik.rodzaje_pasujace == []
    assert wynik.forma is None


# --- DOI po tytule -------------------------------------------------------------


def _wynik_crossref(doi, tytul, rok, **kw):
    return {"DOI": doi, "title": [tytul], "issued": {"date-parts": [[rok]]}, **kw}


@pytest.mark.django_db
def test_doi_po_tytule_z_crossref():
    wyniki = [
        _wynik_crossref("10.1/inny", "Zupełnie inna praca", 2023),
        _wynik_crossref("10.1/TAKI", "Uczenie maszynowe w bibliometrii", 2023),
    ]
    with patch(SZUKAJ_CROSSREF, return_value=wyniki) as szukaj:
        wynik = doi_po_tytule("Uczenie maszynowe w bibliometrii.", 2023, ["Kowalski"])

    assert wynik == ("10.1/taki", "CrossRef")
    # Do CrossRef idzie tytuł i nazwiska, nigdy plik.
    szukaj.assert_called_once_with("Uczenie maszynowe w bibliometrii.", ["Kowalski"])


@pytest.mark.django_db
def test_doi_po_tytule_podtytul_crossref():
    wyniki = [
        _wynik_crossref("10.1/taki", "Uczenie maszynowe", 2023, subtitle=["Przegląd"])
    ]
    with patch(SZUKAJ_CROSSREF, return_value=wyniki):
        assert doi_po_tytule("Uczenie maszynowe: przegląd", 2023, []) == (
            "10.1/taki",
            "CrossRef",
        )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "wyniki",
    [
        # Inny rok.
        [_wynik_crossref("10.1/taki", "Uczenie maszynowe w bibliometrii", 2022)],
        # Tytuł tylko podobny.
        [_wynik_crossref("10.1/taki", "Uczenie maszynowe w bibliometrii II", 2023)],
        # Dwie różne prace o tym samym tytule — trafienie niepewne.
        [
            _wynik_crossref("10.1/a", "Uczenie maszynowe w bibliometrii", 2023),
            _wynik_crossref("10.1/b", "Uczenie maszynowe w bibliometrii", 2023),
        ],
    ],
)
def test_doi_po_tytule_tylko_pewne_trafienie(wyniki):
    with patch(SZUKAJ_CROSSREF, return_value=wyniki):
        assert doi_po_tytule("Uczenie maszynowe w bibliometrii", 2023, []) is None


@pytest.mark.django_db
def test_doi_po_tytule_bez_roku_nie_szuka():
    with patch(SZUKAJ_CROSSREF) as szukaj:
        assert doi_po_tytule("Uczenie maszynowe", None, []) is None
    szukaj.assert_not_called()


@pytest.mark.django_db
def test_doi_po_tytule_blad_crossref():
    with patch(SZUKAJ_CROSSREF, side_effect=requests.ConnectionError("brak sieci")):
        assert doi_po_tytule("Uczenie maszynowe", 2023, []) is None


@pytest.mark.django_db
def test_doi_po_tytule_najpierw_kopia_pbn():
    from pbn_api.models import Publication

    baker.make(
        Publication,
        mongoId="pbn-1",
        title="Uczenie maszynowe w bibliometrii",
        year=2023,
        doi="10.5555/Z-PBN",
    )
    with patch(SZUKAJ_CROSSREF) as szukaj:
        wynik = doi_po_tytule("Uczenie  maszynowe w bibliometrii", 2023, [])

    assert wynik == ("10.5555/z-pbn", "PBN")
    szukaj.assert_not_called()


# --- Pierwszy ekran ------------------------------------------------------------


def _szablony(res):
    return [t.name for t in res.templates]


@pytest.mark.django_db
def test_zalogowany_zaczyna_od_pliku_pdf(grobid, zalogowany, client, uczelnia):
    res = client.get(reverse(URL_KREATORA))

    assert "zglos_publikacje/step_pdf.html" in _szablony(res)
    tresc = res.content.decode()
    assert "Masz plik PDF pracy?" in tresc
    assert "Nie mam pliku PDF — wypełnię ręcznie" in tresc
    assert reverse(URL_START) in tresc


@pytest.mark.django_db
def test_nie_mam_pliku_pdf(grobid, zalogowany, client, uczelnia):
    res = client.get(reverse(URL_KREATORA) + "?bez_pdf=1")

    assert "zglos_publikacje/step_rodzaj.html" in _szablony(res)
    assert reverse(URL_START) not in res.content.decode()


@pytest.mark.django_db
def test_anonim_stary_przebieg(grobid, client, uczelnia):
    uczelnia.wymagaj_logowania_zglos_publikacje = False
    uczelnia.save()

    res = client.get(reverse(URL_KREATORA))

    assert "zglos_publikacje/step_rodzaj.html" in _szablony(res)
    assert reverse(URL_START) not in res.content.decode()


@pytest.mark.django_db
def test_bez_grobida_stary_przebieg(settings, zalogowany, client, uczelnia):
    settings.GROBID_URL = None

    res = client.get(reverse(URL_KREATORA))

    assert "zglos_publikacje/step_rodzaj.html" in _szablony(res)


@pytest.mark.django_db
def test_kafelki_dzialaja_takze_z_ekranu_pdf(grobid, zalogowany, client, uczelnia):
    """Krok 0 pod ekranem PDF to nadal zwykły krok „Rodzaj”."""
    client.get(reverse(URL_KREATORA))
    res = client.post(
        reverse(URL_KREATORA), {CURRENT_STEP: "0", "0-rodzaj": "ARTYKUL"}
    )
    assert res.context["wizard"]["steps"].current == "1"


# --- Odczyt pliku (pdf-start) --------------------------------------------------


def _start(client, meta, nazwa="praca.pdf"):
    client.get(reverse(URL_KREATORA))
    with patch(GROBID, return_value=meta):
        return client.post(
            reverse(URL_START),
            {"plik": SimpleUploadedFile(nazwa, PDF_BAJTY, "application/pdf")},
        )


def _extra(client):
    return client.session[KLUCZ_KREATORA]["extra_data"]


@pytest.mark.django_db
def test_start_anonim_403(grobid, client, uczelnia):
    uczelnia.wymagaj_logowania_zglos_publikacje = False
    uczelnia.save()
    with patch(GROBID) as grobid_mock:
        res = _start(client, None)
    assert res.status_code == 403
    grobid_mock.assert_not_called()


@pytest.mark.django_db
def test_start_limit_odczytow(grobid, zalogowany, client, uczelnia):
    sesja = client.session
    sesja[KLUCZ_LICZNIKA] = LIMIT_ODCZYTOW_NA_SESJE
    sesja.save()
    res = _start(client, parsuj_tei(TEI_ARTYKUL))
    assert res.status_code == 429


@pytest.mark.django_db
def test_start_limit_zgloszen_nie_zapisuje_pliku(
    grobid, zalogowany, client, uczelnia, tmp_path
):
    with patch("zglos_publikacje.limity.limit_wyczerpany", return_value=True):
        res = _start(client, parsuj_tei(TEI_ARTYKUL))
    assert res.status_code == 429
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


@pytest.mark.django_db
def test_start_bez_kreatora_409(grobid, zalogowany, client, uczelnia):
    with patch(GROBID) as grobid_mock:
        res = client.post(
            reverse(URL_START),
            {"plik": SimpleUploadedFile("a.pdf", PDF_BAJTY, "application/pdf")},
        )
    assert res.status_code == 409
    grobid_mock.assert_not_called()


@pytest.mark.django_db
def test_start_zapisuje_plik_i_rozpoznanie(grobid, zalogowany, client, uczelnia):
    with patch(CROSSREF, return_value=_z_crossref()) as crossref:
        res = _start(client, parsuj_tei(TEI_ARTYKUL))

    assert res.status_code == 200, res.content
    assert res.json() == {
        "ok": True,
        "dalej": reverse(URL_KREATORA) + "?z_pdf=1",
    }
    crossref.assert_called_once_with("10.1234/test.2023.001")
    extra = _extra(client)
    [plik] = extra[const.PLIKI_EXTRA_KEY]
    assert plik["name"] == "praca.pdf"
    assert plik["z_pdf"] is True
    dane = extra[const.PDF_START_KEY]
    assert dane["doi"] == "10.1234/test.2023.001"
    assert dane["doi_skad"] == "plik"
    assert dane["zrodla"] == ["CrossRef"]
    assert dane["rozpoznanie"]["rodzaj"] == "ARTYKUL"
    assert dane["rozpoznanie"]["rodzaj_powod"] == (
        "typ pracy w CrossRef: journal-article"
    )
    assert dane["rozpoznanie"]["forma"] == "OTWARTY"


# --- Pełny przebieg ------------------------------------------------------------


def _wyslij(client, krok, dane):
    return client.post(
        reverse(URL_KREATORA) + "?z_pdf=1", {CURRENT_STEP: krok, **dane}
    )


def _dokoncz(client, res):
    """Przejdź kroki „Autorzy” i opłat bez zmian i wyślij zgłoszenie."""
    assert res.context["wizard"]["steps"].current == "3"
    formset = res.context["wizard"]["form"]
    dane = {"3-TOTAL_FORMS": str(len(formset.forms)), "3-INITIAL_FORMS": "0"}
    for i, form in enumerate(formset.forms):
        for pole in ("imiona", "nazwisko", "rok", "autor", "jednostka"):
            wartosc = form.initial.get(pole)
            if wartosc is not None:
                dane[f"3-{i}-{pole}"] = str(wartosc)
    res = _wyslij(client, "3", dane)
    if res.context and res.context["wizard"]["steps"].current == "4":
        res = _wyslij(client, "4", {"4-opl_pub_cost_free": "true"})
    # Po wysłaniu kreator pokazuje stronę podziękowania (bez formularza).
    assert not (res.context and "wizard" in res.context), res.content.decode()[:500]
    return res


@pytest.mark.django_db
def test_przebieg_pdf_z_doi(
    grobid, zalogowany, client, uczelnia, typy_odpowiedzialnosci, kowalski_uczelni
):
    with patch(CROSSREF, return_value=_z_crossref()):
        _start(client, parsuj_tei(TEI_ARTYKUL))

    # Ekran „Sprawdź dane”: rodzaj i forma zaznaczone, do potwierdzenia.
    res = client.get(reverse(URL_KREATORA) + "?z_pdf=1")
    assert "zglos_publikacje/step_rodzaj_z_pdf.html" in _szablony(res)
    form = res.context["wizard"]["form"]
    assert form["rodzaj"].value() == "ARTYKUL"
    assert form["forma_dostepu"].value() == "OTWARTY"
    tresc = res.content.decode()
    assert "Zastosowanie metod uczenia maszynowego w bibliometrii" in tresc
    assert "typ pracy w CrossRef: journal-article" in tresc
    assert "licencja Creative Commons" in tresc
    assert "Jan Maria Kowalski, Anna Nowak" in tresc
    assert f"rozpoznani w bazie BPP: {kowalski_uczelni}" in tresc

    # Bez wyboru formy dostępu nie przejdzie dalej.
    res = _wyslij(client, "0", {"0-rodzaj": "ARTYKUL"})
    assert res.context["wizard"]["steps"].current == "0"
    assert "Wybierz formę dostępu." in res.content.decode()

    # Potwierdzenie → od razu krok „Dane” (krok „Dostęp” pominięty).
    res = _wyslij(client, "0", {"0-rodzaj": "ARTYKUL", "0-forma_dostepu": "OTWARTY"})
    assert res.context["wizard"]["steps"].current == "2"
    assert res.context["poprzedni_krok"] == "0"
    assert res.context["numer_kroku"] == 2
    form = res.context["wizard"]["form"]
    assert form.initial["tytul_oryginalny"] == (
        "Zastosowanie metod uczenia maszynowego w bibliometrii"
    )
    assert form.initial["rok"] == 2023
    assert form.initial["strona_www"] == "https://doi.org/10.1234/test.2023.001"
    tresc = res.content.decode()
    assert "Plik „praca.pdf” jest dołączony do zgłoszenia." in tresc
    # Drugi odczyt PDF w kroku „Dane” niepotrzebny.
    assert reverse("zglos_publikacje:pdf-metadane") not in tresc

    # Przy otwartym dostępie bez nowych plików plik z PDF zostaje.
    res = _wyslij(
        client,
        "2",
        {
            "2-tytul_oryginalny": form.initial["tytul_oryginalny"],
            "2-rok": "2023",
            "2-strona_www": form.initial["strona_www"],
        },
    )
    res = _dokoncz(client, res)

    zgloszenie = Zgloszenie_Publikacji.objects.get()
    assert zgloszenie.rodzaj_zglaszanej_publikacji == (
        Zgloszenie_Publikacji.Rodzaje.ARTYKUL
    )
    assert zgloszenie.forma_dostepu == Zgloszenie_Publikacji.FormyDostepu.OTWARTY
    assert [z.oryginalna_nazwa_pliku for z in zgloszenie.zalaczniki.all()] == [
        "praca.pdf"
    ]
    assert [
        a.nazwa_autora() for a in zgloszenie.zgloszenie_publikacji_autor_set.all()
    ] == [str(kowalski_uczelni), "Anna Nowak"]


@pytest.mark.django_db
def test_przebieg_pdf_ograniczony_nie_wymaga_drugiego_pliku(
    grobid, zalogowany, client, uczelnia, typy_odpowiedzialnosci, kowalski_uczelni
):
    _start(client, parsuj_tei(TEI_ARTYKUL))
    _wyslij(client, "0", {"0-rodzaj": "ARTYKUL", "0-forma_dostepu": "OGRANICZONY"})
    res = _wyslij(
        client,
        "2",
        {
            "2-tytul_oryginalny": "Tytuł",
            "2-rok": "2023",
            "2-strona_www": "https://doi.org/10.1234/test.2023.001",
        },
    )
    _dokoncz(client, res)

    zgloszenie = Zgloszenie_Publikacji.objects.get()
    assert zgloszenie.forma_dostepu == Zgloszenie_Publikacji.FormyDostepu.OGRANICZONY
    assert zgloszenie.zalaczniki.count() == 1


@pytest.mark.django_db
def test_pdf_bez_doi_doi_znaleziony_po_tytule(grobid, zalogowany, client, uczelnia):
    meta = MetadanePdf(
        title="Uczenie maszynowe w bibliometrii",
        year=2023,
        authors=[OsobaPdf(family="Kowalski", given="Jan")],
    )
    wyniki = [_wynik_crossref("10.1/znaleziony", "Uczenie maszynowe w bibliometrii", 2023)]
    with (
        patch(SZUKAJ_CROSSREF, return_value=wyniki) as szukaj,
        patch(
            CROSSREF,
            return_value=_z_crossref(doi="10.1/znaleziony", publication_type="book"),
        ) as crossref,
    ):
        _start(client, meta)

    szukaj.assert_called_once_with("Uczenie maszynowe w bibliometrii", ["Kowalski"])
    crossref.assert_called_once_with("10.1/znaleziony")
    dane = _extra(client)[const.PDF_START_KEY]
    assert dane["doi_skad"] == "CrossRef"
    assert dane["pola"]["strona_www"] == "https://doi.org/10.1/znaleziony"
    assert dane["rozpoznanie"]["rodzaj"] == "MONOGRAFIA"

    res = client.get(reverse(URL_KREATORA) + "?z_pdf=1")
    assert "znaleziony po tytule w CrossRef, sprawdź" in res.content.decode()


@pytest.mark.django_db
def test_pdf_bez_doi_wybor_kafelkiem(grobid, zalogowany, client, uczelnia):
    meta = MetadanePdf(title="Praca bez DOI", year=2023)

    _start(client, meta)

    res = client.get(reverse(URL_KREATORA) + "?z_pdf=1")
    form = res.context["wizard"]["form"]
    assert form["rodzaj"].value() is None
    assert form["forma_dostepu"].value() is None
    assert "Nie udało się rozpoznać rodzaju publikacji" in res.content.decode()

    res = _wyslij(client, "0", {"0-rodzaj": "ROZDZIAL", "0-forma_dostepu": "OTWARTY"})
    assert res.context["wizard"]["steps"].current == "2"
    assert res.context["wizard"]["form"].initial["tytul_oryginalny"] == (
        "Praca bez DOI"
    )


@pytest.mark.django_db
def test_pdf_z_isbn_podpowiada_dwa_rodzaje(grobid, zalogowany, client, uczelnia):
    meta = MetadanePdf(title="Rozdział", year=2023, isbn="978-83-0000-000-0")

    _start(client, meta)

    res = client.get(reverse(URL_KREATORA) + "?z_pdf=1")
    tresc = res.content.decode()
    assert tresc.count("tile-card--pasuje") == 2
    assert "to książka albo rozdział w książce" in tresc


@pytest.mark.django_db
def test_rozdzial_z_pdf_dostaje_tytul_ksiazki(grobid, zalogowany, client, uczelnia):
    meta = MetadanePdf(title="Rozdział", year=2023, source_title="Książka zbiorowa")
    _start(client, meta)

    res = _wyslij(client, "0", {"0-rodzaj": "ROZDZIAL", "0-forma_dostepu": "OTWARTY"})

    form = res.context["wizard"]["form"]
    assert form.initial["wydawnictwo_nadrzedne_tekst"] == "Książka zbiorowa"


@pytest.mark.django_db
def test_nieczytelny_pdf_plik_zostaje(grobid, zalogowany, client, uczelnia):
    res = _start(client, None)

    assert res.json()["ok"]
    assert _extra(client)[const.PDF_START_KEY]["odczytano"] is False
    res = client.get(reverse(URL_KREATORA) + "?z_pdf=1")
    assert "Nie udało się odczytać danych z pliku" in res.content.decode()


@pytest.mark.django_db
def test_nowe_wejscie_kasuje_plik_z_pdf(grobid, zalogowany, client, uczelnia, tmp_path):
    _start(client, parsuj_tei(TEI_ARTYKUL))
    assert [p for p in tmp_path.rglob("*") if p.is_file()]

    res = client.get(reverse(URL_KREATORA))

    assert "zglos_publikacje/step_pdf.html" in _szablony(res)
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]
    assert const.PDF_START_KEY not in _extra(client)
