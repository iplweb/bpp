"""Zgłoś publikację: więcej danych z pliku PDF.

Przy DOI dane z pliku uzupełniają PBN i CrossRef (logika importera), przy
rozdziale tytuł książki trafia do pola wydawnictwa nadrzędnego, a autorzy
z pliku (rozpoznani w BPP i spoza BPP) są wpisywani w kroku „Autorzy”.
"""

from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Autor_Dyscyplina, Autor_Jednostka
from import_common.grobid import MetadanePdf, OsobaPdf, parsuj_tei
from import_common.tests.grobid_tei_przyklad import PDF_BAJTY, TEI_ARTYKUL
from importer_publikacji.providers import FetchedPublication
from zglos_publikacje import const
from zglos_publikacje.models import Zgloszenie_Publikacji, Zgloszenie_Publikacji_Autor
from zglos_publikacje.pdf_autorzy import dopasuj_autorow_uczelni, wiersze_autorow

URL_PDF = "zglos_publikacje:pdf-metadane"
URL_KREATORA = "zglos_publikacje:nowe_zgloszenie"
CURRENT_STEP = "zgloszenie__publikacji_wizard-current_step"
GROBID = "zglos_publikacje.pdf_metadane.metadane_z_pdf"
CROSSREF = "importer_publikacji.zrodla._pobierz_z_crossref"


@pytest.fixture(autouse=True)
def zalogowany(client, normal_django_user):
    """Odczyt PDF jest tylko dla zalogowanych — testy domyślnie logują.

    Zalogowanemu kreator bierze e-mail z konta (pole jest nieedytowalne).
    """
    normal_django_user.email = "test@test.pl"
    normal_django_user.save()
    client.force_login(normal_django_user)


@pytest.fixture(autouse=True)
def grobid(settings):
    settings.GROBID_URL = "http://grobid:8070"
    settings.ZGLOS_CAPTCHA_ENABLED = False


@pytest.fixture(autouse=True)
def bez_pbn():
    with patch(
        "importer_publikacji.providers.pbn._get_pbn_client",
        side_effect=ValueError("Brak konfiguracji PBN"),
    ):
        yield


def _post_pdf(client):
    return client.post(
        reverse(URL_PDF),
        {"plik": SimpleUploadedFile("praca.pdf", PDF_BAJTY, "application/pdf")},
    )


def _odczytaj(client, meta, z_crossref=None):
    with (
        patch(GROBID, return_value=meta),
        patch(CROSSREF, return_value=z_crossref) as crossref,
    ):
        res = _post_pdf(client)
    assert res.status_code == 200, res.content
    return res.json(), crossref


def _z_crossref(**kw):
    dane = {
        "raw_data": {},
        "title": "Tytuł z CrossRef",
        "doi": "10.1234/abc",
        "year": 2021,
        "source_title": "Książka z CrossRef",
        "abstract": "Streszczenie z CrossRef",
    }
    dane.update(kw)
    return FetchedPublication(**dane)


@pytest.fixture
def kowalski_uczelni(autor_jan_kowalski, aktualna_jednostka):
    autor_jan_kowalski.aktualna_jednostka = aktualna_jednostka
    autor_jan_kowalski.save()
    return autor_jan_kowalski


# --- CrossRef i PBN po DOI ----------------------------------------------------


@pytest.mark.django_db
def test_crossref_uzupelnia_brakujace_pola(client, uczelnia):
    meta = MetadanePdf(doi="10.1234/ABC")

    dane, crossref = _odczytaj(client, meta, _z_crossref())

    # Do CrossRef idzie wyłącznie DOI (znormalizowany), nie plik.
    crossref.assert_called_once_with("10.1234/abc")
    assert dane["pola"] == {
        "tytul_oryginalny": "Tytuł z CrossRef",
        "rok": 2021,
        "strona_www": "https://doi.org/10.1234/abc",
    }
    assert dane["zrodla"] == ["CrossRef"]


