"""FD#725: import pracowników jednej uczelni dopasowywał jednostkę innej uczelni.

Instalacja federacyjna (kilka uczelni w jednej bazie). Plik pracowników
uczelni A z jednostką „Wydział Nauk Społecznych”, której w A jeszcze nie ma,
trafiał prefiksem (``istartswith``) w „Wydział Nauk Społecznych i Filologii”
uczelni B — jako dopasowanie pewne, bez ekranu weryfikacji. Pracownicy A
dostawali zatrudnienie na wydziale B.
"""

import pytest
from model_bakery import baker

from bpp.models import Jednostka, Uczelnia
from import_common.core.jednostka import (
    sklasyfikuj_jednostke,
    sklasyfikuj_jednostke_niepelna,
)
from import_pracownikow.models import ImportPracownikow, ImportPracownikowJednostka
from import_pracownikow.pewnosc import STATUS_BRAK, STATUS_TWARDY
from import_pracownikow.pipeline.analyze import _zrodlo_jednostki_wiersza
from import_pracownikow.pipeline.integrate import _rozstrzygnij_jedna_decyzje

NAZWA_Z_PLIKU = "Wydział Nauk Społecznych"
NAZWA_W_INNEJ_UCZELNI = "Wydział Nauk Społecznych i Filologii"


@pytest.fixture
def dwie_uczelnie(db):
    vizja = baker.make(Uczelnia, nazwa="Uczelnia A", skrot="UA")
    uafm = baker.make(Uczelnia, nazwa="Uczelnia B", skrot="UB")
    obca = baker.make(
        Jednostka,
        nazwa=NAZWA_W_INNEJ_UCZELNI,
        skrot="WNSiF",
        uczelnia=uafm,
        widoczna=True,
        skupia_pracownikow=True,
    )
    return vizja, uafm, obca


def test_sklasyfikuj_nie_dopasowuje_jednostki_innej_uczelni(dwie_uczelnie):
    vizja, _uafm, obca = dwie_uczelnie
    jednostka, status, _sim = sklasyfikuj_jednostke(NAZWA_Z_PLIKU, uczelnia=vizja)
    assert jednostka != obca
    assert status == STATUS_BRAK


def test_sklasyfikuj_niepelna_nie_dopasowuje_jednostki_innej_uczelni(dwie_uczelnie):
    vizja, _uafm, obca = dwie_uczelnie
    jednostka, _status, _sim = sklasyfikuj_jednostke_niepelna(
        "Nauk Społecznych", uczelnia=vizja
    )
    assert jednostka != obca


def test_sklasyfikuj_trigram_nie_siega_do_innej_uczelni(dwie_uczelnie):
    """Zgadywanie trigramowe (literówka) też tylko w obrębie uczelni."""
    vizja, _uafm, obca = dwie_uczelnie
    jednostka, _status, _sim = sklasyfikuj_jednostke(
        "Wydzial Nauk Spolecznych i Filologi", uczelnia=vizja
    )
    assert jednostka != obca


def test_zrodlo_jednostki_wiersza_z_uczelnia_importu(dwie_uczelnie):
    vizja, _uafm, obca = dwie_uczelnie
    _nazwa, _wydz, jednostka, status, _sim, _skrot = _zrodlo_jednostki_wiersza(
        {"nazwa_jednostki": NAZWA_Z_PLIKU}, vizja
    )
    assert jednostka != obca
    assert status == STATUS_BRAK


