#!/usr/bin/env python
"""Galeria zrzutów dokumentacji: stary obok nowego, do obejrzenia w przeglądarce.

    uv run python bin/zrzuty/docs-screenshots-galeria.py ~/zrzuty-bpp
    uv run bin/zrzuty/docs-screenshots-galeria.py ~/zrzuty-bpp --wzgledem origin/dev
    uv run python bin/zrzuty/docs-screenshots-galeria.py ~/zrzuty-bpp --arkusze

Stare obrazy bierze z gita (domyślnie HEAD), nowe — z docs/images. Powstają
katalogi ``stare`` i ``nowe`` oraz ``index.html`` (działa z file://) ze stroną
dokumentacji, w której obraz jest użyty. ``--arkusze`` dokłada arkusze stykowe
PNG (po kilka obrazów z podpisem nazwy pliku) do szybkiego przeglądu.
Opis: docs/deweloper/zrzuty-ekranu.md.
"""

from __future__ import annotations

import argparse
import html
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
IMAGES = REPO / "docs" / "images"
DOCS_URL = "https://iplweb.github.io/bpp/"
ETYKIETY = {
    "zmieniony": "zmieniony",
    "bez": "NIE ZMIENIONO (obraz identyczny)",
    "brak": "NIE WYGENEROWANO (został stary)",
    "dodany": "nowy plik",
    "usuniety": "usunięty",
}

STYL = """
:root{color-scheme:light dark;--bg:#fff;--fg:#1c1c1c;--b:#ccc;--m:#555}
@media(prefers-color-scheme:dark){:root{--bg:#181a1b;--fg:#eee;--b:#444;--m:#aaa}}
body{margin:0 auto;max-width:1900px;padding:16px;background:var(--bg);
 color:var(--fg);font:15px/1.45 system-ui,sans-serif}
nav ul{columns:3 260px;padding-left:18px}
h2{border-top:3px solid var(--b);padding-top:18px;margin-top:40px}
h3{margin:18px 0 2px}
.m{margin:0 0 6px;color:var(--m);font-size:13px;overflow-wrap:anywhere}
.p{display:grid;grid-template-columns:1fr 1fr;gap:12px}
figure{margin:0;min-width:0}
img{max-width:100%;min-height:40px;border:1px solid var(--b)}
figcaption{font-size:12px;color:var(--m)}
.st{font-size:12px;font-weight:600;padding:2px 8px;border-radius:9px;
 background:#2e7d32;color:#fff}
.bez .st{background:#8a6d00}.brak .st,.usuniety .st{background:#c62828}
.bez,.brak{border-left:6px solid #8a6d00;padding-left:10px}
.brak{border-color:#c62828}
body.tylko .zmieniony,body.tylko .dodany{display:none}
@media(max-width:800px){.p{grid-template-columns:1fr}}
"""


def stare_z_gita(wzgledem: str, cel: Path) -> None:
    """docs/images z podanego commitu do katalogu *cel*."""
    dane = subprocess.run(
        ["git", "archive", "--format=tar", wzgledem, "docs/images"],
        cwd=REPO,
        check=True,
        stdout=subprocess.PIPE,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(dane)) as tar:
        for wpis in tar:
            if wpis.isfile() and wpis.name.endswith(".png"):
                plik = cel / Path(wpis.name).relative_to("docs/images")
                plik.parent.mkdir(parents=True, exist_ok=True)
                plik.write_bytes(tar.extractfile(wpis).read())


def uzycie_w_dokumentacji() -> dict[str, list[str]]:
    """Obraz (względem docs/images) -> strony docs, w których jest osadzony."""
    wynik: dict[str, list[str]] = {}
    docs = REPO / "docs"
    for md in sorted(docs.rglob("*.md")):
        strona = md.relative_to(docs)
        for m in re.finditer(
            r"\]\(((?:\.\./)*images/[^)\s]+\.png)\)", md.read_text(encoding="utf-8")
        ):
            obraz = os.path.normpath(strona.parent / m.group(1))
            strony = wynik.setdefault(obraz.removeprefix("images/"), [])
            if str(strona) not in strony:
                strony.append(str(strona))
    return wynik


def adres_strony(md: str) -> str:
    adres = md.removesuffix(".md")
    if adres == "index" or adres.endswith("/index"):
        adres = adres.removesuffix("index").rstrip("/")
    return DOCS_URL + (adres + "/" if adres else "")


def stan(stary: Path, nowy: Path, od: float | None) -> str:
    if not stary.exists():
        return "dodany"
    if not nowy.exists():
        return "usuniety"
    if od is not None and nowy.stat().st_mtime < od:
        return "brak"
    return "bez" if stary.read_bytes() == nowy.read_bytes() else "zmieniony"


def artykul(plik: str, st: str, strony: list[str]) -> str:
    e = html.escape
    linki = " · ".join(
        f'<a href="{e(adres_strony(s))}">{e(adres_strony(s))}</a> (docs/{e(s)})'
        for s in strony
    )
    kolumny = ""
    for katalog in ("stare", "nowe"):
        brak = (katalog, st) in (("stare", "dodany"), ("nowe", "usuniety"))
        src = f"{katalog}/{e(plik)}"
        obraz = (
            "—"
            if brak
            else f'<a href="{src}" target="_blank"><img loading="lazy" src="{src}"></a>'
        )
        kolumny += f"<figure><figcaption>{katalog}</figcaption>{obraz}</figure>"
    return (
        f'<article class="{st}" id="{e(plik)}"><h3>{e(Path(plik).name)} '
        f'<span class="st">{ETYKIETY[st]}</span></h3>'
        f'<p class="m"><code>docs/images/{e(plik)}</code><br>'
        f"Strona: {linki or '<em>nieużywany w docs/</em>'}</p>"
        f'<div class="p">{kolumny}</div></article>'
    )