@pytest.mark.django_db
def test_dane_z_pliku_maja_pierwszenstwo(client, uczelnia):
    meta = MetadanePdf(title="Tytuł z PDF", year=2020, doi="10.1234/abc")

    dane, _ = _odczytaj(client, meta, _z_crossref())

    assert dane["pola"]["tytul_oryginalny"] == "Tytuł z PDF"
    assert dane["pola"]["rok"] == 2020


@pytest.mark.django_db
def test_bez_doi_nie_pyta_crossref(client, uczelnia):
    meta = MetadanePdf(title="Tytuł z PDF", year=2020)

    dane, crossref = _odczytaj(client, meta)

    crossref.assert_not_called()
    assert dane["zrodla"] == []
    assert dane["pola"] == {"tytul_oryginalny": "Tytuł z PDF", "rok": 2020}


@pytest.mark.django_db
def test_blad_crossref_nie_psuje_odczytu(client, uczelnia):
    import requests

    meta = MetadanePdf(title="Tytuł z PDF", doi="10.1234/abc")
    with (
        patch(GROBID, return_value=meta),
        patch(CROSSREF, side_effect=requests.ConnectionError("brak sieci")),
    ):
        res = _post_pdf(client)

    assert res.status_code == 200
    assert res.json()["pola"]["tytul_oryginalny"] == "Tytuł z PDF"
    assert res.json()["zrodla"] == []


# --- Rozdział: tytuł książki --------------------------------------------------


def _ustaw_rodzaj(client, rodzaj):
    client.get(reverse(URL_KREATORA))
    client.post(reverse(URL_KREATORA), {CURRENT_STEP: "0", "0-rodzaj": rodzaj})


@pytest.mark.django_db
def test_rozdzial_dostaje_tytul_ksiazki(client, uczelnia):
    _ustaw_rodzaj(client, "ROZDZIAL")
    meta = MetadanePdf(title="Rozdział", doi="10.1234/abc")

    dane, _ = _odczytaj(client, meta, _z_crossref())

    assert dane["pola"]["wydawnictwo_nadrzedne_tekst"] == "Książka z CrossRef"


@pytest.mark.django_db
def test_artykul_bez_wydawnictwa_nadrzednego(client, uczelnia):
    _ustaw_rodzaj(client, "ARTYKUL")

    dane, _ = _odczytaj(client, parsuj_tei(TEI_ARTYKUL))

    assert "wydawnictwo_nadrzedne_tekst" not in dane["pola"]


# --- Dopasowanie autorów ------------------------------------------------------


def _osoba(given, family, **kw):
    return {"given": given, "family": family, **kw}


@pytest.mark.django_db
def test_dopasowanie_autora_uczelni(kowalski_uczelni, uczelnia):
    wynik = dopasuj_autorow_uczelni([_osoba("Jan Maria", "Kowalski")], uczelnia)
    assert wynik == [kowalski_uczelni]


@pytest.mark.django_db
def test_autor_spoza_uczelni_pominiety(uczelnia, tytuly):
    baker.make(Autor, imiona="Anna", nazwisko="Obca")
    assert dopasuj_autorow_uczelni([_osoba("Anna", "Obca")], uczelnia) == []


@pytest.mark.django_db
def test_niejednoznaczny_autor_pominiety(uczelnia, jednostka, tytuly):
    for _ in range(2):
        autor = baker.make(Autor, imiona="Anna", nazwisko="Nowak")
        Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    assert dopasuj_autorow_uczelni([_osoba("Anna", "Nowak")], uczelnia) == []


@pytest.mark.django_db
def test_sam_inicjal_nie_wystarcza(kowalski_uczelni, uczelnia):
    assert dopasuj_autorow_uczelni([_osoba("J.", "Kowalski")], uczelnia) == []


@pytest.mark.django_db
def test_dopasowanie_po_pbn_uid(kowalski_uczelni, uczelnia):
    from pbn_api.models import Scientist

    osoba_pbn = baker.make(Scientist, pk="pbn-uid-kowalskiego")
    kowalski_uczelni.pbn_uid = osoba_pbn
    kowalski_uczelni.save()

    osoba = _osoba("Johann", "Kowalsky", pbn_uid="pbn-uid-kowalskiego")
    assert dopasuj_autorow_uczelni([osoba], uczelnia) == [kowalski_uczelni]


