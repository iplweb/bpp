"""FD#722: dane Open Access z PBN poza licencją.

Wcześniej z bloku ``openAccess`` publikacji PBN zarówno „Wzbogać z PBN”,
jak i kreator importu brały wyłącznie licencję. Sposób udostępnienia, wersja
tekstu, czas udostępnienia, liczba miesięcy i data udostępnienia ginęły.
"""

import copy
import datetime

import pytest
from django.urls import reverse

from bpp.models import (
    Czas_Udostepnienia_OpenAccess,
    Licencja_OpenAccess,
    Tryb_OpenAccess_Wydawnictwo_Ciagle,
    Tryb_OpenAccess_Wydawnictwo_Zwarte,
    Wersja_Tekstu_OpenAccess,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
)
from importer_publikacji import openaccess_pbn
from importer_publikacji.providers.crossref import CrossRefProvider
from importer_publikacji.providers.pbn import publikacja_z_obiektu_wersji
from importer_publikacji.wzbogacanie import zrodla
from importer_publikacji.wzbogacanie.pola import (
    BRAK_W_BPP,
    BRAK_W_ZRODLE,
    KLUCZ_DATY_OA,
    NIEROZPOZNANE,
    ROZNE,
    ZGODNE,
    porownaj,
    zastosuj,
)
from importer_publikacji.zrodla import uzupelnij_brakujace_pola
from pbn_api.models import Publication

pytestmark = pytest.mark.django_db

UID = "6acf5a1ef9251008b9a32511"

#: Blok jak w rekordzie z FD#722 (UAFM, rekord 9033).
OA = {
    "mode": "OPEN_JOURNAL",
    "license": "CC_BY",
    "releaseDate": "2026-05-01T00:00:00Z",
    "textVersion": "FINAL_PUBLISHED",
    "releaseDateMode": "AT_PUBLICATION",
}

KLUCZE_OA = (
    "openaccess_tryb_dostepu",
    "openaccess_wersja_tekstu",
    "openaccess_czas_publikacji",
    KLUCZ_DATY_OA,
)


def _obiekt(oa=OA):
    obiekt = {
        "title": "Analysis of Prognostic Factors",
        "year": 2026,
        "type": "ARTICLE",
        "doi": "10.3390/jcm15093471",
        "journal": {"title": "Czasopismo", "eissn": "2077-0383"},
        "authors": {},
    }
    if oa is not None:
        obiekt["openAccess"] = copy.deepcopy(oa)
    return obiekt


def _publikacja(oa=OA):
    obiekt = _obiekt(oa)
    return publikacja_z_obiektu_wersji({"versions": []}, obiekt, UID)


def _po_kluczu(wiersze):
    return {w.klucz: w for w in wiersze}


@pytest.fixture
def slowniki(openaccess_data):
    return {
        "tryb": Tryb_OpenAccess_Wydawnictwo_Ciagle.objects.get(skrot="OPEN_JOURNAL"),
        "wersja": Wersja_Tekstu_OpenAccess.objects.get(skrot="FINAL_PUBLISHED"),
        "czas": Czas_Udostepnienia_OpenAccess.objects.get(skrot="AT_PUBLICATION"),
        "licencja": Licencja_OpenAccess.objects.get(skrot="CC-BY"),
    }


# --- „Wzbogać z PBN” -------------------------------------------------------


def test_wzbogacanie_pokazuje_wszystkie_pola_oa(wydawnictwo_ciagle, slowniki):
    """Reprodukcja: rekord z samą licencją, w PBN pełny blok Open Access."""
    wydawnictwo_ciagle.openaccess_licencja = slowniki["licencja"]
    wydawnictwo_ciagle.save()

    w = _po_kluczu(porownaj(wydawnictwo_ciagle, _publikacja()))

    assert w["openaccess_licencja"].status == ZGODNE
    for klucz in KLUCZE_OA:
        assert w[klucz].status == BRAK_W_BPP, klucz
        assert w[klucz].mozna_przeniesc, klucz
    assert w["openaccess_tryb_dostepu"].zrodlo == str(slowniki["tryb"])
    assert w[KLUCZ_DATY_OA].zrodlo == "01.05.2026"
    # Brak liczby miesięcy w PBN i w BPP — nie ma czego pokazywać.
    assert "openaccess_ilosc_miesiecy" not in w


