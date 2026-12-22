#!/usr/bin/env python3
"""Gotowe składniki obrazu test-runner (CSS/JS, venv, przeglądarka) w GHCR.

Cache warstw BuildKita jest osobny dla każdej gałęzi, więc ten sam venv i te
same CSS/JS budowały się od nowa w PR-ze, po scaleniu na `dev` i w kolejnych
PR-ach. Tu każdy składnik jest małym obrazem z tagiem liczonym z TREŚCI tego,
z czego powstaje: `skladnik-<nazwa>-<skrót>`. Jest w rejestrze — używamy go;
nie ma — budujemy raz i wypychamy.

Skrót obejmuje: etapy Dockerfile, z których składnik powstaje (bez
komentarzy), globalne ARG i --build-arg, .dockerignore oraz pliki wskazane
w ich COPY. Wszystko jest czytane z samego Dockerfile, więc nie ma tu listy
ścieżek do pilnowania. Etap `lock-pins` jest wyjątkiem: czyta całe
pyproject.toml i uv.lock, ale liczy się tylko plik, który z niego kopiujemy.

Wynik (`konteksty=` w $GITHUB_OUTPUT) idzie do `build-contexts` głównego
builda: BuildKit podstawia wtedy gotowy obraz pod etap o tej samej nazwie.

Użycie (w korzeniu repo, potrzebne git i docker buildx):
    skladniki-obrazu.py --repo ghcr.io/iplweb/bpp-test-runner \
        [--build-arg NAZWA=WARTOŚĆ ...] [--tylko-skroty]
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import tomllib

DOCKERFILE = "docker/bpp_base/Dockerfile"
# Nazwa składnika -> etap Dockerfile podmieniany gotowym obrazem.
SKLADNIKI = {
    "assets": "test-assets",
    "venv": "test-venv",
    "przegladarka": "test-browsers",
}
ETAP_PINOW = "lock-pins"
# Tylko budowa assetów zapisuje cache pośrednich warstw: zawiera wspólny etap
# `base` i node_modules, a pozostałe składniki poza `base` nic tam nie mają.
# Jedno źródło odczytu — patrz krok „Compute cache tag” w tests.yml.
SKLADNIK_Z_CACHE = "assets"
# Grunt potrafił zawisnąć na runnerze aż do limitu joba (30 min, 22.12.2026).
LIMIT_BUDOWY_S = 480
PROBY = 2


def wczytaj_etapy(tekst):
    """Zwraca (instrukcje przed pierwszym FROM, {etap: [instrukcje]})."""
    linie = [w for w in tekst.splitlines() if not w.lstrip().startswith("#")]
    sklejone = re.sub(r"\\[ \t]*\n", " ", "\n".join(linie))
    globalne, etapy, biezacy = [], {}, None
    for linia in sklejone.splitlines():
        instrukcja = " ".join(linia.split())
        if not instrukcja:
            continue
        if m := re.match(r"FROM (?:--\S+ )*\S+(?: AS (\S+))?$", instrukcja, re.I):
            biezacy = etapy.setdefault(m[1] or f"#{len(etapy)}", [])
        (globalne if biezacy is None else biezacy).append(instrukcja)
    return globalne, etapy


def _copy(instrukcja):
    """Zwraca (--from albo None, [źródła]) dla COPY/ADD, inaczej None."""
    slowa = instrukcja.split()
    if slowa[0].upper() not in ("COPY", "ADD"):
        return None
    if "<<" in instrukcja or "[" in instrukcja:
        raise ValueError(f"nieobsługiwana postać: {instrukcja}")
    skad = None
    argumenty = []
    for slowo in slowa[1:]:
        if slowo.startswith("--from="):
            skad = slowo.removeprefix("--from=")
        elif not slowo.startswith("--"):
            argumenty.append(slowo)
    return skad, argumenty[:-1]


def _wejscia(instrukcja, etapy):
    """Zwraca (etap źródłowy albo None, ścieżki) dla FROM i COPY instrukcji."""
    if "--mount=type=bind" in instrukcja:
        raise ValueError(f"nieobsługiwana postać: {instrukcja}")
    if instrukcja.upper().startswith("FROM "):
        baza = next(s for s in instrukcja.split()[1:] if not s.startswith("--"))
        return (baza if baza in etapy else None), []
    skad, zrodla = _copy(instrukcja) or (None, [])
    if skad is not None and skad not in etapy:
        return None, []  # COPY --from=<obraz z rejestru>: wystarczy sam tekst
    return skad, zrodla


def zaleznosci(etapy, cel):
    """Zwraca (etapy, ścieżki z kontekstu, pliki z lock-pins) dla etapu `cel`."""
    odwiedzone, sciezki, piny = [], set(), set()
    kolejka = [cel]
    while kolejka:
        nazwa = kolejka.pop()
        if nazwa in odwiedzone:
            continue
        odwiedzone.append(nazwa)
        for instrukcja in etapy[nazwa]:
            skad, zrodla = _wejscia(instrukcja, etapy)
            if skad is None:
                sciezki.update(zrodla)
            else:
                kolejka.append(skad)
                if skad == ETAP_PINOW:
                    piny.update(zrodla)
    if ETAP_PINOW in odwiedzone:
        sciezki -= {"pyproject.toml", "uv.lock"}
    return sorted(odwiedzone), sorted(sciezki), sorted(piny)


def tresc_pinu(korzen, instrukcje_pinow, plik):
    """To, od czego zależy plik `plik` powstający w etapie lock-pins."""
    for instrukcja in instrukcje_pinow:
        for polecenie in instrukcja.split("&&"):
            if plik not in polecenie.split():
                continue
            if m := re.search(r"lock-pins\.py uv\.lock (.+?) > ", polecenie):
                return subprocess.run(
                    [sys.executable, "docker/bpp_base/lock-pins.py", "uv.lock"]
                    + m[1].split(),
                    cwd=korzen,
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout
            if "uv export" in polecenie:
                return _zamek_bez_wersji_projektu(korzen)
    raise ValueError(f"nie wiem, jak powstaje {plik} w etapie {ETAP_PINOW}")


def _zamek_bez_wersji_projektu(korzen):
    # Wersję BPP podbija każde wydanie, a `uv export --no-emit-project` jej
    # nie wypisuje, więc nie może zmieniać skrótu.
    zamek = tomllib.loads((korzen / "uv.lock").read_text())
    for pakiet in zamek["package"]:
        if set(pakiet["source"]) & {"editable", "virtual"}:
            pakiet.pop("version", None)
    return json.dumps(zamek, sort_keys=True, default=str)


def tresc_pliku(korzen, sciezka):
    """To, co z COPY <ścieżka> wchodzi do skrótu: pliki z gita (tryb, treść)."""
    if sciezka == "package.json":
        # Wersję BPP podbija każde wydanie, a Grunt jej nie używa.
        paczka = json.loads((korzen / sciezka).read_text())
        paczka.pop("version", None)
        return json.dumps(paczka, sort_keys=True)
    wynik = subprocess.run(
        ["git", "ls-files", "-s", "--", sciezka],
        cwd=korzen,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    if not wynik:
        raise ValueError(f"COPY {sciezka}: brak takich plików w repozytorium")
    return wynik


def skrot(korzen, etap, build_args):
    globalne, etapy = wczytaj_etapy((korzen / DOCKERFILE).read_text())
    nazwy, sciezki, piny = zaleznosci(etapy, etap)
    dockerignore = korzen / ".dockerignore"
    skladowe = {
        "globalne": globalne,
        "build_args": sorted(build_args),
        "dockerignore": dockerignore.read_text() if dockerignore.exists() else "",
        "etapy": {n: etapy[n] for n in nazwy},
        "pliki": {s: tresc_pliku(korzen, s) for s in sciezki},
        "piny": {p: tresc_pinu(korzen, etapy[ETAP_PINOW], p) for p in piny},
    }
    dane = json.dumps(skladowe, sort_keys=True).encode()
    return hashlib.sha256(dane).hexdigest()[:20]


def digest(obraz):
    """Digest obrazu w rejestrze albo None, gdy go nie ma."""
    wynik = subprocess.run(
        ["docker", "buildx", "imagetools", "inspect"]
        + ["--format", "{{.Manifest.Digest}}", obraz],
        capture_output=True,
        text=True,
    )
    if wynik.returncode == 0:
        return wynik.stdout.strip()
    # Powód ma być w logu: „not found” to norma, inny błąd też kończy się
    # zwykłą budową, ale chcemy go zobaczyć.
    print(f"{obraz}: {wynik.stderr.strip()}", flush=True)
    return None


def zbuduj(repo, nazwa, obraz, build_args):
    cache = f"{repo}:cache-skladnik-{SKLADNIK_Z_CACHE}"
    # `timeout` wysyła TERM, więc buildx zdąży anulować budowę po stronie BuildKita.
    polecenie = ["timeout", "--kill-after=30", str(LIMIT_BUDOWY_S)]
    polecenie += ["docker", "buildx", "build"]
    polecenie += ["--progress=plain", "--provenance=false"]
    polecenie += ["--file", DOCKERFILE, "--target", SKLADNIKI[nazwa]]
    for arg in build_args:
        polecenie += ["--build-arg", arg]
    polecenie += ["--cache-from", f"type=registry,ref={cache}"]
    if nazwa == SKLADNIK_Z_CACHE:
        polecenie += [
            "--cache-to",
            f"type=registry,ref={cache},mode=max,ignore-error=true",
        ]
    polecenie += [
        "--output",
        f"type=image,name={obraz},push=true,compression=zstd,compression-level=3",
        ".",
    ]
    for proba in range(1, PROBY + 1):
        try:
            subprocess.run(polecenie, check=True)
            return
        except subprocess.CalledProcessError as e:
            powod = "limit czasu" if e.returncode == 124 else f"kod {e.returncode}"
            print(f"::warning::{nazwa}, próba {proba}/{PROBY}: {powod}", flush=True)
            if proba == PROBY:
                raise


def przygotuj(repo, nazwa, tag, build_args):
    obraz = f"{repo}:{tag}"
    znaleziony = digest(obraz)
    if znaleziony:
        print(f"{nazwa}: gotowy {obraz}", flush=True)
    else:
        print(f"{nazwa}: buduję {obraz}", flush=True)
        zbuduj(repo, nazwa, obraz, build_args)
        znaleziony = digest(obraz)
        if not znaleziony:
            raise RuntimeError(f"{obraz}: brak w rejestrze mimo udanej budowy")
    # Digest, nie tag: równoległy przebieg może nadpisać tag w trakcie builda.
    return f"{SKLADNIKI[nazwa]}=docker-image://{repo}@{znaleziony}"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True)
    parser.add_argument("--build-arg", action="append", default=[])
    parser.add_argument("--tylko-skroty", action="store_true")
    args = parser.parse_args()

    korzen = Path.cwd()
    tagi = {
        nazwa: f"skladnik-{nazwa}-{skrot(korzen, etap, args.build_arg)}"
        for nazwa, etap in SKLADNIKI.items()
    }
    if args.tylko_skroty:
        print("\n".join(tagi.values()))
        return

    with ThreadPoolExecutor(len(tagi)) as pula:
        zadania = [
            pula.submit(przygotuj, args.repo, nazwa, tag, args.build_arg)
            for nazwa, tag in tagi.items()
        ]
        konteksty = "\n".join(z.result() for z in zadania)

    print(konteksty)
    if wyjscie := os.environ.get("GITHUB_OUTPUT"):
        with open(wyjscie, "a") as f:
            f.write(f"konteksty<<KONIEC_KONTEKSTOW\n{konteksty}\nKONIEC_KONTEKSTOW\n")


if __name__ == "__main__":
    main()
