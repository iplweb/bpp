"""Rozłączenie przeglądarki w trakcie żądania nie może zawiesić serwera.

Django 6.1 po rozłączeniu od razu wychodzi z ``ThreadSensitiveContext``, choć
wątek z synchronicznym middleware jeszcze czeka na pętlę zdarzeń. asgiref przed
3.12 blokował wtedy pętlę do końca tego wątku: jedno czekało na drugie i proces
nie odpowiadał już nikomu (django/asgiref#535).
"""

import subprocess
import sys

# W osobnym procesie: przy zakleszczeniu nie da się zatrzymać wątku, więc test
# zawiesiłby cały przebieg zamiast paść.
SKRYPT = """
import asyncio
import threading

from asgiref.sync import ThreadSensitiveContext, async_to_sync, sync_to_async

w_srodku = threading.Event()


async def widok():
    w_srodku.set()
    await asyncio.sleep(0.2)


def middleware():
    async_to_sync(widok)()


async def main():
    async with ThreadSensitiveContext():
        zadanie = asyncio.create_task(sync_to_async(middleware)())
        while not w_srodku.is_set():
            await asyncio.sleep(0.01)
        # Przeglądarka się rozłączyła: wychodzimy, nie czekając na wątek.
    await zadanie


asyncio.run(main())
print("petla dziala")
"""


def test_wyjscie_z_kontekstu_nie_blokuje_petli_zdarzen():
    wynik = subprocess.run(
        [sys.executable, "-c", SKRYPT],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert "petla dziala" in wynik.stdout, wynik.stderr