@pytest.mark.django_db
def test_inny_pbn_uid_to_inna_osoba(kowalski_uczelni, uczelnia):
    from pbn_api.models import Scientist

    kowalski_uczelni.pbn_uid = baker.make(Scientist, pk="pbn-uid-kowalskiego")
    kowalski_uczelni.save()

    osoba = _osoba("Jan", "Kowalski", pbn_uid="pbn-uid-kogos-innego")
    assert dopasuj_autorow_uczelni([osoba], uczelnia) == []


@pytest.mark.django_db
def test_odczyt_zwraca_i_zapamietuje_autorow(client, uczelnia, kowalski_uczelni):
    client.get(reverse(URL_KREATORA))

    dane, _ = _odczytaj(client, parsuj_tei(TEI_ARTYKUL))

    assert dane["autorzy_bpp"] == [str(kowalski_uczelni)]
    assert dane["autorzy_spoza_bpp"] == ["Anna Nowak"]
    klucz = "wizard_zgloszenie__publikacji_wizard"
    extra = client.session[klucz]["extra_data"]
    # Cała lista z pliku, w kolejności z pliku — także osoba spoza BPP.
    assert extra[const.PDF_AUTORZY_KEY] == [
        {"autor": kowalski_uczelni.pk},
        {"imiona": "Anna", "nazwisko": "Nowak", "orcid": "", "afiliacja": ""},
    ]


@pytest.mark.django_db
def test_bez_kreatora_nic_nie_zapisuje_w_sesji(client, uczelnia, kowalski_uczelni):
    dane, _ = _odczytaj(client, parsuj_tei(TEI_ARTYKUL))

    assert dane["autorzy_bpp"] == [str(kowalski_uczelni)]
    assert "wizard_zgloszenie__publikacji_wizard" not in client.session


# --- Krok „Autorzy” w kreatorze -----------------------------------------------


def _wyslij(client, krok, dane):
    return client.post(reverse(URL_KREATORA), {CURRENT_STEP: krok, **dane})


@pytest.mark.django_db
def test_kreator_wpisuje_autorow_z_pdf(
    client, uczelnia, kowalski_uczelni, aktualna_jednostka, typy_odpowiedzialnosci
):
    dyscyplina = baker.make("bpp.Dyscyplina_Naukowa")
    Autor_Dyscyplina.objects.create(
        autor=kowalski_uczelni, rok=2023, dyscyplina_naukowa=dyscyplina
    )
    meta = parsuj_tei(TEI_ARTYKUL)
    meta.authors.append(OsobaPdf(family="Spoza", given="Ktoś"))

    client.get(reverse(URL_KREATORA))
    _wyslij(client, "0", {"0-rodzaj": "ARTYKUL"})
    _wyslij(client, "1", {"1-forma_dostepu": "OTWARTY"})
    _odczytaj(client, meta)
    res = _wyslij(
        client,
        "2",
        {
            "2-tytul_oryginalny": "Tytuł",
            "2-rok": "2023",
            "2-email": "test@test.pl",
            "2-strona_www": "https://doi.org/10.1234/test.2023.001",
        },
    )

    formset = res.context["wizard"]["form"]
    assert res.context["wizard"]["steps"].current == "3"
    # Cała lista autorów z pliku, w kolejności z pliku: autor uczelni
    # rozpoznany w BPP i dwie osoby spoza BPP (wiersze tekstowe).
    assert len(formset.forms) == 3
    assert formset.forms[0].initial == {
        "rok": 2023,
        "autor": kowalski_uczelni.pk,
        "jednostka": aktualna_jednostka.pk,
        "dyscyplina_naukowa": dyscyplina.pk,
        "rodzaj": "bpp",
    }
    assert formset.forms[1].initial == {
        "rok": 2023,
        "imiona": "Anna",
        "nazwisko": "Nowak",
        "orcid": "",
        "afiliacja": "",
        "rodzaj": "spoza",
    }
    assert formset.forms[2].initial["nazwisko"] == "Spoza"
    # Lista z pliku jest narzucona: wierszy z pliku nie da się usunąć;
    # pod listą można tylko dopisać autora z bazy BPP.
    tresc = res.content.decode()
    assert formset.z_pdf
    assert 'name="3-0-DELETE"' not in tresc
    assert "Dodaj autora z bazy BPP" in tresc
    assert "dodaj-autora-spoza-bazy" not in tresc
    assert "porzuc-liste-pdf" not in tresc

    # Zgłaszający akceptuje wiersze bez zmian — wszystkie są zapisane.
    res = _wyslij(
        client,
        "3",
        {
            "3-TOTAL_FORMS": "3",
            "3-INITIAL_FORMS": "0",
            "3-0-autor": str(kowalski_uczelni.pk),
            "3-0-jednostka": str(aktualna_jednostka.pk),
            "3-0-dyscyplina_naukowa": str(dyscyplina.pk),
            "3-0-rok": "2023",
            "3-1-imiona": "Anna",
            "3-1-nazwisko": "Nowak",
            "3-1-rok": "2023",
            "3-2-imiona": "Ktoś",
            "3-2-nazwisko": "Spoza",
            "3-2-rok": "2023",
        },
    )
    if res.context and res.context["wizard"]["steps"].current == "4":
        _wyslij(client, "4", {"4-opl_pub_cost_free": "true"})

    zgloszenie = Zgloszenie_Publikacji.objects.get()
    autorzy = list(Zgloszenie_Publikacji_Autor.objects.filter(rekord=zgloszenie))
    assert [a.nazwa_autora() for a in autorzy] == [
        str(kowalski_uczelni),
        "Anna Nowak",
        "Ktoś Spoza",
    ]
    assert [a.kolejnosc for a in autorzy] == [0, 1, 2]
    assert autorzy[0].autor == kowalski_uczelni
    assert autorzy[0].jednostka == aktualna_jednostka
    assert autorzy[0].dyscyplina_naukowa == dyscyplina
    assert autorzy[1].autor is None
    assert autorzy[1].jednostka is None


