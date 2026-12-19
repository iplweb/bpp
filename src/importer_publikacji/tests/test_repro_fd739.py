"""FD#739: streszczenia z CrossRef przy wzbogacaniu z PBN.

1. Streszczenie z CrossRef zapisywało się bez języka, a do PBN szło ze
   znacznikami JATS (``<jats:p>``). W BPP zostaje oryginał z CrossRef —
   znaczniki zdejmuje wysyłka do PBN (``pbn_api/tests/test_repro_fd739.py``). Wzbogacanie z PBN nie
   łączyło go z angielskim streszczeniem z PBN: pokazywało „brak w BPP”
   (angielskie) i „brak w źródle” (bez języka), a przeniesienie dokładało
   drugie streszczenie — redaktor kasował stare ręcznie.
"""

import copy
import re

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Jezyk
from bpp.util.text import streszczenie_bez_jats
from crossref_bpp.models import CrossrefAPICache
from importer_publikacji.providers.crossref import CrossRefProvider
from importer_publikacji.wzbogacanie import zrodla
from importer_publikacji.wzbogacanie.pola import (
    BRAK_W_BPP,
    BRAK_W_ZRODLE,
    ROZNE,
    ZGODNE,
    porownaj,
    zastosuj,
)
from pbn_api.models import Publication

pytestmark = pytest.mark.django_db

UID = "5e709189878c28a04737dc6f"

TEKST_EN = (
    "Adults treated for hematological malignancies may experience clinically "
    "significant posttraumatic stress symptoms during intensive treatment. "
    "We conducted a systematic review and meta-analysis to estimate the "
    "prevalence of these symptoms in adult patients."
)
JATS_EN = (
    "<jats:title>Abstract</jats:title> <jats:p>Adults treated for "
    "hematological malignancies may experience clinically significant "
    "posttraumatic stress symptoms during intensive treatment. We conducted "
    "a systematic review and meta-analysis to estimate the prevalence of "
    "these symptoms in adult patients.</jats:p>"
)


def _pbn(**pola):
    obiekt = {
        "title": "Tytuł pracy",
        "year": 2026,
        "type": "ARTICLE",
        "mainLanguage": "eng",
        "journal": {"title": "Czasopismo"},
    }
    obiekt.update(pola)
    return [
        {
            "current": True,
            "createdTime": "2026-07-06T10:00:00.000+00:00",
            "versionHash": "11111111-1111-4111-8111-111111111111",
            "object": obiekt,
        }
    ]


@pytest.fixture
def angielski(jezyki):
    jezyk = Jezyk.objects.get(skrot="ang.")
    jezyk.pbn_uid = baker.make("pbn_api.Language", code="eng")
    jezyk.save()
    return jezyk


@pytest.fixture
def rekord(wydawnictwo_ciagle, uczelnia):
    pbn = Publication.objects.create(mongoId=UID, status="ACTIVE", versions=[])
    wydawnictwo_ciagle.tytul_oryginalny = "Tytuł pracy"
    wydawnictwo_ciagle.pbn_uid = pbn
    wydawnictwo_ciagle.save()
    return wydawnictwo_ciagle


def _wiersze(rekord, uczelnia, **pola):
    Publication.objects.filter(pk=UID).update(versions=copy.deepcopy(_pbn(**pola)))
    rekord.refresh_from_db()
    dane = zrodla.pobierz_z_pbn(rekord, uczelnia)
    return porownaj(rekord, dane.publikacja, pola=["streszczenie"])


# --- 1. Streszczenie ---------------------------------------------------------


def test_jats_z_crossref_jest_czyszczony():
    assert streszczenie_bez_jats(JATS_EN) == TEKST_EN
    # Streszczenie strukturalne: nagłówki części zostają jako akapity.
    assert streszczenie_bez_jats(
        "<jats:sec><jats:title>Background</jats:title><jats:p>Tekst "
        "<jats:italic>N</jats:italic> = 5 &amp; p &lt;0.05.</jats:p></jats:sec>"
    ) == ("Background\n\nTekst N = 5 & p <0.05.")


