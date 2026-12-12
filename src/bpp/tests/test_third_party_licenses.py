"""bin/ci/third-party-licenses.py: plik licencji składników zewnętrznych."""

import importlib.util
import sys
import sysconfig
from pathlib import Path

import pytest

KORZEN = Path(__file__).resolve().parents[3]
_SCIEZKA = KORZEN / "bin" / "ci" / "third-party-licenses.py"
if not _SCIEZKA.exists():
    pytest.skip("bin/ not available in this environment", allow_module_level=True)
_spec = importlib.util.spec_from_file_location("third_party_licenses", _SCIEZKA)
modul = importlib.util.module_from_spec(_spec)
# dataclasses szukają modułu w sys.modules przy tworzeniu klas.
sys.modules[_spec.name] = modul
_spec.loader.exec_module(modul)

SITE_PACKAGES = Path(sysconfig.get_paths()["purelib"])


def test_django_ma_licencje_i_vendorowane_noty():
    braki = []
    (django,) = modul.skladniki_pythona(SITE_PACKAGES, [("Django", None, None)], braki)
    assert braki == []
    assert django.nazwa == "Django"
    zrodla = [t.zrodlo for t in django.teksty]
    assert any(".dist-info/" in z and "LICENSE" in z for z in zrodla)
    # Django zawiera biblioteki JS (jQuery, Select2, XRegExp) z własnymi
    # licencjami — też mają trafić do pliku.
    assert any("admin/static/admin/js/vendor/" in z for z in zrodla)


def test_render_deduplikuje_identyczne_teksty():
    tekst = "MIT License\n\nCopyright (c) Someone"
    skladniki = [
        modul.Skladnik("python", "a", "1", "MIT", [modul.Tekst("a/LICENSE", tekst)]),
        modul.Skladnik(
            "npm", "b", "2", "MIT", [modul.Tekst("b/LICENSE", tekst + "\n\n")]
        ),
    ]
    wynik = modul.renderuj(skladniki, [])
    assert wynik.count("Copyright (c) Someone") == 1
    assert "* a 1 -- MIT -- texts: #1" in wynik
    assert "* b 2 -- MIT -- texts: #1" in wynik


def test_brakujacy_pakiet_w_venv_to_blad():
    with pytest.raises(SystemExit):
        modul.skladniki_pythona(
            SITE_PACKAGES, [("pakiet-ktorego-nie-ma", "1.0", None)], []
        )


def test_marker_innej_platformy_pomija_pakiet():
    wynik = modul.skladniki_pythona(
        SITE_PACKAGES,
        [("pakiet-ktorego-nie-ma", "1.0", "sys_platform == 'nieistnieje'")],
        [],
    )
    assert wynik == []


def test_obraz_kopiuje_licencje_i_zostawia_copyright_debiana():
    dockerfile = (KORZEN / "docker" / "bpp_base" / "Dockerfile").read_text(
        encoding="utf-8"
    )
    if "AS runtime" not in dockerfile:
        pytest.skip("Dockerfile not available in this environment")
    runtime = dockerfile.split("AS runtime", 1)[1]
    # Ścieżki czyta obraz maszyny wirtualnej (iplweb/bpp-vm).
    assert "COPY --from=builder /app/LICENSE ./LICENSE" in runtime
    assert "./THIRD_PARTY_LICENSES.txt" in runtime
    assert "rm -rf /usr/share/doc" not in runtime
    assert "! -name copyright -delete" in runtime
