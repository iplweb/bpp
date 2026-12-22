"""bin/ci/skladniki-obrazu.py: skróty treści składników obrazu test-runner."""

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

_KORZEN = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "skladniki_obrazu", _KORZEN / "bin" / "ci" / "skladniki-obrazu.py"
)
modul = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(modul)

DOCKERFILE = """\
ARG PYTHON_VERSION=3.14
FROM python:${PYTHON_VERSION} AS base
COPY build.txt /tmp/
FROM base AS lock-pins
COPY pyproject.toml uv.lock docker/bpp_base/lock-pins.py ./
RUN python lock-pins.py uv.lock playwright > /pins/playwright.txt && \\
    python lock-pins.py uv.lock \\
        paczka-js > /pins/assets.txt && \\
    uv export --frozen \\
        --output-file /pins/test-venv.txt
FROM base AS test-venv-builder
COPY --from=lock-pins /pins/test-venv.txt /tmp/
FROM scratch AS test-venv
COPY --from=test-venv-builder /opt/venv /opt/venv
FROM base AS test-browser-builder
COPY --from=lock-pins /pins/playwright.txt /tmp/
FROM scratch AS test-browsers
COPY --from=test-browser-builder /opt/playwright /opt/playwright
FROM base AS test-assets-builder
COPY --from=lock-pins /pins/assets.txt /tmp/
# komentarz
COPY package.json ./
COPY src/scss/ \\
     src/scss/
RUN npx grunt
FROM scratch AS test-assets
COPY --from=test-assets-builder /src/src/ /
FROM python:slim AS test-runner
COPY src/ /src/src/
COPY --from=test-assets / /src/src/
"""


def _zamek(bpp="1", js="1", playwright="1", inna="1"):
    czesci = ["version = 1\n"]
    for nazwa, wersja, zrodlo in (
        ("bpp-iplweb", bpp, 'editable = "."'),
        ("paczka-js", js, 'registry = "https://pypi.org/simple"'),
        ("playwright", playwright, 'registry = "https://pypi.org/simple"'),
        ("inna", inna, 'registry = "https://pypi.org/simple"'),
    ):
        czesci.append(
            f'[[package]]\nname = "{nazwa}"\nversion = "{wersja}"\n'
            f"source = {{ {zrodlo} }}\n"
        )
        if "registry" in zrodlo:
            czesci.append(f'wheels = [{{ hash = "sha256:{nazwa}{wersja}" }}]\n')
    return "\n".join(czesci)


@pytest.fixture
def repo(tmp_path):
    for plik, tresc in {
        modul.DOCKERFILE: DOCKERFILE,
        "docker/bpp_base/lock-pins.py": "",
        "build.txt": "gcc\n",
        "pyproject.toml": "[project]\n",
        "uv.lock": _zamek(),
        "package.json": '{"version": "1", "dependencies": {"sass": "1"}}',
        "src/scss/a.scss": "a {}\n",
        "src/kod.py": "x = 1\n",
    }.items():
        (tmp_path / plik).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / plik).write_text(tresc)
    shutil.copy(
        _KORZEN / "docker" / "bpp_base" / "lock-pins.py",
        tmp_path / "docker" / "bpp_base" / "lock-pins.py",
    )
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def _skroty(repo, build_args=()):
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    return {
        nazwa: modul.skrot(repo, etap, build_args)
        for nazwa, etap in modul.SKLADNIKI.items()
    }


WSZYSTKIE = {"assets", "venv", "przegladarka"}


@pytest.mark.parametrize(
    "plik, tresc, zmienione",
    [
        ("src/kod.py", "x = 2\n", set()),
        ("pyproject.toml", "[project]\n# komentarz\n", set()),
        ("uv.lock", _zamek(bpp="2"), set()),
        ("uv.lock", _zamek(inna="2"), {"venv"}),
        ("uv.lock", _zamek(js="2"), {"venv", "assets"}),
        ("uv.lock", _zamek(playwright="2"), {"venv", "przegladarka"}),
        ("package.json", '{"version": "2", "dependencies": {"sass": "1"}}', set()),
        ("package.json", '{"version": "1", "dependencies": {"sass": "2"}}', {"assets"}),
        ("src/scss/a.scss", "b {}\n", {"assets"}),
        ("src/scss/nowy.scss", "c {}\n", {"assets"}),
        ("build.txt", "gcc\nmake\n", WSZYSTKIE),
        (".dockerignore", "*.map\n", WSZYSTKIE),
        (modul.DOCKERFILE, DOCKERFILE.replace("# komentarz", "# inny"), set()),
        (modul.DOCKERFILE, DOCKERFILE.replace("npx grunt", "npx x"), {"assets"}),
        (modul.DOCKERFILE, DOCKERFILE.replace("=3.14", "=3.15"), WSZYSTKIE),
        (modul.DOCKERFILE, DOCKERFILE + "RUN echo koniec\n", set()),
    ],
)
def test_skrot_zmienia_sie_tylko_dla_skladnikow_z_danej_tresci(
    repo, plik, tresc, zmienione
):
    przed = _skroty(repo)
    (repo / plik).write_text(tresc)
    po = _skroty(repo)

    assert {n for n in przed if przed[n] != po[n]} == zmienione


def test_skrot_zalezy_od_build_args(repo):
    przed = _skroty(repo, ["PYTHON_VERSION=3.14"])
    po = _skroty(repo, ["PYTHON_VERSION=3.15"])
    assert all(przed[n] != po[n] for n in przed)


def test_copy_nieistniejacego_pliku_jest_bledem(repo):
    (repo / modul.DOCKERFILE).write_text(DOCKERFILE.replace("src/scss/ ", "src/brak/ "))
    with pytest.raises(ValueError, match="src/brak/"):
        _skroty(repo)


def test_prawdziwy_dockerfile_zawiera_etapy_i_piny_skladnikow():
    _, etapy = modul.wczytaj_etapy((_KORZEN / modul.DOCKERFILE).read_text())
    oczekiwane = {
        "assets": ("test-assets-builder", "Gruntfile.js", "/pins/assets.txt"),
        "venv": (
            "test-venv-builder",
            "docker/bpp_base/build.txt",
            "/pins/test-venv.txt",
        ),
        "przegladarka": (
            "test-browser-builder",
            "docker/bpp_base/build.txt",
            "/pins/playwright.txt",
        ),
    }
    for nazwa, etap in modul.SKLADNIKI.items():
        etap_budujacy, sciezka, pin = oczekiwane[nazwa]
        nazwy, sciezki, piny = modul.zaleznosci(etapy, etap)
        assert {etap_budujacy, "base", "lock-pins"} <= set(nazwy)
        assert sciezka in sciezki
        assert piny == [pin]
        assert modul.tresc_pinu(_KORZEN, etapy["lock-pins"], pin)


def test_test_runner_bierze_skladniki_z_podmienianych_etapow():
    # Kopiowanie wprost z etapu budującego ominęłoby gotowe obrazy.
    _, etapy = modul.wczytaj_etapy((_KORZEN / modul.DOCKERFILE).read_text())
    zrodla = {
        copy[0]
        for instrukcja in etapy["test-runner"]
        if (copy := modul._copy(instrukcja)) and copy[0] in etapy
    }
    assert zrodla == set(modul.SKLADNIKI.values()) | {"pandoc-src"}