def test_strazniczy_czysty_tekst_i_nawiasy_zostaja():
    assert streszczenie_bez_jats("Wynik <30 IU/dL i ct<or ≥15K.") == (
        "Wynik <30 IU/dL i ct<or ≥15K."
    )
    assert streszczenie_bez_jats("") == ""
    assert streszczenie_bez_jats(None) is None


def test_strazniczy_tekst_bez_jats_bez_zmian():
    """Streszczenia z PBN z zakodowanym HTML-em wracają do PBN takie, jakie
    przyszły (żadnych nowych różnic przy porównaniu)."""
    z_pbn = '<ns3:p>&lt;p style="x"&gt;Tekst&lt;/p&gt;</ns3:p>'
    assert streszczenie_bez_jats(z_pbn) == z_pbn
    assert streszczenie_bez_jats("Akapit 1.\n\nAkapit  2.") == "Akapit 1.\n\nAkapit  2."


def test_strazniczy_crossref_provider_zostawia_oryginal(sample_crossref_data):
    """W BPP zostaje oryginał z CrossRef — porównanie z CrossRef nie pokaże
    sztucznej różnicy."""
    doi = "10.1234/fd739"
    dane = dict(sample_crossref_data, abstract=JATS_EN, DOI=doi)
    CrossrefAPICache.objects.create(doi=doi, data=dane)

    assert CrossRefProvider().fetch(doi).abstract == JATS_EN


def test_skopiuj_streszczenie_z_crossref_z_jezykiem(
    admin_client, wydawnictwo_ciagle, angielski
):
    """Przycisk „Skopiuj wartość do rekordu” w porównaniu z CrossRef."""
    from bpp.models import Rekord

    rekord = Rekord.objects.get_original(wydawnictwo_ciagle)
    res = admin_client.post(
        reverse("bpp:api_ustaw_streszczenie"),
        {"rekord": rekord.form_post_pk, "streszczenie": JATS_EN},
    )

    assert res.status_code == 200
    s = wydawnictwo_ciagle.streszczenia.get()
    assert s.streszczenie == JATS_EN
    assert s.jezyk_streszczenia == angielski


def test_streszczenie_bez_jezyka_jest_zastepowane_z_pbn(rekord, uczelnia, angielski):
    """Scenariusz ze zgłoszenia: w BPP streszczenie z CrossRef (JATS, bez
    języka), w PBN angielskie. Jeden wiersz „różne”; przeniesienie zastępuje
    stare streszczenie — w rekordzie zostaje jedno, z językiem."""
    # Jak na zrzucie: po zdjęciu znaczników tekst różni się odstępami.
    rekord.streszczenia.create(
        streszczenie=JATS_EN.replace(
            "patients.", "patients ( <jats:italic>N</jats:italic> = 941)."
        )
    )

    w = _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})
    streszczenia = [x for x in w if x.klucz.startswith("streszczenie")]

    assert [(x.etykieta, x.status) for x in streszczenia] == [
        ("Streszczenie (angielski)", ROZNE)
    ]
    assert "nie ma określonego języka" in streszczenia[0].uwaga
    zastosuj(rekord, w, [streszczenia[0].wartosc_wyboru])

    s = rekord.streszczenia.get()
    assert (s.streszczenie, s.jezyk_streszczenia) == (TEKST_EN, angielski)


def test_ten_sam_tekst_bez_jezyka_dostaje_jezyk(rekord, uczelnia, angielski):
    rekord.streszczenia.create(streszczenie=TEKST_EN)

    w = _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})
    (wiersz,) = [x for x in w if x.klucz.startswith("streszczenie")]

    # Tekst ten sam — to nie różnica (komparator PBN jej nie zgłasza), ale
    # można ustawić język.
    assert wiersz.status == ZGODNE
    assert wiersz.mozna_przeniesc
    zastosuj(rekord, w, [wiersz.wartosc_wyboru])
    assert rekord.streszczenia.get().jezyk_streszczenia == angielski


