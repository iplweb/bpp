import zipfile
from decimal import Decimal

import pytest

from import_common.exceptions import DecompressionBombException
from import_punktacji_zrodel.parser import wczytaj_plik_jcr
from import_punktacji_zrodel.tests.conftest import LICZBA_CZASOPISM


def test_odrzuca_bombe_dekompresji(tmp_path):
    """XLSX-bomba (~KB na dysku, setki MB po rozpakowaniu) jest odrzucana PRZED
    materializacją wierszy do listy — inaczej ubija workera importu (OOM).

    Zapisujemy jeden silnie kompresowalny wpis (same zera) o zadeklarowanym
    rozmiarze rozpakowanym powyżej ``MAX_ROZMIAR_PO_DEKOMPRESJI`` (500 MB),
    streamując go 1-MB kawałkami — plik na dysku to kilkanaście KB, a w RAM
    trzymamy naraz tylko jeden kawałek.
    """
    p = tmp_path / "bomba.xlsx"
    with zipfile.ZipFile(str(p), "w", zipfile.ZIP_DEFLATED) as zf:
        with zf.open("xl/worksheets/sheet1.xml", "w") as f:
            chunk = b"\0" * (1024 * 1024)
            for _ in range(520):  # 520 MB > 500 MB limit
                f.write(chunk)
    with pytest.raises(DecompressionBombException):
        wczytaj_plik_jcr(str(p))


@pytest.mark.parametrize("fmt", ["xlsx", "csv"])
def test_wykrywa_rok(fmt, jcr_xlsx_path, jcr_csv_path):
    path = jcr_xlsx_path if fmt == "xlsx" else jcr_csv_path
    parsed = wczytaj_plik_jcr(path)
    assert parsed.rok == 2025


@pytest.mark.parametrize("fmt", ["xlsx", "csv"])
def test_licznosc_czasopism(fmt, jcr_xlsx_path, jcr_csv_path):
    path = jcr_xlsx_path if fmt == "xlsx" else jcr_csv_path
    parsed = wczytaj_plik_jcr(path)
    assert len(parsed.czasopisma) == LICZBA_CZASOPISM


@pytest.mark.parametrize("fmt", ["xlsx", "csv"])
def test_pomija_stopke_clarivate(fmt, jcr_xlsx_path, jcr_csv_path):
    path = jcr_xlsx_path if fmt == "xlsx" else jcr_csv_path
    parsed = wczytaj_plik_jcr(path)
    nazwy = [c.nazwa for c in parsed.czasopisma]
    assert not any("Clarivate" in n for n in nazwy)
    assert not any("Terms of Use" in n for n in nazwy)


def test_wartosci(jcr_xlsx_path):
    parsed = wczytaj_plik_jcr(jcr_xlsx_path)
    alfa = next(c for c in parsed.czasopisma if c.nazwa == "ALFA TESTOWA")
    assert alfa.issn == "1111-1111"
    assert alfa.e_issn == "1111-112X"
    assert alfa.impact_factor == Decimal("12.5")
    assert alfa.kwartyl_wos == 1  # Q1


def test_najlepszy_kwartyl_przy_wielu_kategoriach(jcr_xlsx_path):
    # BETA TESTOWA ma Q2, Q1, Q3 -> min=1
    parsed = wczytaj_plik_jcr(jcr_xlsx_path)
    beta = next(c for c in parsed.czasopisma if c.issn == "2222-2222")
    assert beta.kwartyl_wos == 1
    assert len(beta.kategorie) >= 2


def test_na_w_issn_daje_none(jcr_xlsx_path):
    # „Gamma Testowa”: ISSN N/A, eISSN 3333-3333
    parsed = wczytaj_plik_jcr(jcr_xlsx_path)
    nc = next(c for c in parsed.czasopisma if c.nazwa == "Gamma Testowa")
    assert nc.issn is None
    assert nc.e_issn == "3333-3333"


def test_same_na(jcr_xlsx_path):
    parsed = wczytaj_plik_jcr(jcr_xlsx_path)
    zeta = next(c for c in parsed.czasopisma if c.nazwa == "zetaTest")
    assert zeta.impact_factor is None
    assert zeta.kwartyl_wos is None


def test_csv_xlsx_parity(jcr_xlsx_path, jcr_csv_path):
    x = wczytaj_plik_jcr(jcr_xlsx_path)
    c = wczytaj_plik_jcr(jcr_csv_path)
    assert x.rok == c.rok
    assert len(x.czasopisma) == len(c.czasopisma)
    kx = {(z.issn, z.e_issn, z.nazwa) for z in x.czasopisma}
    kc = {(z.issn, z.e_issn, z.nazwa) for z in c.czasopisma}
    assert kx == kc


def test_odrzuca_za_duzy_csv(jcr_csv_path, monkeypatch):
    from import_common.exceptions import PlikZaDuzyException
    from import_common.tests._pliki_limity import maly_limit_pliku

    maly_limit_pliku(monkeypatch)
    with pytest.raises(PlikZaDuzyException):
        wczytaj_plik_jcr(jcr_csv_path)


def test_odrzuca_male_bomby_przy_obnizonym_limicie(tmp_path, monkeypatch):
    from import_common.tests._pliki_limity import maly_limit_dekompresji, zrob_bombe

    maly_limit_dekompresji(monkeypatch)
    with pytest.raises(DecompressionBombException):
        wczytaj_plik_jcr(zrob_bombe(tmp_path / "b.xlsx"))