@pytest.mark.django_db
def test_kreator_z_pdf_nie_podpowiada_dyscypliny_ukrytego_autora(
    client, uczelnia, kowalski_uczelni, aktualna_jednostka, typy_odpowiedzialnosci
):
    """Zgłaszający bez uprawnień redaktorskich nie widzi dyscypliny autora
    ukrytego w wyszukiwaniu (wyciek przypisań) i przechodzi dalej bez
    poprawiania wiersza z pliku — dyscyplinę uzupełnia redakcja."""
    dyscyplina = baker.make("bpp.Dyscyplina_Naukowa", nazwa="Dyscyplina Tajna")
    Autor_Dyscyplina.objects.create(
        autor=kowalski_uczelni, rok=2023, dyscyplina_naukowa=dyscyplina
    )
    kowalski_uczelni.pokazuj_w_wyszukiwaniu = False
    kowalski_uczelni.save()

    res = _do_kroku_autorow_z_pdf(client)

    formset = res.context["wizard"]["form"]
    assert formset.forms[0].initial["autor"] == kowalski_uczelni.pk
    assert "dyscyplina_naukowa" not in formset.forms[0].initial
    assert "Dyscyplina Tajna" not in res.content.decode()

    res = _wyslij(
        client,
        "3",
        {
            "3-TOTAL_FORMS": "2",
            "3-INITIAL_FORMS": "0",
            "3-0-autor": str(kowalski_uczelni.pk),
            "3-0-jednostka": str(aktualna_jednostka.pk),
            "3-0-rok": "2023",
            "3-1-imiona": "Anna",
            "3-1-nazwisko": "Nowak",
            "3-1-rok": "2023",
        },
    )
    assert res.context["wizard"]["steps"].current == "4"