def test_strazniczy_streszczenie_bez_jezyka_w_innym_jezyku_zostaje(
    rekord, uczelnia, angielski
):
    """Polskie streszczenie bez języka nie jest odpowiednikiem angielskiego —
    przeniesienie dodaje angielskie obok, polskie zostaje."""
    polskie = (
        "Dorośli leczeni z powodu nowotworów hematologicznych mogą "
        "doświadczać istotnych objawów stresu pourazowego."
    )
    rekord.streszczenia.create(streszczenie=polskie)

    w = _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})
    po_kluczu = {x.klucz: x for x in w}

    assert po_kluczu["streszczenie-0"].status == BRAK_W_BPP
    assert po_kluczu["streszczenie-bpp-0"].status == BRAK_W_ZRODLE
    zastosuj(rekord, w, [po_kluczu["streszczenie-0"].wartosc_wyboru])
    assert rekord.streszczenia.count() == 2


def test_strazniczy_streszczenie_z_jezykiem_nie_jest_zastepowane(
    rekord, uczelnia, angielski
):
    rekord.streszczenia.create(
        streszczenie="Another abstract.", jezyk_streszczenia=angielski
    )

    w = _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})
    (wiersz,) = [x for x in w if x.klucz.startswith("streszczenie")]

    assert wiersz.status == ROZNE
    zastosuj(rekord, w, [wiersz.wartosc_wyboru])
    assert rekord.streszczenia.count() == 2


def test_ekran_wzbogacania_opcja_jezyka_nie_jest_roznica(
    admin_client, rekord, uczelnia, angielski
):
    """Na ekranie „Wzbogać z PBN” przy zgodnym streszczeniu bez języka jest
    pole wyboru, którego „Zaznacz wszystkie różnice” nie zaznacza."""
    rekord.streszczenia.create(streszczenie=TEKST_EN)
    Publication.objects.filter(pk=UID).update(
        versions=_pbn(abstracts={"eng": TEKST_EN})
    )

    res = admin_client.get(
        reverse("admin:bpp_wydawnictwo_ciagle_wzbogac", args=(rekord.pk, "pbn"))
    )

    tresc = res.content.decode()
    assert res.status_code == 200
    # Atrybut na samym polu wyboru (napis „data-porzadkuje” jest też w JS).
    assert re.search(r'<input[^>]*value="streszczenie-0:[^"]*" data-porzadkuje', tresc)


# --- Druga runda (recenzja) --------------------------------------------------


def test_zakladka_crossref_ustawia_jezyk_streszczenia_z_jats(
    rekord, angielski, sample_crossref_data
):
    """„Wzbogać z CrossRef”, rekord ze streszczeniem z JATS bez języka:
    ten sam tekst — wiersz zgodny z opcją ustawienia języka (wykrytego
    z treści); tekst zostaje, bez dokładania drugiego streszczenia."""
    doi = "10.1234/fd739-b"
    CrossrefAPICache.objects.create(
        doi=doi, data=dict(sample_crossref_data, abstract=JATS_EN, DOI=doi)
    )
    rekord.streszczenia.create(streszczenie=JATS_EN)

    w = porownaj(rekord, CrossRefProvider().fetch(doi), pola=["streszczenie"])

    assert [(x.status, x.porzadkuje) for x in w] == [(ZGODNE, True)]
    zastosuj(rekord, w, [w[0].wartosc_wyboru])
    s = rekord.streszczenia.get()
    assert (s.streszczenie, s.jezyk_streszczenia) == (JATS_EN, angielski)


