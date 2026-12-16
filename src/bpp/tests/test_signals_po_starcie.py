"""Receivery z ``bpp.signals`` działają od samego startu aplikacji.

Zapis Uczelni albo Rzeczownika ma czyścić cache kontekstu także poza
żądaniem HTTP (``manage.py shell``, polecenia, Celery). Sprawdzamy to
w czystym procesie: w procesie testów inne testy importują te moduły same,
więc test przechodziłby zawsze.
"""

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]

_SNIPPET = """
import os, sys
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "django_bpp.settings.test")
import django
django.setup()

assert "bpp.signals" in sys.modules, "BppConfig.ready() nie zaimportował bpp.signals"

from django.db.models.signals import post_save
from bpp.models import Rzeczownik, Uczelnia
from bpp.signals import invalidate_lematy_cache, invalidate_uczelnia_caches

# disconnect() zwraca True tylko wtedy, gdy receiver był podpięty.
assert post_save.disconnect(invalidate_uczelnia_caches, sender=Uczelnia)
assert post_save.disconnect(invalidate_lematy_cache, sender=Rzeczownik)
"""


def test_receivery_bpp_podpiete_po_django_setup():
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join([str(REPO_ROOT), str(REPO_ROOT / "src")]),
        "DJANGO_BPP_TESTING": "1",
    }
    result = subprocess.run(
        [sys.executable, "-c", _SNIPPET],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        "Po samym django.setup() receivery z bpp.signals nie są podpięte — "
        "zapis Uczelni poza żądaniem HTTP nie wyczyści cache.\n\n"
        f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
    )
