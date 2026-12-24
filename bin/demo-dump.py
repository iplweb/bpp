#!/usr/bin/env python
"""Gotowa baza demo (motyw Trylogia) do pobrania zamiast generowania od zera.

    uv run python bin/demo-dump.py uruchom [ARGUMENTY run-site]
    uv run python bin/demo-dump.py pobierz           # tylko ścieżka do dumpa
    uv run python bin/demo-dump.py zbuduj            # dump z bieżącego kodu
    uv run python bin/demo-dump.py opublikuj         # zbuduj + wyślij na GitHuba

Dump to stan „glowny” z ``bin/zrzuty/docs-screenshots-wszystko.py``:
``create_demo_data`` motywu Trylogia, konta demo (olenka, rzedzian, krystyna; hasło = login) i dane
ze wszystkich skryptów ``bin/zrzuty/dane/*.py`` poza stanami osobnymi (POLON,
tabela krzyżowa). Leży w GitHub Release ``demo-data`` repozytorium
iplweb/bpp-demo-data razem z plikami media (np. PDF zgłoszenia) i ``meta.json``. ``run-site`` po
odtworzeniu sam stosuje migracje nowsze niż dump.

Opis: docs/deweloper/dane-demo.md, sekcja „Gotowa baza demo do pobrania”.
"""

from __future__ import annotations

import argparse
import base64
import datetime
import gzip
import hashlib
import importlib.util
import json
import os
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# Osobne repo: release danych demo nie miesza się z wydaniami BPP.
GH_REPO = "iplweb/bpp-demo-data"
TAG = "demo-data"
DUMP = "bpp-demo-trylogia.sql.gz"
MEDIA = "bpp-demo-trylogia-media.tar.gz"
META = "meta.json"
URL = f"https://github.com/{GH_REPO}/releases/download/{TAG}"
CACHE = Path(
    os.environ.get("BPP_DEMO_CACHE")
    or Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "bpp-demo"
)

# Pliki z pól FileField/ImageField, które istnieją w MEDIA_ROOT: tylko te
# trafiają do archiwum media (katalog src/media bywa zaśmiecony innymi).
# W publicznym dumpie żadne konto nie działa: wszystkie wyłączone, bez hasła,
# bez historii haseł. Lista kont aktywnych przed wyłączeniem idzie do
# meta.json — lokalnie `pobierz` włącza je z hasłem = login.
WYLACZ_KONTA = """
import json
from pathlib import Path
from password_policies.models import PasswordChangeRequired, PasswordHistory
from bpp.models import BppUser

konta = sorted(BppUser.objects.filter(is_active=True).values_list(
    "username", flat=True))
for u in BppUser.objects.all():
    u.is_active = False
    u.set_unusable_password()
    u.save(update_fields=["is_active", "password"])
PasswordHistory.objects.all().delete()
PasswordChangeRequired.objects.all().delete()
Path(OUT).write_text(json.dumps(konta))
"""

PLIKI_MEDIA = """
from pathlib import Path
from django.apps import apps
from django.conf import settings
from django.db import models

nazwy = set()
for model in apps.get_models():
    pola = [f.name for f in model._meta.concrete_fields
            if isinstance(f, models.FileField)]
    for pole in pola:
        wartosci = model._default_manager.exclude(**{pole: ""}).exclude(
            **{pole + "__isnull": True}).values_list(pole, flat=True)
        nazwy.update(w for w in wartosci if (Path(settings.MEDIA_ROOT) / w).is_file())
Path(OUT).write_text("\\n".join(sorted(nazwy)))
print("MEDIA_ROOT=" + str(settings.MEDIA_ROOT))
"""


