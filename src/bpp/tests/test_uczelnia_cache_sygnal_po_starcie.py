"""Receivery czyszczące cache uczelni działają od startu aplikacji.

Receivery ``post_save`` dla ``Uczelnia`` i ``Rzeczownik`` żyją w module
context processora (``bpp.context_processors.uczelnia``). Dopóki nikt go nie
zaimportował — a importuje go dopiero silnik szablonów przy pierwszym
renderowaniu — zapis Uczelni z ``manage.py shell``, polecenia czy zadania
Celery nie czyścił cache kontekstu i strony pokazywały stare ustawienia
(np. kolejność linków zewnętrznych) aż do wygaśnięcia cache.

Test sprawdza w czystym procesie, bez importów z testów (inne testy
importują ten moduł, więc w tym samym procesie przeszłoby zawsze).
"""

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]

_SNIPPET = """
import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "django_bpp.settings.test")
import django
django.setup()

from django.db.models.signals import post_save
from bpp.models import Rzeczownik, Uczelnia

def receivery(model):
    return {
        getattr(r, "__qualname__", repr(r))
        for r in post_save._live_receivers(model)[0]
    }

assert "invalidate_uczelnia_caches" in receivery(Uczelnia), receivery(Uczelnia)
assert "invalidate_lematy_cache" in receivery(Rzeczownik), receivery(Rzeczownik)
"""


def test_receivery_cache_uczelni_podpiete_po_django_setup():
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
        "Po samym django.setup() receivery czyszczące cache uczelni nie są "
        "podpięte — zapis Uczelni poza żądaniem HTTP nie odświeży stron.\n\n"
        f"--- stdout ---\n{result.stdout}\n--- stderr ---\n{result.stderr}"
    )