@pytest.mark.django_db
def test_wiersze_autorow_redaktor_dostaje_dyscypline_ukrytego(kowalski_uczelni):
    dyscyplina = baker.make("bpp.Dyscyplina_Naukowa")
    Autor_Dyscyplina.objects.create(
        autor=kowalski_uczelni, rok=2023, dyscyplina_naukowa=dyscyplina
    )
    kowalski_uczelni.pokazuj_w_wyszukiwaniu = False
    kowalski_uczelni.save()
    pozycje = [{"autor": kowalski_uczelni.pk}]

    (redaktor,) = wiersze_autorow(pozycje, 2023)
    (zglaszajacy,) = wiersze_autorow(pozycje, 2023, ukryj_dane_ukrytych_autorow=True)

    assert redaktor["dyscyplina_naukowa"] == dyscyplina.pk
    assert "dyscyplina_naukowa" not in zglaszajacy


def _do_kroku_autorow_z_pdf(client, meta=None):
    client.get(reverse(URL_KREATORA))
    _wyslij(client, "0", {"0-rodzaj": "ARTYKUL"})
    _wyslij(client, "1", {"1-forma_dostepu": "OTWARTY"})
    _odczytaj(client, meta or parsuj_tei(TEI_ARTYKUL))
    return _wyslij(
        client,
        "2",
        {
            "2-tytul_oryginalny": "Tytuł",
            "2-rok": "2023",
            "2-email": "test@test.pl",
            "2-strona_www": "https://example.com/",
        },
    )


@pytest.mark.django_db
def test_lista_z_pdf_niezmienna_po_stronie_serwera(
    client, uczelnia, kowalski_uczelni, aktualna_jednostka, typy_odpowiedzialnosci
):
    """Spreparowany POST nie zmieni listy z pliku: autor, jednostka i dane
    autora spoza bazy pochodzą z listy zapamiętanej w sesji; zgłaszający
    zmienia wyłącznie dyscyplinę autora z bazy (wskazanie osoby spoza bazy
    w bazie — osobny test)."""
    inny = baker.make(Autor, nazwisko="Podmieniony")
    dyscyplina = baker.make("bpp.Dyscyplina_Naukowa")
    _do_kroku_autorow_z_pdf(client)
    res = _wyslij(
        client,
        "3",
        {
            "3-TOTAL_FORMS": "2",
            "3-INITIAL_FORMS": "0",
            "3-0-rodzaj": "spoza",
            "3-0-autor": str(inny.pk),
            "3-0-jednostka": str(aktualna_jednostka.pk),
            "3-0-dyscyplina_naukowa": str(dyscyplina.pk),
            "3-0-nazwisko": "Ktoś",
            "3-0-rok": "2023",
            "3-1-imiona": "Zmieniona",
            "3-1-nazwisko": "Zmieniona",
            "3-1-rok": "2023",
            "3-1-DELETE": "on",
        },
    )
    assert res.context["wizard"]["steps"].current == "4"
    _wyslij(client, "4", {"4-opl_pub_cost_free": "true"})

    zgloszenie = Zgloszenie_Publikacji.objects.get()
    autorzy = list(Zgloszenie_Publikacji_Autor.objects.filter(rekord=zgloszenie))
    assert [a.nazwa_autora() for a in autorzy] == [str(kowalski_uczelni), "Anna Nowak"]
    assert autorzy[0].autor == kowalski_uczelni
    assert autorzy[0].dyscyplina_naukowa == dyscyplina
    assert autorzy[1].autor is None


@pytest.mark.django_db
def test_lista_z_pdf_nie_mozna_skrocic(
    client, uczelnia, kowalski_uczelni, aktualna_jednostka, typy_odpowiedzialnosci
):
    _do_kroku_autorow_z_pdf(client)
    res = _wyslij(
        client, "3", {"3-TOTAL_FORMS": "1", "3-INITIAL_FORMS": "0", "3-0-rok": "2023"}
    )

    assert res.context["wizard"]["steps"].current == "3"
    assert res.context["wizard"]["form"].non_form_errors()
    assert not Zgloszenie_Publikacji.objects.exists()


@pytest.fixture
def autor_uczelni_spoza_pliku(aktualna_jednostka):
    """Autor uczelni, którego nie ma w pliku PDF (plik ma Kowalskiego
    i Annę Nowak)."""
    autor = baker.make(Autor, imiona="Zofia", nazwisko="Uczelniana")
    Autor_Jednostka.objects.create(autor=autor, jednostka=aktualna_jednostka)
    autor.aktualna_jednostka = aktualna_jednostka
    autor.save()
    return autor


