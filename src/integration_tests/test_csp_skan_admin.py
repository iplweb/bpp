"""Skan panelu ``/admin/`` pod WYMUSZANĄ ostrą polityką CSP (Chromium).

Uruchamiany na żądanie (``make csp-admin``), poza zwykłą suitą (kilka minut).
Skan nie przerywa się na pierwszym naruszeniu, tylko zbiera wszystkie
i zapisuje raport. Panel jest już zgodny z ostrą polityką — skan pilnuje,
żeby tak zostało (kluczowe strony sprawdza też ``test_csp_admin.py``).

Odwiedza: pulpit, listę i formularz dodawania każdego zarejestrowanego
modelu oraz formularze edycji kilku przykładowych rekordów. Nic nie klika —
atrybuty ``on*`` i adresy ``javascript:`` ujawniłyby się dopiero po
kliknięciu; te łapie strażnik statyczny ``bin/ci/check-csp-inline.py``.

Zmienne środowiska:

* ``BPP_CSP_SKAN_ADMIN=1`` — włącza test (bez niej jest pomijany),
* ``BPP_CSP_SKAN_WYNIK`` — ścieżka raportu JSON (domyślnie
  ``csp-skan-admin.json`` w bieżącym katalogu).
"""

import json
import os
import re
from collections import Counter

import pytest
from django.contrib import admin
from django.urls import NoReverseMatch, reverse
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page

from integration_tests.test_csp_ostra_w_przegladarce import _wymus_ostra_polityke

pytestmark = pytest.mark.skipif(
    os.environ.get("BPP_CSP_SKAN_ADMIN") != "1",
    reason="skan /admin/ na żądanie: make csp-admin (BPP_CSP_SKAN_ADMIN=1)",
)


def _adresy(obiekty):
    adresy = [reverse("admin:index")]
    for model in admin.site._registry:
        meta = model._meta
        for akcja in ("changelist", "add"):
            try:
                adresy.append(
                    reverse(f"admin:{meta.app_label}_{meta.model_name}_{akcja}")
                )
            except NoReverseMatch:
                continue  # model bez tej strony (np. tylko do odczytu)
    for obj in obiekty:
        meta = obj._meta
        try:
            adresy.append(
                reverse(
                    f"admin:{meta.app_label}_{meta.model_name}_change", args=[obj.pk]
                )
            )
        except NoReverseMatch:
            continue  # model niezarejestrowany w adminie
    return adresy


def _klucz(naruszenie: str) -> str:
    """Naruszenie bez adresu i numeru linii — do grupowania między stronami."""
    bez_hosta = re.sub(r"https?://[^/\s]+", "", naruszenie)
    return re.sub(r"\s+", " ", re.sub(r"^(\S+ \S* )\S*:\d+ ", r"\1", bez_hosta))[:110]


@pytest.mark.timeout(3600)
def test_skan_admina_pod_ostra_polityka(
    channels_live_server,
    admin_page: Page,
    uczelnia,
    wydawnictwo_ciagle,
    wydawnictwo_zwarte,
    autor_jan_kowalski,
    jednostka,
    zrodlo,
):
    wydawnictwo_ciagle.dodaj_autora(autor_jan_kowalski, jednostka)
    obiekty = [
        uczelnia,
        wydawnictwo_ciagle,
        wydawnictwo_zwarte,
        autor_jan_kowalski,
        jednostka,
        zrodlo,
    ]

    _wymus_ostra_polityke(admin_page)
    bledy_js = []
    admin_page.on("pageerror", lambda blad: bledy_js.append(str(blad)))

    adresy = _adresy(obiekty)
    strony = {}
    for adres in adresy:
        bledy_js.clear()
        try:
            odpowiedz = admin_page.goto(channels_live_server.url + adres, timeout=30000)
            admin_page.wait_for_load_state("load", timeout=30000)
            admin_page.wait_for_timeout(300)
            naruszenia = admin_page.evaluate("window.__naruszeniaCsp || []")
            status = odpowiedz.status if odpowiedz else None
        except PlaywrightError as blad:
            # Raport ma objąć wszystkie strony — błąd nawigacji zapisujemy.
            naruszenia, status = [f"BŁĄD NAWIGACJI: {blad}"], None
        if naruszenia or bledy_js or (status and status >= 500):
            strony[adres] = {
                "status": status,
                "naruszenia": sorted(set(naruszenia)),
                "bledy_js": sorted(set(bledy_js)),
            }

    grupy = Counter(_klucz(n) for s in strony.values() for n in s["naruszenia"])
    raport = {
        "stron_odwiedzonych": len(adresy),
        "stron_z_problemami": len(strony),
        "najczestsze_naruszenia": grupy.most_common(40),
        "strony": strony,
    }
    sciezka = os.environ.get("BPP_CSP_SKAN_WYNIK", "csp-skan-admin.json")
    with open(sciezka, "w", encoding="utf-8") as plik:
        json.dump(raport, plik, ensure_ascii=False, indent=1)

    print(
        f"\nSkan /admin/ pod ostrą CSP: {len(strony)} z {len(adresy)} stron "
        f"z naruszeniami lub błędami JS. Raport: {sciezka}"
    )
    for klucz, liczba in grupy.most_common(15):
        print(f"  {liczba:4} stron | {klucz}")