def test_integracja_nie_podpina_jednostki_innej_uczelni_o_tej_samej_nazwie(
    dwie_uczelnie, admin_user
):
    """Przy tworzeniu brakującej jednostki ponowne dopasowanie po nazwie
    (ochrona przed duplikatem) nie może zwrócić jednostki innej uczelni.
    Nazwa jednostki jest unikalna w całej bazie, więc nowej też nie tworzymy —
    wiersze zostają niedopasowane, a w dzienniku jest wyjaśnienie."""
    vizja, uafm, _obca = dwie_uczelnie
    baker.make(Jednostka, nazwa=NAZWA_Z_PLIKU, skrot="WNS-B", uczelnia=uafm)
    imp = baker.make(ImportPracownikow, owner=admin_user, uczelnia=vizja)
    dec = baker.make(
        ImportPracownikowJednostka,
        parent=imp,
        nazwa_zrodlowa=NAZWA_Z_PLIKU,
        skrot_sugerowany="WNS",
        tryb=ImportPracownikowJednostka.TRYB_BRAK,
        decyzja=ImportPracownikowJednostka.DECYZJA_AKCEPTUJ,
    )
    komunikaty = []

    class _P:
        def log(self, msg):
            komunikaty.append(msg)

    jednostka, utworzono = _rozstrzygnij_jedna_decyzje(
        dec, vizja, lambda: None, set(), _P()
    )
    assert jednostka is None
    assert utworzono is False
    assert any("innej uczelni" in k for k in komunikaty)


def test_integracja_tworzy_brakujaca_jednostke_we_wlasnej_uczelni(
    dwie_uczelnie, admin_user
):
    """Strażnik: nazwy nie ma nigdzie → jednostka powstaje w uczelni importu."""
    vizja, _uafm, _obca = dwie_uczelnie
    imp = baker.make(ImportPracownikow, owner=admin_user, uczelnia=vizja)
    dec = baker.make(
        ImportPracownikowJednostka,
        parent=imp,
        nazwa_zrodlowa=NAZWA_Z_PLIKU,
        skrot_sugerowany="WNS",
        tryb=ImportPracownikowJednostka.TRYB_BRAK,
        decyzja=ImportPracownikowJednostka.DECYZJA_AKCEPTUJ,
    )

    class _P:
        def log(self, msg):
            pass

    jednostka, utworzono = _rozstrzygnij_jedna_decyzje(
        dec, vizja, lambda: None, set(), _P()
    )
    assert utworzono is True
    assert jednostka.uczelnia == vizja


# --- strażnicy: zachowanie, które ma się NIE zmienić ---------------------------


def test_prefiks_w_obrebie_tej_samej_uczelni_nadal_dopasowany(dwie_uczelnie):
    _vizja, uafm, obca = dwie_uczelnie
    jednostka, status, _sim = sklasyfikuj_jednostke(NAZWA_Z_PLIKU, uczelnia=uafm)
    assert jednostka == obca
    assert status == STATUS_TWARDY


def test_dokladna_nazwa_we_wlasnej_uczelni_wygrywa(dwie_uczelnie):
    vizja, _uafm, _obca = dwie_uczelnie
    wlasna = baker.make(Jednostka, nazwa=NAZWA_Z_PLIKU, skrot="WNS", uczelnia=vizja)
    jednostka, status, _sim = sklasyfikuj_jednostke(NAZWA_Z_PLIKU, uczelnia=vizja)
    assert jednostka == wlasna
    assert status == STATUS_TWARDY


def test_bez_uczelni_dotychczasowe_zachowanie(dwie_uczelnie):
    """``uczelnia=None`` (np. inne importy) — bez zawężenia, jak dotąd."""
    _vizja, _uafm, obca = dwie_uczelnie
    jednostka, status, _sim = sklasyfikuj_jednostke(NAZWA_Z_PLIKU)
    assert jednostka == obca
    assert status == STATUS_TWARDY


# --- decyzje sprzed poprawki: jednostka cudzej uczelni w zapisanej decyzji ---


class _Log:
    def __init__(self):
        self.komunikaty = []

    def log(self, msg):
        self.komunikaty.append(msg)


def _decyzja(imp, **kw):
    return baker.make(
        ImportPracownikowJednostka,
        parent=imp,
        nazwa_zrodlowa=NAZWA_Z_PLIKU,
        skrot_sugerowany="WNS",
        **kw,
    )