def strona_html(stany: dict[str, str], uzycie: dict[str, list[str]]) -> str:
    grupy: dict[str, list[str]] = {}
    for plik in sorted(stany):
        grupy.setdefault(str(Path(plik).parent), []).append(plik)
    sekcje = "".join(
        f'<section id="{g}"><h2>{g}</h2>'
        + "".join(artykul(p, stany[p], uzycie.get(p, [])) for p in pliki)
        + "</section>"
        for g, pliki in grupy.items()
    )
    menu = "".join(f'<li><a href="#{g}">{g}</a></li>' for g in grupy)
    licznik = ", ".join(
        f"{opis}: <b>{sum(s == st for s in stany.values())}</b>"
        for st, opis in ETYKIETY.items()
    )
    return (
        '<!doctype html><html lang="pl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Zrzuty dokumentacji BPP</title><style>{STYL}</style></head><body>"
        f"<h1>Zrzuty dokumentacji BPP: stare i nowe</h1>"
        f"<p>Plików: <b>{len(stany)}</b>. {licznik}. Klik w obraz otwiera pełny "
        "rozmiar.</p><p><label><input type='checkbox' onchange=\"document.body."
        "classList.toggle('tylko',this.checked)\"> pokaż tylko nie zmienione "
        f"i nie wygenerowane</label></p><nav><ul>{menu}</ul></nav>{sekcje}"
        "</body></html>"
    )


def arkusze(pliki: list[str], zrodlo: Path, cel: Path) -> int:
    """Arkusze stykowe: dwie kolumny po 790 px, podpis nad każdym obrazem."""
    from PIL import Image, ImageDraw, ImageFont

    szer, wys, odstep = 790, 1560, 28
    czcionka = ImageFont.load_default(size=18)
    cel.mkdir(parents=True, exist_ok=True)
    kolumny: list[list] = [[]]
    zajete = 0
    for plik in pliki:
        with Image.open(zrodlo / plik) as oryginal:
            im = oryginal.convert("RGB")
        skala = min((szer - 10) / im.width, (wys - odstep) / im.height, 0.5)
        im = im.resize((round(im.width * skala), round(im.height * skala)))
        if zajete + im.height + odstep > wys and kolumny[-1]:
            kolumny.append([])
            zajete = 0
        kolumny[-1].append((plik, im, zajete))
        zajete += im.height + odstep
    for nr in range(0, len(kolumny), 2):
        arkusz = Image.new("RGB", (2 * szer, wys), "#888")
        rysik = ImageDraw.Draw(arkusz)
        for k, kolumna in enumerate(kolumny[nr : nr + 2]):
            for plik, im, y in kolumna:
                rysik.text((k * szer + 4, y + 2), plik, fill="yellow", font=czcionka)
                arkusz.paste(im, (k * szer + 2, y + odstep - 4))
        arkusz.save(cel / f"{nr // 2:02d}.png")
    return (len(kolumny) + 1) // 2


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("katalog", type=Path, help="katalog wynikowy (poza repo)")
    ap.add_argument("--wzgledem", default="HEAD", help="stare obrazy z tego commitu")
    ap.add_argument(
        "--od",
        type=float,
        help="czas (epoch): starszy plik w docs/images = „nie wygenerowano”",
    )
    ap.add_argument("--arkusze", action="store_true", help="dodaj arkusze stykowe")
    args = ap.parse_args()
    cel = args.katalog.expanduser().resolve()
    if cel.is_relative_to(REPO):
        ap.error("katalog wynikowy ma leżeć poza repozytorium")
    if cel.exists() and any(cel.iterdir()) and not (cel / "index.html").exists():
        ap.error(f"{cel} nie jest pusty i nie wygląda na poprzednią galerię")
    cel.mkdir(parents=True, exist_ok=True)
    stare, nowe = cel / "stare", cel / "nowe"
    for katalog in (stare, nowe):
        if katalog.exists():
            shutil.rmtree(katalog)
    stare_z_gita(args.wzgledem, stare)
    shutil.copytree(IMAGES, nowe)  # copy2: zachowuje czas modyfikacji
    pliki = {str(p.relative_to(k)) for k in (stare, nowe) for p in k.rglob("*.png")}
    stany = {p: stan(stare / p, nowe / p, args.od) for p in sorted(pliki)}
    uzycie = uzycie_w_dokumentacji()
    (cel / "index.html").write_text(strona_html(stany, uzycie), encoding="utf-8")
    for st, opis in ETYKIETY.items():
        lista = [p for p, s in stany.items() if s == st]
        print(f"{opis}: {len(lista)}")
        if st != "zmieniony":
            for p in lista:
                print(f"   {p}")
    bez_pliku = sorted(set(uzycie) - pliki)
    if bez_pliku:
        print("Osadzone w docs/, a pliku brak:", ", ".join(bez_pliku))
    if args.arkusze:
        shutil.rmtree(cel / "arkusze", ignore_errors=True)
        n = arkusze([p for p in stany if (nowe / p).exists()], nowe, cel / "arkusze")
        print(f"Arkusze: {n} w {cel / 'arkusze'}")
    print(f"Galeria: {cel / 'index.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
