#!/usr/bin/env python
"""Annotated screenshots for the documentation and the Freshdesk knowledge base.

Rules and the full how-to: docs/deweloper/zrzuty-ekranu.md

Usage (with a run-site stack on the Trylogia demo data running):

    uv run bin/zrzuty/docs-screenshots.py --base http://localhost:PORT moj-profil-autora
    uv run python bin/zrzuty/docs-screenshots.py --list

Each scenario writes PNGs to docs/images/<section>/<scenario>/. Highlights and
arrows are drawn as an SVG overlay *inside the page*, anchored to real DOM
elements, so re-running after a UI change re-places them automatically.

Scenariusze: ``scenariusze/`` (spis w ``rejestr.py``), narzędzia: ``narzedzia/``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Obok skryptu leżą pakiety „narzedzia” i „scenariusze”; docs-screenshots-wszystko.py
# ładuje ten plik po ścieżce, więc katalogu może nie być w sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from narzedzia import przegladarka
from narzedzia.dane_demo import demo
from narzedzia.przegladarka import (
    SCENARIOS_WITH_PBN_QUEUE_MESSAGE,
    VIEWPORT,
    add_init_scripts,
    login,
)
from narzedzia.sciezki import IMAGES, REPO
from playwright.sync_api import sync_playwright
from scenariusze.rejestr import SCENARIOS


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("scenario", nargs="*", help="scenario name(s); default: all")
    ap.add_argument("--base", default="http://localhost:8000", help="BPP base URL")
    ap.add_argument("--list", action="store_true", help="list scenarios and exit")
    args = ap.parse_args()

    if args.list:
        for name, (subdir, fn) in SCENARIOS.items():
            print(f"{name:24} -> docs/images/{subdir}/  ({fn.__doc__})")
        return 0
    unknown = set(args.scenario) - set(SCENARIOS)
    if unknown:
        ap.error(f"unknown scenario(s): {', '.join(sorted(unknown))}")

    base = args.base.rstrip("/")
    demo()  # demo objects up front: before any scenario changes the data
    with sync_playwright() as pw:
        # channel="chromium" = full Chromium (not the headless shell), which
        # honours --lang, so native widgets read "Wybierz plik", not "Choose File".
        browser = pw.chromium.launch(
            channel="chromium",
            args=["--lang=pl"],
        )
        ctx = browser.new_context(
            viewport=VIEWPORT, device_scale_factor=2, locale="pl-PL"
        )
        add_init_scripts(ctx)
        page = ctx.new_page()
        login(page, base)
        for name in args.scenario or list(SCENARIOS):
            przegladarka._hide_pbn_queue_message = (
                name not in SCENARIOS_WITH_PBN_QUEUE_MESSAGE
            )
            subdir, fn = SCENARIOS[name]
            out = IMAGES / subdir
            out.mkdir(parents=True, exist_ok=True)
            fn(page, base, out)
            print(f"{name}: {out.relative_to(REPO)}")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