def test_angielskie_z_polskim_slowem_nie_jest_nadpisywane_polskim(
    rekord, uczelnia, angielski
):
    """Angielskie streszczenie bez języka ze słowem „Kraków” paruje się
    z angielskim z PBN, nie z polskim (polski znak ≠ polski tekst)."""
    tekst = TEKST_EN + " The study was conducted in Kraków."
    rekord.streszczenia.create(streszczenie=tekst)
    polskie = "Dorośli leczeni z powodu nowotworów hematologicznych w Krakowie."

    w = {
        x.etykieta: x
        for x in _wiersze(rekord, uczelnia, abstracts={"pol": polskie, "eng": TEKST_EN})
        if x.klucz.startswith("streszczenie")
    }

    assert w["Streszczenie (polski)"].status == BRAK_W_BPP
    assert w["Streszczenie (angielski)"].status == ROZNE
    zastosuj(rekord, list(w.values()), [w["Streszczenie (polski)"].wartosc_wyboru])
    assert rekord.streszczenia.filter(streszczenie=tekst).exists()
    assert rekord.streszczenia.count() == 2


def test_ustawienie_jezyka_nie_zmienia_tekstu(rekord, uczelnia, angielski):
    """Opcja „ustaw język” zostawia tekst z BPP (z akapitami)."""
    z_akapitami = TEKST_EN.replace(" We conducted", "\n\nWe conducted")
    rekord.streszczenia.create(streszczenie=z_akapitami)

    w = _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})
    (wiersz,) = [x for x in w if x.klucz.startswith("streszczenie")]
    zastosuj(rekord, w, [wiersz.wartosc_wyboru])

    s = rekord.streszczenia.get()
    assert (s.streszczenie, s.jezyk_streszczenia) == (z_akapitami, angielski)


# --- Trzecia runda (recenzja Codex) -----------------------------------------


def test_crossref_przy_kilku_streszczeniach_zastepuje_to_bez_jezyka(
    rekord, angielski, sample_crossref_data
):
    """Rekord ma polskie streszczenie (z językiem) i angielskie z CrossRef bez
    języka; CrossRef daje zmienioną wersję angielskiego. Odpowiednik szukany
    jest w języku wykrytym z treści — zastąpienie, nie trzecie streszczenie."""
    polski = Jezyk.objects.get(skrot="pol.")
    rekord.streszczenia.create(
        streszczenie="Dorośli leczeni z powodu nowotworów hematologicznych mogą "
        "doświadczać istotnych objawów stresu pourazowego w trakcie leczenia.",
        jezyk_streszczenia=polski,
    )
    rekord.streszczenia.create(streszczenie=JATS_EN.replace("adult", "older adult"))
    doi = "10.1234/fd739-c"
    CrossrefAPICache.objects.create(
        doi=doi, data=dict(sample_crossref_data, abstract=JATS_EN, DOI=doi)
    )

    w = porownaj(rekord, CrossRefProvider().fetch(doi), pola=["streszczenie"])
    (wiersz,) = [x for x in w if x.klucz == "streszczenie-0"]

    assert wiersz.status == ROZNE
    assert "nie ma określonego języka" in wiersz.uwaga
    zastosuj(rekord, w, [wiersz.wartosc_wyboru])
    assert rekord.streszczenia.count() == 2
    assert rekord.streszczenia.get(streszczenie=JATS_EN).jezyk_streszczenia == (
        angielski
    )


def test_zmiana_rekordu_po_podgladzie_nie_zmienia_dodania_w_zastapienie(
    rekord, uczelnia, angielski
):
    """Podgląd: „doda kolejne” (streszczenie w BPP ma język). Zanim redaktor
    zatwierdzi, ktoś usuwa ten język — zatwierdzenie nie może teraz
    zastąpić streszczenia, którego redaktor chciał nie ruszać."""
    stare = rekord.streszczenia.create(
        streszczenie=TEKST_EN.replace("adult", "older adult"),
        jezyk_streszczenia=angielski,
    )
    podglad = _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})
    (wiersz,) = [x for x in podglad if x.klucz.startswith("streszczenie")]
    assert "doda kolejne" in wiersz.uwaga

    rekord.streszczenia.filter(pk=stare.pk).update(jezyk_streszczenia=None)
    teraz = _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})
    zastosuj(rekord, teraz, [wiersz.wartosc_wyboru])

    assert rekord.streszczenia.get(pk=stare.pk).streszczenie == stare.streszczenie


