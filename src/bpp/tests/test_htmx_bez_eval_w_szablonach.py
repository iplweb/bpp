"""Strażnik: szablony nie używają składni htmx, którą htmx wykonuje przez eval.

htmx wykonuje przez ``Function()`` (dla CSP to ``eval``):

- atrybuty ``hx-on:…`` / ``hx-on-…`` / ``hx-on="…"``,
- filtry zdarzeń w ``hx-trigger``, np. ``change[target.name]``
  albo ``every 30s[document.visibilityState === 'visible']``,
- ``hx-vals="js:…"`` / ``javascript:…`` i każde ``hx-vars``.

Ostra polityka CSP (``django_bpp/csp.py``, ``zaostrz_polityke``) nie ma
``'unsafe-eval'``, więc w przeglądarce każda taka konstrukcja daje raport
„Blocked 'script' from ''” w GlitchTip, a po wymuszeniu polityki przestałaby
działać. Zamiast tego: własne zdarzenie w ``hx-trigger`` i ``htmx.trigger(...)``
albo nasłuch ``htmx:afterRequest`` w skrypcie strony.
"""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2]

WZORCE = [
    (re.compile(r"\b(?:data-)?hx-on(?:[:-][\w:.-]*)?\s*="), "hx-on"),
    (
        re.compile(r"\b(?:data-)?hx-trigger\s*=\s*(\"[^\"]*\[|'[^']*\[)"),
        "filtr zdarzenia w hx-trigger",
    ),
    (
        re.compile(r"\b(?:data-)?hx-vals\s*=\s*[\"']\s*(?:js|javascript):"),
        "js: w hx-vals",
    ),
    (re.compile(r"\b(?:data-)?hx-vars\s*="), "hx-vars"),
]


def _szablony():
    for sciezka in SRC.rglob("templates/**/*"):
        if sciezka.suffix in (".html", ".txt", ".xml") and sciezka.is_file():
            yield sciezka


def test_szablony_bez_htmx_wymagajacego_eval():
    naruszenia = []
    for sciezka in _szablony():
        tekst = sciezka.read_text(encoding="utf-8", errors="replace")
        for nr, linia in enumerate(tekst.splitlines(), start=1):
            for wzorzec, opis in WZORCE:
                if wzorzec.search(linia):
                    naruszenia.append(
                        f"{sciezka.relative_to(SRC)}:{nr}: {opis}: {linia.strip()}"
                    )

    assert not naruszenia, (
        "Szablony używają składni htmx wykonywanej przez Function() — CSP bez "
        "'unsafe-eval' ją zablokuje. Zamiast tego własne zdarzenie w hx-trigger "
        "i htmx.trigger() albo nasłuch htmx:afterRequest w skrypcie:\n"
        + "\n".join(naruszenia)
    )


def test_wzorce_lapia_przyklady():
    przyklady = [
        '<form hx-trigger="change[target.name], submit">',
        "<div hx-trigger=\"every 30s[document.visibilityState === 'visible']\">",
        '<button hx-on:htmx:after-request="f(event)">',
        '<button hx-on-click="f()">',
        '<div hx-vals="js:{a: 1}">',
        '<div hx-vars="a:1">',
    ]
    for przyklad in przyklady:
        assert any(w.search(przyklad) for w, _ in WZORCE), przyklad

    poprawne = [
        '<form hx-trigger="submit, filtry">',
        '<div hx-vals=\'{"rok": "2026"}\'>',
        '<button data-po-odpowiedzi="start">',
    ]
    for przyklad in poprawne:
        assert not any(w.search(przyklad) for w, _ in WZORCE), przyklad