def wszystko():
    """Moduł bin/zrzuty/docs-screenshots-wszystko.py (myślnik w nazwie: importlib)."""
    spec = importlib.util.spec_from_file_location(
        "docs_screenshots_wszystko",
        REPO / "bin" / "zrzuty" / "docs-screenshots-wszystko.py",
    )
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def kontener_pg(port: str) -> str:
    """Kontener PostgreSQL run-site, rozpoznany po opublikowanym porcie."""
    wynik = subprocess.run(
        ["docker", "ps", "-q", "--filter", f"publish={port}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    if len(wynik) != 1:
        raise SystemExit(f"Nie umiem wskazać kontenera PostgreSQL na porcie {port}.")
    return wynik[0]


def pg_dump(kontener: str, baza: str, cel: Path) -> None:
    """pg_dump w kontenerze (na hoście nie musi być klienta PostgreSQL)."""
    with cel.open("wb") as plik:
        dump = subprocess.Popen(
            ["docker", "exec", kontener, "pg_dump", "-U", "bpp", "-d", baza]
            + ["--no-owner", "--no-privileges"],
            stdout=subprocess.PIPE,
        )
        gz = subprocess.run(["gzip", "-9"], stdin=dump.stdout, stdout=plik)
        dump.stdout.close()
        if dump.wait() or gz.returncode:
            raise SystemExit("pg_dump nie powiódł się.")


def zbuduj(wyjscie: Path) -> None:
    w = wszystko()
    wyjscie.mkdir(parents=True, exist_ok=True)
    robocze = Path(tempfile.mkdtemp(prefix="bpp-demo-dump-"))
    with w.Srodowisko(robocze) as s:
        w.przygotuj_dane(s, {"glowny"}, robocze)
        # przygotuj_dane kończy na stanie „glowny” w bazie roboczej.
        lista = robocze / "media.txt"
        s.shell(f"OUT = {str(lista)!r}\n" + PLIKI_MEDIA, "lista plików media")
        konta = robocze / "konta.json"
        s.shell(f"OUT = {str(konta)!r}\n" + WYLACZ_KONTA, "wyłączenie kont")
        print("  pg_dump", flush=True)
        pg_dump(kontener_pg(s.pg_port), w.BAZA, wyjscie / DUMP)
    log = (robocze / "dane.log").read_text()
    media_root = Path(log.split("MEDIA_ROOT=")[-1].split("\n")[0])
    nazwy = [n for n in lista.read_text().splitlines() if n]
    with tarfile.open(wyjscie / MEDIA, "w:gz") as tar:
        for nazwa in nazwy:
            tar.add(media_root / nazwa, arcname=nazwa)
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True
    ).stdout.strip()
    meta = {
        "utworzono": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "commit": sha,
        "motyw": "trylogia",
        "stan": "glowny (bin/zrzuty/docs-screenshots-wszystko.py)",
        "pliki_media": len(nazwy),
        "konta_demo": json.loads(konta.read_text()),
        "rozmiar_dumpa": (wyjscie / DUMP).stat().st_size,
    }
    (wyjscie / META).write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    shutil.rmtree(robocze)
    print(
        f"Gotowe: {wyjscie / DUMP} ({meta['rozmiar_dumpa'] // 1024} KiB), "
        f"{len(nazwy)} plików media."
    )


def opublikuj(katalog: Path) -> None:
    if subprocess.run(
        ["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True
    ).stdout.strip():
        raise SystemExit(
            "Drzewo robocze ma niezacommitowane zmiany — "
            "dump nie odpowiadałby żadnemu commitowi."
        )
    zbuduj(katalog)
    meta = json.loads((katalog / META).read_text())
    notatka = (
        "Gotowa baza demo BPP (motyw Trylogia, stan po skryptach "
        "bin/zrzuty/dane/*.py). Użycie: `uv run python bin/demo-dump.py uruchom`.\n\n"
        f"Zbudowano {meta['utworzono']} z commita {meta['commit']}.\n"
        "Release jest nadpisywany przy każdej przebudowie."
    )
    gh = ["gh", "release", "--repo", GH_REPO]
    istnieje = subprocess.run([*gh, "view", TAG], capture_output=True).returncode == 0
    if not istnieje:
        subprocess.run(
            [
                *gh,
                "create",
                TAG,
                "--title",
                "Dane demo (Trylogia)",
                "--notes",
                notatka,
                "--prerelease",
            ],
            check=True,
        )
    else:
        subprocess.run([*gh, "edit", TAG, "--notes", notatka], check=True)
    subprocess.run(
        [
            *gh,
            "upload",
            TAG,
            "--clobber",
            *(str(katalog / n) for n in (DUMP, MEDIA, META)),
        ],
        check=True,
    )
    print(f"Opublikowano: https://github.com/{GH_REPO}/releases/tag/{TAG}")


def _pobierz_plik(nazwa: str, cel: Path) -> None:
    tymczasowy = cel.with_suffix(cel.suffix + ".part")
    with (
        urllib.request.urlopen(f"{URL}/{nazwa}", timeout=60) as r,
        tymczasowy.open("wb") as f,
    ):
        shutil.copyfileobj(r, f)
    tymczasowy.replace(cel)


def pobierz(media: Path | None) -> Path:
    """Dump w cache; ponowne pobranie tylko, gdy na GitHubie jest nowszy."""
    CACHE.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(f"{URL}/{META}", timeout=30) as r:
            zdalne = json.load(r)
    except (urllib.error.URLError, OSError) as e:
        if not (CACHE / DUMP).exists():
            raise SystemExit(f"Nie mogę pobrać {URL}/{META}: {e}") from e
        print(f"Brak połączenia ({e}) — używam dumpa z cache.", file=sys.stderr)
        zdalne = None
    lokalne = (
        json.loads((CACHE / META).read_text()) if (CACHE / META).exists() else None
    )
    if zdalne is not None and (zdalne != lokalne or not (CACHE / DUMP).exists()):
        print(f"Pobieram dane demo z {zdalne['utworzono']} …", file=sys.stderr)
        _pobierz_plik(DUMP, CACHE / DUMP)
        _pobierz_plik(MEDIA, CACHE / MEDIA)
        (CACHE / META).write_text(json.dumps(zdalne, indent=2, ensure_ascii=False))
    if media is not None and (CACHE / MEDIA).exists():
        media.mkdir(parents=True, exist_ok=True)
        with tarfile.open(CACHE / MEDIA) as tar:
            tar.extractall(media, filter="data")
    # Zwykły .sql run-site ładuje skryptem startowym kontenera; .sql.gz
    # wymagałby klienta psql na hoście. Na końcu: konta demo włączone.
    sql = CACHE / DUMP.replace(".sql.gz", "-lokalnie.sql")
    if not sql.exists() or sql.stat().st_mtime < (CACHE / DUMP).stat().st_mtime:
        konta = json.loads((CACHE / META).read_text()).get("konta_demo", [])
        with gzip.open(CACHE / DUMP) as zrodlo, sql.open("wb") as cel:
            shutil.copyfileobj(zrodlo, cel)
            cel.write(wlacz_konta_sql(konta).encode())
    return sql


def haslo_django(haslo: str, iteracje: int = 100_000) -> str:
    """Hash w formacie PBKDF2PasswordHasher Django (przy logowaniu Django
    sam podniesie liczbę iteracji)."""
    sol = secrets.token_hex(11)
    skrot = hashlib.pbkdf2_hmac("sha256", haslo.encode(), sol.encode(), iteracje)
    return f"pbkdf2_sha256${iteracje}${sol}${base64.b64encode(skrot).decode()}"


def wlacz_konta_sql(konta: list[str]) -> str:
    """Tylko do lokalnej kopii: konta demo z hasłem = login, ze świeżą
    historią hasła (inaczej password_policies wymusi zmianę)."""
    linie = ["\n-- bin/demo-dump.py: konta demo włączone lokalnie, hasło = login"]
    for login in konta:
        if not login.replace("-", "").replace("_", "").isalnum():
            raise SystemExit(f"Nietypowy login w meta.json: {login!r}")
        haslo = haslo_django(login)
        uzytkownik = f"(SELECT id FROM public.bpp_bppuser WHERE username = '{login}')"
        linie += [
            f"UPDATE public.bpp_bppuser SET is_active = true, password = '{haslo}'"
            f" WHERE username = '{login}';",
            "INSERT INTO public.password_policies_passwordhistory"
            f" (created, password, user_id) VALUES (now(), '{haslo}', {uzytkownik});",
        ]
    return "\n".join(linie) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="polecenie", required=True)
    # Argumenty run-site (np. --no-browser) przechodzą bez zmian: parse_known_args.
    sub.add_parser("uruchom", help="pobierz i uruchom run-site na danych demo")
    p = sub.add_parser("pobierz", help="pobierz do cache i wypisz ścieżkę dumpa")
    p.add_argument("--media", type=Path, help="rozpakuj pliki media do katalogu")
    z = sub.add_parser("zbuduj", help="zbuduj dump z bieżącego kodu")
    z.add_argument("--wyjscie", type=Path, default=REPO / "demo-dump")
    o = sub.add_parser("opublikuj", help="zbuduj i wyślij do GitHub Release")
    o.add_argument("--wyjscie", type=Path, default=REPO / "demo-dump")
    args, reszta = ap.parse_known_args()
    if reszta and args.polecenie != "uruchom":
        ap.error(f"nieznane argumenty: {' '.join(reszta)}")

    if args.polecenie == "zbuduj":
        zbuduj(args.wyjscie)
    elif args.polecenie == "opublikuj":
        opublikuj(args.wyjscie)
    elif args.polecenie == "pobierz":
        print(pobierz(args.media))
    else:
        dump = pobierz(REPO / "src" / "media")
        run_site = Path(sys.executable).with_name("run-site")
        os.execv(run_site, [str(run_site), "run", "--from-dump", str(dump), *reszta])
    return 0


if __name__ == "__main__":
    sys.exit(main())