def test_wzbogacanie_przenosi_wybrane_pola_oa(wydawnictwo_ciagle, slowniki):
    wiersze = porownaj(wydawnictwo_ciagle, _publikacja())
    w = _po_kluczu(wiersze)

    przeniesione, pominiete = zastosuj(
        wydawnictwo_ciagle, wiersze, [w[k].wartosc_wyboru for k in KLUCZE_OA]
    )

    assert len(przeniesione) == len(KLUCZE_OA)
    assert not pominiete
    r = Wydawnictwo_Ciagle.objects.get(pk=wydawnictwo_ciagle.pk)
    assert r.openaccess_tryb_dostepu == slowniki["tryb"]
    assert r.openaccess_wersja_tekstu == slowniki["wersja"]
    assert r.openaccess_czas_publikacji == slowniki["czas"]
    assert r.openaccess_data_opublikowania == datetime.date(2026, 5, 1)
    # Licencja nie była zaznaczona.
    assert r.openaccess_licencja is None

    po = _po_kluczu(porownaj(r, _publikacja()))
    for klucz in KLUCZE_OA:
        assert po[klucz].status == ZGODNE, klucz


def test_wzbogacanie_widok_przenosi_pola_oa(
    admin_client, wydawnictwo_ciagle, slowniki, uczelnia
):
    pub = Publication.objects.create(
        mongoId=UID,
        status="ACTIVE",
        versions=[
            {
                "current": True,
                "createdTime": "2026-10-14T10:35:06.765Z",
                "versionHash": "11111111-1111-4111-8111-111111111111",
                "object": _obiekt(),
            }
        ],
    )
    wydawnictwo_ciagle.pbn_uid = pub
    wydawnictwo_ciagle.save()
    url = reverse(
        "admin:bpp_wydawnictwo_ciagle_wzbogac", args=(wydawnictwo_ciagle.pk, "pbn")
    )

    res = admin_client.get(url)
    assert res.status_code == 200
    tresc = res.content.decode()
    for etykieta in (
        "OpenAccess: tryb dostępu",
        "OpenAccess: wersja tekstu",
        "OpenAccess: czas udostępnienia",
        "OpenAccess: data udostępnienia",
    ):
        assert etykieta in tresc

    dane = zrodla.pobierz_z_pbn(wydawnictwo_ciagle, uczelnia)
    w = _po_kluczu(porownaj(wydawnictwo_ciagle, dane.publikacja))
    res = admin_client.post(
        url,
        {
            "wersja": dane.wersja.identyfikator,
            "zrodlo_id": zrodla.identyfikator(
                wydawnictwo_ciagle, zrodla.PBN, dane.wersja.identyfikator
            ),
            "pole": [w["openaccess_tryb_dostepu"].wartosc_wyboru],
        },
        follow=True,
    )
    assert res.status_code == 200
    wydawnictwo_ciagle.refresh_from_db()
    assert wydawnictwo_ciagle.openaccess_tryb_dostepu == slowniki["tryb"]


def test_wzbogacanie_wydawnictwo_zwarte_uzywa_swojego_slownika_trybu(
    wydawnictwo_zwarte, openaccess_data
):
    oa = {**OA, "mode": "PUBLISHER_WEBSITE"}
    w = _po_kluczu(porownaj(wydawnictwo_zwarte, _publikacja(oa)))

    tryb = Tryb_OpenAccess_Wydawnictwo_Zwarte.objects.get(skrot="PUBLISHER_WEBSITE")
    assert w["openaccess_tryb_dostepu"].status == BRAK_W_BPP
    assert w["openaccess_tryb_dostepu"].zrodlo == str(tryb)
    assert w["openaccess_tryb_dostepu"].etykieta == "OpenAccess: tryb dostępu"


def test_wzbogacanie_nieznana_wartosc_nie_jest_przenoszona(
    wydawnictwo_ciagle, openaccess_data
):
    w = _po_kluczu(
        porownaj(wydawnictwo_ciagle, _publikacja({**OA, "textVersion": "NOWA"}))
    )

    assert w["openaccess_wersja_tekstu"].status == NIEROZPOZNANE
    assert w["openaccess_wersja_tekstu"].zrodlo == "NOWA"
    assert not w["openaccess_wersja_tekstu"].mozna_przeniesc