def test_krotkie_streszczenie_bez_jezyka_nie_jest_zastepowane(
    rekord, uczelnia, angielski
):
    """Za krótkie, żeby wiarygodnie rozpoznać język — zostaje, przeniesienie
    dodaje streszczenie z PBN obok."""
    rekord.streszczenia.create(streszczenie="Posttraumatic stress in adults.")

    w = _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})
    (wiersz,) = [x for x in w if x.klucz == "streszczenie-0"]

    assert wiersz.status == BRAK_W_BPP
    zastosuj(rekord, w, [wiersz.wartosc_wyboru])
    assert rekord.streszczenia.count() == 2


# --- Czwarta runda (recenzja Codex, gpt-6.3-astra xhigh) ---------------------


def test_indeks_gorny_nie_zmienia_liczb():
    assert (
        streszczenie_bez_jats(
            "<jats:p>10<jats:sup>3</jats:sup> CFU/mL, 10<jats:sup>−6</jats:sup> M, "
            "Ca<jats:sup>2+</jats:sup>, ref<jats:sup>1,2</jats:sup>, "
            "19<jats:sup>th</jats:sup> century, CO<jats:sub>2</jats:sub></jats:p>"
        )
        == "10³ CFU/mL, 10⁻⁶ M, Ca²⁺, ref^(1,2), 19th century, CO2"
    )


@pytest.mark.parametrize(
    "jats",
    [
        "<jats:sec><jats:title>Abstract</jats:title><jats:p>Same text.</jats:p>"
        "</jats:sec>",
        "<jats:title><jats:bold>Abstract</jats:bold></jats:title>"
        "<jats:p>Same text.</jats:p>",
    ],
)
def test_naglowek_abstract_w_sekcji_i_pogrubiony(jats):
    assert streszczenie_bez_jats(jats) == "Same text."


def test_puste_po_zdjeciu_znacznikow_nie_zastepuje_streszczenia(
    rekord, uczelnia, angielski
):
    rekord.streszczenia.create(streszczenie=TEKST_EN)

    w = _wiersze(
        rekord,
        uczelnia,
        abstracts={"eng": "<jats:title>Abstract</jats:title><jats:p> </jats:p>"},
    )

    assert [(x.klucz, x.status) for x in w] == [("streszczenie-bpp-0", BRAK_W_ZRODLE)]


def test_rumunski_nie_jest_rosyjskim(rekord, uczelnia, angielski):
    """Wykryty kod „ro” nie może trafić na „ros.” (dopasowanie po początku
    skrótu) — rumuńskie streszczenie nie zostaje zastąpione rosyjskim."""
    rosyjski = Jezyk.objects.get(skrot="ros.")
    rosyjski.pbn_uid = baker.make("pbn_api.Language", code="rus")
    rosyjski.save()
    rumunskie = (
        "Adulții tratați pentru malignități hematologice pot prezenta simptome "
        "semnificative de stres posttraumatic în timpul tratamentului intensiv. "
        "Am efectuat o analiză sistematică pentru a estima prevalența acestora."
    )
    rekord.streszczenia.create(streszczenie=rumunskie)
    rosyjskie = (
        "Взрослые, получающие лечение по поводу гематологических "
        "злокачественных новообразований, могут испытывать симптомы стресса."
    )

    w = {x.klucz: x for x in _wiersze(rekord, uczelnia, abstracts={"rus": rosyjskie})}

    assert w["streszczenie-0"].status == BRAK_W_BPP
    assert not w["streszczenie-0"].zastepuje
    assert w["streszczenie-bpp-0"].status == BRAK_W_ZRODLE


