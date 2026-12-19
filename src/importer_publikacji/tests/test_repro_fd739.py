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