def _zapisani_autorzy():
    zgloszenie = Zgloszenie_Publikacji.objects.get()
    return [
        (a.autor, a.nazwa_autora())
        for a in Zgloszenie_Publikacji_Autor.objects.filter(rekord=zgloszenie)
    ]


@pytest.mark.django_db
def test_lista_z_pdf_bez_autora_uczelni_prosi_o_dodanie(
    client, uczelnia, typy_odpowiedzialnosci
):
    """Z pliku nie rozpoznano autora uczelni: krótki komunikat „Dodaj co
    najmniej jednego autora z uczelni”, bez odsyłania do wpisywania listy od
    nowa; sama lista z pliku nie przejdzie walidacji."""
    res = _do_kroku_autorow_z_pdf(client)
    formset = res.context["wizard"]["form"]
    assert formset.z_pdf
    assert not formset.ma_autora_uczelni
    tresc = res.content.decode()
    assert "Dodaj co najmniej jednego autora z uczelni (z bazy BPP)" in tresc
    assert "Zacznij listę od nowa" not in tresc

    res = _wyslij(
        client,
        "3",
        {
            "3-TOTAL_FORMS": str(len(formset.forms)),
            "3-INITIAL_FORMS": "0",
            **{f"3-{nr}-rok": "2023" for nr in range(len(formset.forms))},
        },
    )
    assert res.context["wizard"]["steps"].current == "3"
    bledy = res.context["wizard"]["form"].non_form_errors().as_data()
    assert [b.code for b in bledy] == ["brak_autora_uczelni"]


@pytest.mark.django_db
def test_lista_z_pdf_dopisany_autor_z_bazy(
    client,
    uczelnia,
    typy_odpowiedzialnosci,
    aktualna_jednostka,
    autor_uczelni_spoza_pliku,
):
    """Pod listą z pliku dopisuje się autora z bazy BPP — trafia na koniec
    listy; wiersze z pliku zostają bez zmian (spreparowane wartości
    i ``DELETE`` przy wierszach z pliku są ignorowane)."""
    _do_kroku_autorow_z_pdf(client)
    res = _wyslij(
        client,
        "3",
        {
            "3-TOTAL_FORMS": "4",
            "3-INITIAL_FORMS": "0",
            "3-0-rok": "2023",
            "3-0-imiona": "Podmienione",
            "3-0-nazwisko": "Podmienione",
            "3-0-DELETE": "on",
            "3-1-rok": "2023",
            "3-1-rodzaj": "spoza",
            # Dopisany autor z bazy.
            "3-2-rok": "2023",
            "3-2-autor": str(autor_uczelni_spoza_pliku.pk),
            "3-2-jednostka": str(aktualna_jednostka.pk),
            # Dopisany i usunięty.
            "3-3-rok": "2023",
            "3-3-autor": str(autor_uczelni_spoza_pliku.pk),
            "3-3-jednostka": str(aktualna_jednostka.pk),
            "3-3-DELETE": "on",
        },
    )
    assert res.context["wizard"]["steps"].current == "4"
    _wyslij(client, "4", {"4-opl_pub_cost_free": "true"})

    assert _zapisani_autorzy() == [
        (None, "Jan Maria Kowalski"),
        (None, "Anna Nowak"),
        (autor_uczelni_spoza_pliku, str(autor_uczelni_spoza_pliku)),
    ]


@pytest.mark.django_db
def test_lista_z_pdf_dopisany_wiersz_tylko_z_bazy(
    client, uczelnia, typy_odpowiedzialnosci, autor_uczelni_spoza_pliku
):
    """Dopisać można tylko autora z bazy — spreparowany wiersz „spoza bazy”
    jest traktowany jak wiersz z bazy bez autora (błąd)."""
    _do_kroku_autorow_z_pdf(client)
    res = _wyslij(
        client,
        "3",
        {
            "3-TOTAL_FORMS": "3",
            "3-INITIAL_FORMS": "0",
            "3-0-rok": "2023",
            "3-1-rok": "2023",
            "3-2-rok": "2023",
            "3-2-rodzaj": "spoza",
            "3-2-nazwisko": "Dopisany",
        },
    )
    assert res.context["wizard"]["steps"].current == "3"
    form = res.context["wizard"]["form"].forms[2]
    assert form.errors == {"autor": ["Wybierz autora z bazy."]}
    assert not Zgloszenie_Publikacji.objects.exists()