def test_ten_sam_tekst_ma_pierwszenstwo_przed_jezykiem(rekord, uczelnia, angielski):
    """BPP: A bez języka. PBN: najpierw angielskie B, potem A. A paruje się
    z identycznym A, nie z B po języku — niezależnie od kolejności."""
    polski = Jezyk.objects.get(skrot="pol.")
    from pbn_api.models import Language

    polski.pbn_uid = Language.objects.filter(code="pol").first() or baker.make(
        Language, code="pol"
    )
    polski.save()
    rekord.streszczenia.create(streszczenie=TEKST_EN)
    inne = TEKST_EN.replace("adult patients", "older adult patients")

    w = {
        x.klucz: x
        for x in _wiersze(rekord, uczelnia, abstracts={"eng": inne, "pol": TEKST_EN})
    }

    assert w["streszczenie-0"].status == BRAK_W_BPP
    assert not w["streszczenie-0"].zastepuje
    assert w["streszczenie-1"].status == ZGODNE
    assert "streszczenie-bpp-0" not in w


def test_akapity_html_i_jats_to_ten_sam_tekst(rekord, uczelnia, angielski):
    pierwsze, drugie = TEKST_EN.split(" We conducted")
    rekord.streszczenia.create(
        streszczenie=f"<p>{pierwsze}</p><p>We conducted{drugie}</p>",
        jezyk_streszczenia=angielski,
    )

    w = _wiersze(
        rekord,
        uczelnia,
        abstracts={
            "eng": f"<jats:p>{pierwsze}</jats:p><jats:p>We conducted{drugie}</jats:p>"
        },
    )

    assert [(x.klucz, x.status) for x in w] == [("streszczenie-0", ZGODNE)]


def test_kolumna_bpp_pokazuje_tekst_rekordu(rekord, uczelnia, angielski):
    rekord.streszczenia.create(streszczenie=JATS_EN, jezyk_streszczenia=angielski)

    (wiersz,) = _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})

    assert wiersz.status == ZGODNE
    assert "<jats:p>" in wiersz.bpp


def test_ustaw_jezyk_nie_trafia_w_inne_streszczenie(rekord, uczelnia, angielski):
    """Podgląd: „ustaw język” dla streszczenia X. Ktoś je kasuje i wpisuje
    nowe o tym samym tekście — stare zatwierdzenie go nie rusza."""
    stare = rekord.streszczenia.create(streszczenie=TEKST_EN)
    (wiersz,) = _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})
    assert wiersz.porzadkuje

    stare.delete()
    nowe = rekord.streszczenia.create(streszczenie=TEKST_EN)
    zastosuj(
        rekord,
        _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN}),
        [wiersz.wartosc_wyboru],
    )

    nowe.refresh_from_db()
    assert nowe.jezyk_streszczenia is None


def test_zmiana_akapitow_po_podgladzie_nie_jest_nadpisana(rekord, uczelnia, angielski):
    stare = rekord.streszczenia.create(
        streszczenie=TEKST_EN.replace("adult patients", "older adult patients")
    )
    (wiersz,) = [
        x
        for x in _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})
        if x.klucz == "streszczenie-0"
    ]
    assert wiersz.zastepuje

    poprawione = stare.streszczenie.replace(" We conducted", "\n\nWe conducted")
    rekord.streszczenia.filter(pk=stare.pk).update(streszczenie=poprawione)
    zastosuj(
        rekord,
        _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN}),
        [wiersz.wartosc_wyboru],
    )

    assert rekord.streszczenia.get(pk=stare.pk).streszczenie == poprawione


# --- Piąta runda (recenzje Fable 5 i Codex, PR 1495) -------------------------

POLSKIE = (
    "Dorośli leczeni z powodu nowotworów hematologicznych mogą doświadczać "
    "klinicznie istotnych objawów stresu pourazowego podczas intensywnego "
    "leczenia. Przeprowadziliśmy przegląd systematyczny i metaanalizę, aby "
    "oszacować częstość tych objawów u dorosłych pacjentów."
)


