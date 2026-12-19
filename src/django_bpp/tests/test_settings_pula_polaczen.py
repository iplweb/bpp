"""Ustawienia puli połączeń (``DJANGO_BPP_DB_POOL``).

Moduł ustawień czyta zmienne środowiskowe przy imporcie, więc każdy wariant
sprawdzamy w osobnym procesie.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2]

SKRYPT = (
    "import json; from django_bpp.settings import base; "
    "d = base.DATABASES['default']; "
    "print(json.dumps({'pool': d.get('OPTIONS', {}).get('pool'), "
    "'conn_max_age': d['CONN_MAX_AGE'], "
    "'health': d.get('CONN_HEALTH_CHECKS', False)}))"
)


def _ustawienia_bazy(**zmienne):
    env = {k: v for k, v in os.environ.items() if not k.startswith("DJANGO_BPP_DB_")}
    env.update(zmienne, DJANGO_BPP_SKIP_DOTENV="1")
    wynik = subprocess.run(
        [sys.executable, "-c", SKRYPT],
        cwd=SRC,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(wynik.stdout.strip().splitlines()[-1])


def test_pula_domyslnie_wylaczona():
    d = _ustawienia_bazy()
    assert d["pool"] is None


@pytest.mark.parametrize("conn_max_age", ["0", "600"])
def test_pula_wlaczona_sprawdza_polaczenia(conn_max_age):
    d = _ustawienia_bazy(
        DJANGO_BPP_DB_POOL="1",
        DJANGO_BPP_DB_POOL_MAX_SIZE="7",
        DJANGO_BPP_CONN_MAX_AGE=conn_max_age,
    )
    assert d["pool"]["max_size"] == 7
    # Pula wymaga CONN_MAX_AGE = 0, a martwe połączenie z puli musi zostać
    # wykryte przed użyciem (idle_session_timeout po stronie bazy).
    assert d["conn_max_age"] == 0
    assert d["health"] is True
