"""BPP-specific hooks dla `run-site` CLI.

Callable wskazane w `runsite.toml`:

- :func:`clear_password_policy` — odpalany jako `[[hooks.post_superuser]]`.
  Po utworzeniu/nadpisaniu admina kasuje wymog zmiany hasla z
  `password_policies` i dodaje swiezy wpis PasswordHistory, zeby middleware
  nie wymuszalo zmiany przy pierwszym logowaniu. Dawniej zaszyte w
  `runsite_setup_admin._clear_password_change_required` /
  `_refresh_password_history`.

- :func:`zabezpiecz_lokalna_kopie` — `[[hooks.post_migrate]]`, zawsze:
  zamyka kolejke eksportu do PBN przyniesiona z kopia bazy
  (`pbn_bezpiecznik_lokalnej_kopii`).

- :func:`odswiez_motywy` — `[[hooks.post_migrate]]`, zawsze: przebudowuje
  motywy z konfiguratora wygladu z biezacego SCSS.

- :func:`fetch_pbn_token` — odpalany jako `[[hooks.post_superuser]]` z
  dynamicznym CLI flagiem `--get-pbn-token-from`. Pobiera po SSH
  konfiguracje aplikacji PBN i token uzytkownika
  (`pbn_konfiguracja_z_serwera`). Gdy flag nie jest podany, no-op.

Hooki run-site sa wywolywane przez `manage.py shell -c`, wiec Django jest
juz zaladowany — mozemy bez ceregieli importowac modele i wolac
`call_command`. Sygnatura: `def hook(ctx: dict) -> None`. Ctx zawiera
m.in. ``ctx["opts"]`` (dynamic CLI args), ``ctx["superuser"]`` (gdy
post_superuser), ``ctx["postgres"]`` itd.
"""

from __future__ import annotations

import io
import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

#: Slad po nieudanej przebudowie motywow. run-site porzuca wyjscie hookow,
#: ktore sie udaly, a hook z bledem zatrzymuje stack — ostrzezenie wypisuje
#: wiec system check `bpp.W501` w logu runservera (`bpp/checks.py`).
PLIK_BLEDU_MOTYWOW = (
    Path(__file__).resolve().parents[2] / ".run-site" / "blad-motywow.txt"
)

#: Wartosci `--pbn-automaty`, ktore odblokowuja automaty wysylki do PBN.
WARTOSCI_WLACZ = frozenset({"wlacz", "włącz", "tak", "1", "on"})


def clear_password_policy(ctx: dict) -> None:
    """Skasuj wymog zmiany hasla i dodaj swiezy PasswordHistory dla admina.

    Idempotent. No-op gdy `password_policies` nie ma w INSTALLED_APPS.
    """
    superuser = ctx.get("superuser") or {}
    username = superuser.get("username", "admin")

    from django.contrib.auth import get_user_model

    User = get_user_model()
    try:
        user = User.objects.get(username=username)
    except User.DoesNotExist:
        # Hook biegnie po `run-site` `[superuser]` block, wiec uzytkownik
        # powinien istniec. Gdy nie istnieje — pewnie superuser jest wylaczony
        # i nic nie ma do roboty.
        logger.info("[runsite-hook] clear_password_policy: brak %s, pomijam", username)
        return

    _clear_password_change_required(user)
    _refresh_password_history(user)


def _clear_password_change_required(user) -> None:
    try:
        from password_policies.models import PasswordChangeRequired
    except ImportError:
        return  # password_policies nieobecne — nic do roboty

    deleted, _ = PasswordChangeRequired.objects.filter(user=user).delete()
    if deleted:
        logger.info(
            "[runsite-hook] Usunieto %d wpisow PasswordChangeRequired dla %s",
            deleted,
            user,
        )


def _refresh_password_history(user) -> None:
    """Dodaj swiezy wpis PasswordHistory zeby middleware nie wymuszal zmiany.

    `password_policies.middleware.PasswordChangeMiddleware` sprawdza wiek
    ostatniego ``PasswordHistory`` (lub ``date_joined`` jako fallback)
    wzgledem ``PASSWORD_DURATION_SECONDS``. Po restore dumpa wpisy admina
    sa stare → haslo przeterminowane. Swiezy wpis (auto_now_add) sprawia,
    ze ``get_newest(user)`` zwraca aktualny timestamp.
    """
    try:
        from password_policies.models import PasswordHistory
    except ImportError:
        return

    PasswordHistory.objects.create(user=user, password=user.password)
    logger.info("[runsite-hook] Dodano swiezy PasswordHistory dla %s", user)