@pytest.fixture
def polski(jezyki):
    from pbn_api.models import Language

    jezyk = Jezyk.objects.get(skrot="pol.")
    jezyk.pbn_uid = Language.objects.filter(code="pol").first() or baker.make(
        Language, code="pol"
    )
    jezyk.save()
    return jezyk


def _streszczenia(w):
    return {x.klucz: x for x in w if x.klucz.startswith("streszczenie")}


def test_spacja_w_liczbie_to_roznica(rekord, uczelnia, angielski):
    """Granice akapitów bez znaczenia, ale spacja między liczbami tak."""
    rekord.streszczenia.create(
        streszczenie=TEKST_EN + " We studied 2 3-year-old patients.",
        jezyk_streszczenia=angielski,
    )

    w = _wiersze(
        rekord,
        uczelnia,
        abstracts={"eng": TEKST_EN + " We studied 23-year-old patients."},
    )

    assert _streszczenia(w)["streszczenie-0"].status == ROZNE


def test_jezyki_z_pamiecia_pyta_baze_raz_na_kod(angielski, django_assert_num_queries):
    from importer_publikacji.wzbogacanie.pola import JezykiZPamiecia

    jezyki = JezykiZPamiecia()
    assert jezyki.wykryty("en") == angielski
    with django_assert_num_queries(0):
        assert jezyki.wykryty("en") == angielski


def test_krotkie_ze_zrodla_nie_zastepuje_dlugiego(rekord, uczelnia, angielski):
    """Krótki tekst ze źródła (np. „Case report”) nie zastępuje pełnego
    streszczenia — to nie jest jego wersja, tylko coś innego."""
    rekord.streszczenia.create(streszczenie=TEKST_EN)

    w = _streszczenia(
        _wiersze(rekord, uczelnia, abstracts={"eng": "Case report of one patient."})
    )

    assert not w["streszczenie-0"].zastepuje
    zastosuj(rekord, list(w.values()), [w["streszczenie-0"].wartosc_wyboru])
    assert rekord.streszczenia.filter(streszczenie=TEKST_EN).exists()


def test_dwujezyczne_nie_traci_czesci_polskiej(rekord, uczelnia, angielski):
    """Angielski akapit z polskim zdaniem — wykrywany jako angielski, ale za
    mało podobny do samego angielskiego z PBN, żeby go zastąpić."""
    dwujezyczne = TEKST_EN + (
        "\n\nDorośli leczeni z powodu nowotworów hematologicznych mogą "
        "doświadczać istotnych objawów stresu pourazowego podczas leczenia."
    )
    rekord.streszczenia.create(streszczenie=dwujezyczne)

    w = _streszczenia(_wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN}))

    assert not w["streszczenie-0"].zastepuje
    zastosuj(rekord, list(w.values()), [w["streszczenie-0"].wartosc_wyboru])
    assert rekord.streszczenia.filter(streszczenie=dwujezyczne).exists()


def test_z_kilku_bez_jezyka_zastepowane_najbardziej_podobne(
    rekord, uczelnia, angielski
):
    redakcyjne = (
        "This editorial summary describes the scope of the study, its main "
        "limitations and the clinical relevance of the findings for the "
        "treatment of haematological patients in Poland."
    )
    rekord.streszczenia.create(streszczenie=redakcyjne)
    z_crossref = rekord.streszczenia.create(
        streszczenie=TEKST_EN.replace("adult patients", "older adult patients")
    )

    w = _streszczenia(_wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN}))
    assert w["streszczenie-0"].zastepuje
    zastosuj(rekord, list(w.values()), [w["streszczenie-0"].wartosc_wyboru])

    assert rekord.streszczenia.get(pk=z_crossref.pk).streszczenie == TEKST_EN
    assert rekord.streszczenia.filter(streszczenie=redakcyjne).exists()


