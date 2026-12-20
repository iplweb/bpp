#!/usr/bin/env python
"""Miniaturki gotowych motywów do kafelków „Wczytaj motyw” w konfiguratorze.

Dla każdego motywu z ``GOTOWE`` (``motyw-konfig.js``) otwiera konfigurator
wyglądu na działającym ``run-site`` (dane demo, patrz
``docs/deweloper/zrzuty-ekranu.md``), czeka na zbudowany podgląd strony
głównej i zapisuje jego pomniejszony zrzut jako WebP w
``src/bpp/static/bpp/images/motywy/<klucz>.webp``. Pliki trafiają do repo
i do obrazu, więc u klienta nic się nie generuje.

Użycie (w katalogu repo, przy działającym ``uv run run-site run``)::

    uv run python bin/zrzuty/zrzuty-motywow.py [klucz ...]

Bez argumentów robi wszystkie motywy. Motyw z trybem „ciemny” dostaje zrzut
ciemnej wersji, pozostałe — jasnej.
"""

import io
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parents[2]
CEL = REPO / "src/bpp/static/bpp/images/motywy"
SZEROKOSC, WYSOKOSC = 480, 300

GOTOWE_JS = """
global.window = {};
const M = require(process.argv[1]);
const lista = (M.GOTOWE ? M : window.BppMotywKonfig).GOTOWE;
console.log(JSON.stringify(lista.map((g) => ({ klucz: g.klucz, konfig: g.konfig }))));
"""


def gotowe_motywy():
    wynik = subprocess.run(
        ["node", "-e", GOTOWE_JS, str(REPO / "src/bpp/static/bpp/js/motyw-konfig.js")],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(wynik.stdout)


def zrzut(strona, adres, motyw):
    wersja = "ciemny" if motyw["konfig"].get("tryb_kolorow") == "ciemny" else "jasny"
    pamiec = {
        "bpp-konfigurator-wygladu": json.dumps(motyw["konfig"]),
        "bpp-konfigurator-wygladu-ile": "1",
        "bpp-konfigurator-wygladu-wersja": wersja,
        "bpp-konfigurator-wygladu-zakladka": "komputer",
        "bpp-konfigurator-wygladu-strona-komputer": "0",
        "bpp-konfigurator-wygladu-widok": "gosc",
    }
    strona.evaluate(
        "p => { localStorage.clear(); for (const k in p) localStorage.setItem(k, p[k]); }",
        pamiec,
    )
    strona.goto(adres)
    strona.wait_for_function(
        "document.getElementById('status').textContent.startsWith('Podgląd aktualny')",
        timeout=120_000,
    )
    # Fala „przebudowy” znika chwilę po kompilacji; czcionki i obrazki w ramce.
    strona.wait_for_function(
        "!document.body.classList.contains('przebudowa')"
        " && document.querySelector('#siatka .okno .zaslona.ukryta')"
    )
    strona.wait_for_timeout(1500)
    png = strona.locator("#siatka .okno").first.screenshot()
    obraz = Image.open(io.BytesIO(png)).convert("RGB")
    # Górna część strony w proporcjach miniaturki.
    obraz = obraz.crop((0, 0, obraz.width, round(obraz.width * WYSOKOSC / SZEROKOSC)))
    obraz = obraz.resize((SZEROKOSC, WYSOKOSC), Image.LANCZOS)
    plik = CEL / f"{motyw['klucz']}.webp"
    obraz.save(plik, "WEBP", quality=80, method=6)
    return plik


def main(klucze):
    token = (REPO / ".dev_helpers_token").read_text().strip()
    port = (REPO / ".dev_helpers_port").read_text().strip()
    baza = f"http://localhost:{port}"
    motywy = [m for m in gotowe_motywy() if not klucze or m["klucz"] in klucze]
    CEL.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        przegladarka = p.chromium.launch()
        strona = przegladarka.new_page(
            viewport={"width": 1500, "height": 950}, device_scale_factor=2
        )
        strona.goto(f"{baza}/__autologin__/?token={token}")
        adres = f"{baza}/bpp/konfigurator-wygladu/"
        strona.goto(adres)
        for motyw in motywy:
            plik = zrzut(strona, adres, motyw)
            print(
                f"{motyw['klucz']}: {plik.relative_to(REPO)} ({plik.stat().st_size} B)"
            )
        przegladarka.close()


if __name__ == "__main__":
    main(sys.argv[1:])