def test_integracja_zapomina_utworzona_z_innej_uczelni(dwie_uczelnie, admin_user):
    """Decyzja przeżyła ponowną analizę z ``utworzona`` = jednostka cudzej
    uczelni (import sprzed poprawki). Integracja jej nie używa, czyści ją
    i rozstrzyga decyzję od nowa (tu: tworzy jednostkę we własnej uczelni)."""
    vizja, _uafm, obca = dwie_uczelnie
    imp = baker.make(ImportPracownikow, owner=admin_user, uczelnia=vizja)
    dec = _decyzja(
        imp,
        tryb=ImportPracownikowJednostka.TRYB_BRAK,
        decyzja=ImportPracownikowJednostka.DECYZJA_AKCEPTUJ,
        utworzona=obca,
    )
    log = _Log()
    jednostka, utworzono = _rozstrzygnij_jedna_decyzje(
        dec, vizja, lambda: None, set(), log
    )
    assert jednostka != obca
    assert jednostka.uczelnia == vizja
    assert utworzono is True
    dec.refresh_from_db()
    assert dec.utworzona_id != obca.pk
    assert any("innej uczelni" in k for k in log.komunikaty)


def test_integracja_nie_mapuje_na_jednostke_innej_uczelni(dwie_uczelnie, admin_user):
    vizja, _uafm, obca = dwie_uczelnie
    imp = baker.make(ImportPracownikow, owner=admin_user, uczelnia=vizja)
    dec = _decyzja(
        imp,
        tryb=ImportPracownikowJednostka.TRYB_BRAK,
        decyzja=ImportPracownikowJednostka.DECYZJA_MAPUJ,
        wybrana_jednostka=obca,
    )
    jednostka, _ = _rozstrzygnij_jedna_decyzje(dec, vizja, lambda: None, set(), _Log())
    assert jednostka is None


def test_integracja_nie_akceptuje_zgadywania_z_innej_uczelni(dwie_uczelnie, admin_user):
    vizja, _uafm, obca = dwie_uczelnie
    imp = baker.make(ImportPracownikow, owner=admin_user, uczelnia=vizja)
    dec = _decyzja(
        imp,
        tryb=ImportPracownikowJednostka.TRYB_ZGADYWANIE,
        decyzja=ImportPracownikowJednostka.DECYZJA_AKCEPTUJ,
        auto_jednostka=obca,
    )
    jednostka, _ = _rozstrzygnij_jedna_decyzje(dec, vizja, lambda: None, set(), _Log())
    assert jednostka is None


def test_integracja_wlasna_utworzona_nadal_uzywana(dwie_uczelnie, admin_user):
    """Strażnik idempotencji: ``utworzona`` z własnej uczelni zostaje."""
    vizja, _uafm, _obca = dwie_uczelnie
    wlasna = baker.make(Jednostka, nazwa="Jednostka A", skrot="JA", uczelnia=vizja)
    imp = baker.make(ImportPracownikow, owner=admin_user, uczelnia=vizja)
    dec = _decyzja(
        imp,
        tryb=ImportPracownikowJednostka.TRYB_BRAK,
        decyzja=ImportPracownikowJednostka.DECYZJA_AKCEPTUJ,
        utworzona=wlasna,
    )
    jednostka, utworzono = _rozstrzygnij_jedna_decyzje(
        dec, vizja, lambda: None, set(), _Log()
    )
    assert jednostka == wlasna
    assert utworzono is False


# --- wydział (jednostka top-level) dobierany w obrębie uczelni ------------------


def test_matchuj_wydzial_po_dawnej_nazwie_tylko_we_wlasnej_uczelni(dwie_uczelnie):
    """Nazwa z kolumny „wydział” to aktualna nazwa wydziału uczelni B i dawna
    nazwa wydziału uczelni A — dla importu A wygrywa wydział A."""
    from import_common.core.tytul_funkcja import matchuj_wydzial

    vizja, uafm, _obca = dwie_uczelnie
    baker.make(
        Jednostka, nazwa="Wydział Prawa", skrot="WP-B", uczelnia=uafm, parent=None
    )
    wydzial_a = baker.make(
        Jednostka,
        nazwa="Wydział Prawa i Administracji",
        skrot="WPiA",
        uczelnia=vizja,
        parent=None,
        poprzednie_nazwy="Wydział Prawa",
    )
    assert matchuj_wydzial("Wydział Prawa", uczelnia=vizja) == wydzial_a