def test_zakodowany_pusty_html_z_pbn_jest_pomijany(rekord, uczelnia, angielski):
    rekord.streszczenia.create(streszczenie=TEKST_EN)

    w = _wiersze(
        rekord,
        uczelnia,
        abstracts={"eng": "<ns3:p>&lt;p&gt;&lt;br/&gt;&lt;/p&gt;</ns3:p>"},
    )

    assert [(x.klucz, x.status) for x in w] == [("streszczenie-bpp-0", BRAK_W_ZRODLE)]


def test_ustaw_jezyk_nie_proponuje_jezyka_innego_niz_tekst(
    rekord, uczelnia, angielski, polski
):
    """Angielski tekst bez języka, w PBN ten sam pod „pol” (dawny eksport
    wysyłał go z językiem publikacji) — bez propozycji „ustaw polski”."""
    rekord.streszczenia.create(streszczenie=TEKST_EN)

    (wiersz,) = _wiersze(rekord, uczelnia, abstracts={"pol": TEKST_EN})

    assert wiersz.status == ZGODNE
    assert not wiersz.mozna_przeniesc


def test_identyczne_teksty_paruja_sie_po_jezyku(rekord, uczelnia, angielski, polski):
    rekord.streszczenia.create(streszczenie=TEKST_EN)
    rekord.streszczenia.create(streszczenie=TEKST_EN, jezyk_streszczenia=angielski)

    w = _streszczenia(
        _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN, "pol": TEKST_EN})
    )

    # „eng” trafia w angielskie, nie w to bez języka — nie ma propozycji
    # zrobienia drugiego angielskiego.
    assert w["streszczenie-0"].status == ZGODNE
    assert not w["streszczenie-0"].porzadkuje


def test_dodanie_w_innym_jezyku_niz_podglad_jest_pomijane(rekord, uczelnia, angielski):
    (wiersz,) = _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN})
    assert wiersz.status == BRAK_W_BPP

    # Między podglądem a zatwierdzeniem język znika ze słownika PBN.
    Jezyk.objects.filter(pk=angielski.pk).update(pbn_uid=None)
    zastosuj(
        rekord,
        _wiersze(rekord, uczelnia, abstracts={"eng": TEKST_EN}),
        [wiersz.wartosc_wyboru],
    )

    assert not rekord.streszczenia.exists()


@pytest.mark.parametrize(
    "jats,oczekiwane",
    [
        (
            "<jats:title><jats:bold>Abstract</jats:bold>:</jats:title>"
            "<jats:p>Same text.</jats:p>",
            "Same text.",
        ),
        (
            "<jats:abstract><jats:title>Abstract</jats:title>"
            "<jats:p>Same text.</jats:p></jats:abstract>",
            "Same text.",
        ),
        (
            "<jats:p><jats:inline-formula><mml:math><mml:msup><mml:mn>10</mml:mn>"
            "<mml:mn>3</mml:mn></mml:msup></mml:math></jats:inline-formula> CFU, "
            "<mml:mfrac><mml:mn>1</mml:mn><mml:mn>2</mml:mn></mml:mfrac></jats:p>",
            "10³ CFU, 1/2",
        ),
        (
            "<jats:p>Formula <jats:alternatives><jats:tex-math>$x^2$</jats:tex-math>"
            "<mml:math><mml:msup><mml:mi>x</mml:mi><mml:mn>2</mml:mn></mml:msup>"
            "</mml:math></jats:alternatives> end</jats:p>",
            "Formula x² end",
        ),
        (
            "<jats:list><jats:list-item>two</jats:list-item>"
            "<jats:list-item>three</jats:list-item></jats:list>",
            "two\n\nthree",
        ),
    ],
)
def test_wysylka_naglowki_wzory_listy(jats, oczekiwane):
    assert streszczenie_bez_jats(jats) == oczekiwane