def test_wzbogacanie_embargo_miesiac_i_rok(wydawnictwo_ciagle, openaccess_data):
    """Udostępnienie po opublikowaniu: liczba miesięcy oraz miesiąc i rok
    bez dnia (FD#281) — pełna data w BPP zostaje wyczyszczona."""
    wydawnictwo_ciagle.openaccess_data_opublikowania = datetime.date(2020, 1, 1)
    wydawnictwo_ciagle.save()
    oa = {
        "mode": "OPEN_JOURNAL",
        "textVersion": "FINAL_PUBLISHED",
        "releaseDateMode": "AFTER_PUBLICATION",
        "months": 6,
        "releaseDateYear": 2026,
        "releaseDateMonth": "NOVEMBER",
    }
    wiersze = porownaj(wydawnictwo_ciagle, _publikacja(oa))
    w = _po_kluczu(wiersze)

    assert w["openaccess_ilosc_miesiecy"].status == BRAK_W_BPP
    assert w[KLUCZ_DATY_OA].status == ROZNE
    assert w[KLUCZ_DATY_OA].zrodlo == "11.2026"
    assert w[KLUCZ_DATY_OA].bpp == "01.01.2020"

    zastosuj(
        wydawnictwo_ciagle,
        wiersze,
        [w[k].wartosc_wyboru for k in ("openaccess_ilosc_miesiecy", KLUCZ_DATY_OA)],
    )
    r = Wydawnictwo_Ciagle.objects.get(pk=wydawnictwo_ciagle.pk)
    assert r.openaccess_ilosc_miesiecy == 6
    assert r.openaccess_data_opublikowania is None
    assert r.openaccess_rok_udostepnienia == 2026
    assert r.openaccess_miesiac_udostepnienia == 11


def test_wzbogacanie_brak_bloku_oa_w_pbn(wydawnictwo_ciagle, slowniki):
    wydawnictwo_ciagle.openaccess_tryb_dostepu = slowniki["tryb"]
    wydawnictwo_ciagle.save()

    w = _po_kluczu(porownaj(wydawnictwo_ciagle, _publikacja(oa=None)))

    assert w["openaccess_tryb_dostepu"].status == BRAK_W_ZRODLE
    assert "openaccess_wersja_tekstu" not in w


def test_crossref_nie_pokazuje_pol_oa_spoza_licencji(
    wydawnictwo_ciagle, slowniki, sample_crossref_data
):
    """Strażnik: CrossRef nie ma tych pól — bez wierszy „brak w źródle”."""
    from crossref_bpp.models import CrossrefAPICache

    doi = sample_crossref_data["DOI"]
    CrossrefAPICache.objects.create(doi=doi, data=sample_crossref_data)
    wydawnictwo_ciagle.openaccess_tryb_dostepu = slowniki["tryb"]
    wydawnictwo_ciagle.save()

    w = _po_kluczu(porownaj(wydawnictwo_ciagle, CrossRefProvider().fetch(doi)))

    for klucz in KLUCZE_OA:
        assert klucz not in w, klucz


# --- kreator importu ---------------------------------------------------------


@pytest.fixture
def utworz(
    importer_user,
    uczelnia,
    charaktery_formalne,
    jezyki,
    statusy_korekt,
    typy_kbn,
    zrodlo,
    openaccess_data,
):
    from bpp.models import Charakter_Formalny, Typ_KBN
    from importer_publikacji.views.publikacja import (
        _create_publication,
        _resolve_jezyk,
    )

    from .test_fd512_laczenie_zrodel import _sesja

    def _utworz(**dane):
        sesja = _sesja(importer_user, uczelnia=uczelnia)
        sesja.normalized_data = {"title": "Praca", "year": 2026, **dane}
        sesja.jezyk = _resolve_jezyk("en")
        sesja.charakter_formalny = Charakter_Formalny.objects.first()
        sesja.typ_kbn = Typ_KBN.objects.first()
        sesja.zrodlo = zrodlo
        sesja.save()
        rekord = _create_publication(sesja)
        rekord.refresh_from_db()
        return rekord

    return _utworz


def test_kreator_zapisuje_pola_oa_z_pbn(utworz):
    """Reprodukcja: nowy rekord z PBN dostawał tylko licencję."""
    publikacja = _publikacja()
    rekord = utworz(
        license_url=publikacja.license_url,
        pbn_open_access=publikacja.extra["pbn_open_access"],
    )

    assert rekord.openaccess_licencja.skrot == "CC-BY"
    assert rekord.openaccess_tryb_dostepu.skrot == "OPEN_JOURNAL"
    assert rekord.openaccess_wersja_tekstu.skrot == "FINAL_PUBLISHED"
    assert rekord.openaccess_czas_publikacji.skrot == "AT_PUBLICATION"
    assert rekord.openaccess_data_opublikowania == datetime.date(2026, 5, 1)


