"""Obiekty danych demo i konta, na których robimy zrzuty."""

from __future__ import annotations

import os
import sys

from narzedzia.sciezki import REPO

# Obiekty danych demo (autorzy, jednostki, prace, czasopisma), które pokazują
# scenariusze. Nie wpisujemy ich na sztywno: pk i nazwy zależą od wygenerowanych
# danych. Bierzemy je z `manage.py obiekty_demo_zrzutow` — tych samych reguł
# (bpp.demo_data.zrzuty) używają skrypty bin/zrzuty/dane/*.py, więc scenariusz
# trafia w obiekty, które skrypt przygotował. Scenariusze działają w Playwright
# (pętla zdarzeń), a nie w ORM — stąd osobny proces, uruchamiany raz.
_OBIEKTY_DEMO: dict | None = None


def _env_bazy_demo() -> dict:
    """Środowisko dla manage.py: baza ze stosu run-site (pliki .dev_helpers_*),
    chyba że zmienne DJANGO_BPP_DB_* ustawiono już ręcznie."""
    env = dict(os.environ)
    port = REPO / ".dev_helpers_pg_port"
    if "DJANGO_BPP_DB_PORT" not in env and port.exists():
        host = REPO / ".dev_helpers_pg_host"
        env.update(
            DJANGO_BPP_SKIP_DOTENV="1",
            DJANGO_BPP_DB_HOST=(
                host.read_text().strip() if host.exists() else "localhost"
            ),
            DJANGO_BPP_DB_PORT=port.read_text().strip(),
            DJANGO_BPP_DB_NAME="bpp",
            DJANGO_BPP_DB_USER="bpp",
            DJANGO_BPP_DB_PASSWORD="password",
        )
        redis = REPO / ".dev_helpers_redis_port"
        if redis.exists():
            env["DJANGO_BPP_REDIS_PORT"] = redis.read_text().strip()
    return env


def demo(*klucze: str | int):
    """Obiekt danych demo, np. ``demo("olenka", "url")``.

    Gdy danych dla scenariusza nie przygotowano (brak skryptu bin/zrzuty/dane/*.py),
    kończy się komunikatem, który skrypt uruchomić."""
    import json
    import subprocess

    global _OBIEKTY_DEMO
    if _OBIEKTY_DEMO is None:
        wynik = subprocess.run(
            [sys.executable, str(REPO / "src" / "manage.py"), "obiekty_demo_zrzutow"],
            env=_env_bazy_demo(),
            capture_output=True,
            text=True,
            check=False,
        )
        if wynik.returncode:
            sys.exit(f"manage.py obiekty_demo_zrzutow:\n{wynik.stderr}{wynik.stdout}")
        _OBIEKTY_DEMO = json.loads(wynik.stdout)
    v = _OBIEKTY_DEMO
    for k in klucze:
        if isinstance(v, dict) and "brak" in v:
            sys.exit(v["brak"])
        v = v[k]
    if isinstance(v, dict) and "brak" in v:
        sys.exit(v["brak"])
    return v


# Demo account created per docs/deweloper/zrzuty-ekranu.md — an ordinary
# author (no staff/superuser), so screenshots show what a typical user sees.
DEMO_USER = "olenka"

# Local throwaway demo DB only; password == username keeps secret scanners quiet.
DEMO_PASSWORD = DEMO_USER

# Second demo account with NO linked author, for "Brak powiązania z autorem".
DEMO_USER_BEZ_AUTORA = "rzedzian"

# Third demo account in the group "generowanie raportów" (reports, slots).
DEMO_USER_RAPORTY = "krystyna"
DEMO_USER_REDAKTOR = "skrzetuski"  # demo editor: is_staff + "wprowadzanie danych"
DEMO_USER_ADMIN = "zagloba"  # demo superuser for administrator pages