def zabezpiecz_lokalna_kopie(ctx: dict) -> None:
    """Zamknij kolejke eksportu do PBN przyniesiona z kopia bazy.

    Biegnie przy KAZDYM starcie run-site (idempotentne; na swiezej bazie
    z baseline nie ma czego zamykac). `--pbn-automaty wlacz` dodatkowo
    odblokowuje automaty wysylki (swiadome testowanie kolejki). Po `--from-dump` z bazy klienta
    w kolejce leza wpisy z produkcji — bez tego pierwszy zapisany token PBN
    albo watchdog wyslalby je z maszyny dewelopera do prawdziwego PBN.

    Odmowa bezpiecznika (instancja nie wyglada na lokalna) jest logowana,
    nie zatrzymuje stacku.
    """
    from django.core.management import CommandError, call_command

    # Przelacznik automatow jest USTAWIANY przy kazdym starcie: bez flagi
    # wraca do „wstrzymane", wiec odblokowanie z poprzedniej sesji (kontenery
    # z `--reuse`) nie przezywa restartu po cichu.
    wlacz = str((ctx.get("opts") or {}).get("pbn_automaty") or "").strip().lower()
    automaty = "wlacz" if wlacz in WARTOSCI_WLACZ else "wstrzymaj"

    wyjscie = io.StringIO()
    try:
        call_command(
            "pbn_bezpiecznik_lokalnej_kopii",
            potwierdzenie=True,
            automaty=automaty,
            stdout=wyjscie,
        )
    except CommandError as exc:
        logger.warning("[runsite-hook] PBN bezpiecznik: %s", exc)
    _zaloguj_wyjscie("PBN bezpiecznik", wyjscie)


def odswiez_motywy(ctx: dict) -> None:
    """Przebuduj motywy z konfiguratora wygladu z biezacego SCSS.

    `wszystkie=True`, bo lokalnie wersja BPP nie zmienia sie miedzy
    commitami: bez tego zmiana SCSS nie weszlaby do motywu przy `--reuse`.
    Baza bez motywow — komenda od razu konczy.

    Awaria (np. brak Node'a) nie zatrzymuje stacku: zostaje stary CSS,
    a ostrzezenie pokazuje runserver (patrz `PLIK_BLEDU_MOTYWOW`).
    """
    from django.core.management import CommandError, call_command

    PLIK_BLEDU_MOTYWOW.unlink(missing_ok=True)
    wyjscie = io.StringIO()
    try:
        call_command("odswiez_motywy", wszystkie=True, stdout=wyjscie)
    except (CommandError, subprocess.TimeoutExpired) as exc:
        logger.warning("[runsite-hook] Motywy: %s", exc)
        PLIK_BLEDU_MOTYWOW.parent.mkdir(exist_ok=True)
        PLIK_BLEDU_MOTYWOW.write_text(str(exc), encoding="utf-8")
    _zaloguj_wyjscie("Motywy", wyjscie)


def fetch_pbn_token(ctx: dict) -> None:
    """Pobierz z serwera (SSH) konfiguracje aplikacji PBN i token uzytkownika.

    No-op gdy uzytkownik nie podal `--get-pbn-token-from LOGIN@HOST`.
    Przenosi adres API, nazwe i token aplikacji PBN kazdej uczelni oraz
    tokeny PBN uzytkownika LOGIN (osobne dla kazdej uczelni) — jawne wartosci odczytuje ORM serwera, lokalny zapis szyfruje je
    lokalnym kluczem (kopia bazy z serwera ma te pola zaszyfrowane kluczem,
    ktorego lokalnie nie ma). Cala logika: `pbn_api/konfiguracja_z_serwera.py`.

    Bledy SSH sa logowane (nie raise), bo serwer dziala bez aktualnego tokenu
    — przyklad: deweloper nie jest na VPN-ie, ale chce uruchomic stack.
    """
    from django.core.management import CommandError, call_command

    opts = ctx.get("opts") or {}
    raw_source = opts.get("pbn_ssh_source")
    if not raw_source:
        return  # flag nie podany — nic do roboty

    wyjscie = io.StringIO()
    try:
        call_command(
            "pbn_konfiguracja_z_serwera",
            raw_source,
            stdout=wyjscie,
            remote_deploy_path=opts.get("pbn_remote_deploy_path") or "~/bpp-deploy",
            remote_compose_service=(
                opts.get("pbn_remote_compose_service") or "appserver"
            ),
        )
    except CommandError as exc:
        logger.warning("[runsite-hook] PBN: %s", exc)
    _zaloguj_wyjscie("PBN", wyjscie)


def _zaloguj_wyjscie(prefiks: str, wyjscie: io.StringIO) -> None:
    # Komendy nie wypisuja sekretow (tokeny ida tylko do bazy), wiec ich
    # raport mozna bezpiecznie przepisac do logu run-site.
    for linia in wyjscie.getvalue().splitlines():
        if linia.strip():
            logger.info("[runsite-hook] %s: %s", prefiks, linia)