def test_kreator_nieznana_wartosc_nie_blokuje_utworzenia(utworz):
    rekord = utworz(pbn_open_access={**OA, "mode": "NIEZNANY"})

    assert rekord.openaccess_tryb_dostepu is None
    assert rekord.openaccess_wersja_tekstu.skrot == "FINAL_PUBLISHED"


def test_kreator_bez_danych_pbn_bez_zmian(utworz):
    """Strażnik: import z CrossRef (bez bloku z PBN) jak dotąd."""
    rekord = utworz()

    assert rekord.openaccess_tryb_dostepu is None
    assert rekord.openaccess_data_opublikowania is None


def test_pbn_jako_drugie_zrodlo_uzupelnia_dane_oa():
    """Import po DOI z CrossRef z PBN jako drugim źródłem."""
    glowne = _publikacja(oa=None)
    glowne.extra.pop(openaccess_pbn.KLUCZ)

    uzupelnione = uzupelnij_brakujace_pola(glowne, _publikacja())

    assert glowne.extra[openaccess_pbn.KLUCZ] == OA
    assert "dane Open Access" in uzupelnione


def test_opis_dla_redaktora(openaccess_data):
    opis = openaccess_pbn.opis_dla_redaktora(
        Wydawnictwo_Zwarte, {**OA, "mode": "NIEZNANY"}
    )

    po_etykiecie = {p["etykieta"]: p for p in opis}
    assert po_etykiecie["Tryb dostępu"]["zapisane"] is False
    assert po_etykiecie["Wersja tekstu"]["zapisane"] is True
    assert po_etykiecie["Data udostępnienia"]["wartosc"] == "01.05.2026"


def test_podsumowanie_kreatora_pokazuje_dane_oa(
    admin_client, importer_user, uczelnia, openaccess_data
):
    from importer_publikacji.views.steps import _review_context

    from .test_fd512_laczenie_zrodel import _sesja

    sesja = _sesja(importer_user, uczelnia=uczelnia)
    sesja.normalized_data = {"title": "Praca", "year": 2026, "pbn_open_access": OA}
    sesja.save()

    ctx = _review_context(None, sesja)

    etykiety = [p["etykieta"] for p in ctx["openaccess_pbn"]]
    assert "Tryb dostępu" in etykiety
    assert "Data udostępnienia" in etykiety


def test_publikacja_pbn_ma_blok_oa_w_extra():
    assert _publikacja().extra[openaccess_pbn.KLUCZ] == OA
    # Sama licencja: nic ponad ``license_url``.
    assert _publikacja({"license": "CC_BY"}).extra[openaccess_pbn.KLUCZ] is None


def test_wzbogacanie_zero_miesiecy_jest_widoczne(wydawnictwo_ciagle, openaccess_data):
    """Zero to prawidłowa liczba miesięcy — nie może wyglądać jak brak."""
    oa = {**OA, "releaseDateMode": "AFTER_PUBLICATION", "months": "0"}
    w = _po_kluczu(porownaj(wydawnictwo_ciagle, _publikacja(oa)))
    assert w["openaccess_ilosc_miesiecy"].status == BRAK_W_BPP
    assert w["openaccess_ilosc_miesiecy"].zrodlo == "0"

    wydawnictwo_ciagle.openaccess_ilosc_miesiecy = 0
    wydawnictwo_ciagle.save()
    w = _po_kluczu(porownaj(wydawnictwo_ciagle, _publikacja({**OA})))
    assert w["openaccess_ilosc_miesiecy"].status == BRAK_W_ZRODLE
    assert w["openaccess_ilosc_miesiecy"].bpp == "0"


def test_zepsuta_data_1970_z_pbn_jest_pomijana():
    oa = {**OA, "releaseDate": "1970-01-01T00:33:45Z"}
    assert openaccess_pbn.data_udostepnienia(oa) == (None, None, None)


def test_rok_spoza_zakresu_nie_kasuje_pelnej_daty(wydawnictwo_ciagle, openaccess_data):
    """Rok udostępnienia, którego model nie przyjmie, nie zastępuje
    poprawnej pełnej daty w BPP."""
    wydawnictwo_ciagle.openaccess_data_opublikowania = datetime.date(2024, 3, 1)
    wydawnictwo_ciagle.save()
    oa = {"releaseDateYear": 2999, "releaseDateMonth": "JANUARY"}

    assert openaccess_pbn.data_udostepnienia(oa) == (None, None, None)
    w = _po_kluczu(porownaj(wydawnictwo_ciagle, _publikacja(oa)))
    assert w[KLUCZ_DATY_OA].status == BRAK_W_ZRODLE
    assert not w[KLUCZ_DATY_OA].mozna_przeniesc