@pytest.mark.django_db
def test_lista_z_pdf_osoba_spoza_bazy_wskazana_w_bazie(
    client,
    uczelnia,
    typy_odpowiedzialnosci,
    aktualna_jednostka,
    autor_uczelni_spoza_pliku,
):
    """„To autor z uczelni — wskaż w bazie”: osoba spoza bazy z pliku staje
    się autorem z bazy na swoim miejscu listy."""
    _do_kroku_autorow_z_pdf(client)
    res = _wyslij(
        client,
        "3",
        {
            "3-TOTAL_FORMS": "2",
            "3-INITIAL_FORMS": "0",
            "3-0-rok": "2023",
            "3-0-rodzaj": "bpp",
            "3-0-autor": str(autor_uczelni_spoza_pliku.pk),
            "3-0-jednostka": str(aktualna_jednostka.pk),
            "3-0-nazwisko": "Podmienione",
            "3-1-rok": "2023",
        },
    )
    assert res.context["wizard"]["steps"].current == "4"
    _wyslij(client, "4", {"4-opl_pub_cost_free": "true"})

    assert _zapisani_autorzy() == [
        (autor_uczelni_spoza_pliku, str(autor_uczelni_spoza_pliku)),
        (None, "Anna Nowak"),
    ]


@pytest.mark.django_db
def test_lista_z_pdf_wskazany_autor_z_dyscyplina_bez_dyscypliny_to_blad(
    client,
    uczelnia,
    typy_odpowiedzialnosci,
    aktualna_jednostka,
    autor_uczelni_spoza_pliku,
    dyscyplina1,
):
    """„Wskaż w bazie” autora z dyscypliną na rok pracy bez wybrania
    dyscypliny — błąd przy polu (krok zostaje), nie błąd serwera."""
    Autor_Dyscyplina.objects.create(
        autor=autor_uczelni_spoza_pliku, rok=2023, dyscyplina_naukowa=dyscyplina1
    )
    _do_kroku_autorow_z_pdf(client)
    dane = {
        "3-TOTAL_FORMS": "2",
        "3-INITIAL_FORMS": "0",
        "3-0-rok": "2023",
        "3-0-rodzaj": "bpp",
        "3-0-autor": str(autor_uczelni_spoza_pliku.pk),
        "3-0-jednostka": str(aktualna_jednostka.pk),
        "3-1-rok": "2023",
    }
    res = _wyslij(client, "3", dane)

    assert res.status_code == 200
    assert res.context["wizard"]["steps"].current == "3"
    form = res.context["wizard"]["form"].forms[0]
    assert "nie może być puste" in str(form.errors["dyscyplina_naukowa"])

    res = _wyslij(client, "3", {**dane, "3-0-dyscyplina_naukowa": str(dyscyplina1.pk)})
    assert res.context["wizard"]["steps"].current == "4"


@pytest.mark.django_db
def test_kreator_bez_pdf_jak_dotad(client, uczelnia):
    client.get(reverse(URL_KREATORA))
    _wyslij(client, "0", {"0-rodzaj": "ARTYKUL"})
    _wyslij(client, "1", {"1-forma_dostepu": "OTWARTY"})
    res = _wyslij(
        client,
        "2",
        {
            "2-tytul_oryginalny": "Tytuł",
            "2-rok": "2023",
            "2-email": "test@test.pl",
            "2-strona_www": "https://example.com/",
        },
    )

    formset = res.context["wizard"]["form"]
    assert len(formset.forms) == 1
    assert formset.forms[0].initial == {"rok": 2023, "rodzaj": "bpp"}
    assert not formset.z_pdf
