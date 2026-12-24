import json
import logging
import re
from urllib.parse import unquote_plus

from django.http import HttpResponse
from django.urls import reverse
from django.utils.deprecation import MiddlewareMixin
from django.utils.html import format_html
from rollbar.contrib.django.middleware import RollbarNotifierMiddleware

logger = logging.getLogger("django.request")


class MaliciousRequestBlockingMiddleware(MiddlewareMixin):
    """
    Middleware to block malicious requests including:
    - SQL injection attempts in pagination parameters
    - Requests for PHP, ASP, JSP files (not used in Django)
    - Version control directories (.git, .svn, etc.)
    - Backup and temporary files
    - Configuration files (.env, .htpasswd, etc.)
    - Database dumps and log files
    - Common CMS admin panel probes (WordPress, phpMyAdmin, etc.)
    - Paths exceeding 1024 characters
    - Full URLs (path + query string) exceeding 8192 characters
    - Nested ``?next=`` redirect chains produced by scanner bots (the language
      switcher may carry a single nested ``next``)

    Returns HTTP 444 (No Response) for blocked requests.
    """

    # Maximum length of the full request URL (path + query string).
    # Path alone is capped at 1024 (see process_request); the query string can
    # legitimately carry a single ``next=`` redirect, plus DataTables AJAX
    # requests percent-encode column metadata (``columns%5B0%5D%5Bdata%5D=…``)
    # which for ~10 columns approaches 3 KB. 8192 matches nginx's default
    # ``large_client_header_buffers`` and Apache's ``LimitRequestLine`` while
    # still catching exponentially growing ``?next=`` scanner chains.
    MAX_FULL_PATH_LENGTH = 8192

    # Path substrings exempt from the full-URL length check entirely.
    # DataTables serializes per-column metadata into the query string
    # (``columns[N][data]``, ``[search][value]`` × N columns); on tables
    # with many columns this can exceed even the headroom above. The
    # length check exists to stop scanner-bot redirect chains, which
    # never target ``/api/``, so exempting API endpoints is safe.
    URL_LENGTH_WHITELIST_SUBSTRINGS = ("/api/",)

    # Ile razy najwyżej dekodujemy ``next`` przełącznika języka, szukając
    # kolejnych ogniw łańcucha (patrz ``_jezyk_z_jednym_zagniezdzeniem``).
    MAX_NEXT_DECODE_ROUNDS = 10

    # Blocked file extensions (case-insensitive)
    BLOCKED_EXTENSIONS = (
        # Script files (not used in Django)
        ".php",
        ".php3",
        ".php4",
        ".php5",
        ".phtml",
        ".asp",
        ".aspx",
        ".asmx",
        ".jsp",
        ".jspx",
        ".cgi",
        ".pl",
        # Backup files
        ".bak",
        ".backup",
        ".old",
        ".orig",
        ".copy",
        ".tmp",
        ".temp",
        ".save",
        ".swp",
        ".swo",
        # Database files
        ".sql",
        ".dump",
        ".pgdump",
        ".db",
        ".sqlite",
        ".sqlite3",
        ".mdb",
        # Configuration files
        ".env",
        ".htaccess",
        ".htpasswd",
        ".ini",
        ".conf",
        # Archive files
        ".zip",
        ".tar",
        ".gz",
        ".tgz",
        ".rar",
        ".7z",
        # Log files
        ".log",
        ".out",
        ".err",
    )

    # Blocked path patterns (case-insensitive)
    BLOCKED_PATHS = (
        # Version control directories
        "/.git/",
        "/.svn/",
        "/.hg/",
        "/.bzr/",
        # CMS admin paths
        "/wp-admin/",
        "/wp-login.php",
        "/wp-content/",
        "/wp-includes/",
        "/administrator/",
        "/phpmyadmin/",
        "/phpMyAdmin/",
        "/pma/",
        "/PMA/",
        "/adminer/",
        "/adminer.php",
        "/webadmin/",
        "/cpanel/",
        # Common probes
        "/config.php",
        "/configuration.php",
        "/settings.php",
        "/setup.php",
        "/install.php",
        "/install/",
        "/xmlrpc.php",
        # Webshells
        "/shell.php",
        "/c99.php",
        "/r57.php",
        # IDE directories
        "/.vscode/",
        "/.idea/",
        "/.vs/",
        # Package directories
        "/node_modules/",
        "/__pycache__/",
        "/.pytest_cache/",
        # Config file patterns
        "/web.config",
        "/Web.config",
    )

    # Blocked path suffixes (for vim backups like file.py~)
    BLOCKED_SUFFIXES = ("~",)

    def process_request(self, request):
        # Each checker inspects ``request`` and returns a
        # ``(block_reason, identifier)`` tuple when it wants to block, or
        # ``None`` to let the request fall through to the next check. The
        # checkers run in declaration order — the same order in which the
        # original inline checks were written — so the first matching rule
        # wins and the reported ``block_reason`` is unchanged.
        checks = (
            self._check_path_length,
            self._check_full_url_length,
            self._check_nested_next,
            self._check_pagination,
            self._check_blocked_extension,
            self._check_blocked_path,
            self._check_backup_suffix,
        )
        for check in checks:
            result = check(request)
            if result is not None:
                return self._block_request(request, *result)

        return None

    def _check_path_length(self, request):
        # Block excessively long paths (potential buffer overflow attempts)
        path = request.path
        if len(path) > 1024:
            return ("path_too_long", path[:100])
        return None

    def _check_full_url_length(self, request):
        # Block excessively long full URLs (path + query string). Catches
        # scanner bots that follow login redirects without cookies and end up
        # accumulating exponentially growing percent-encoded ``?next=`` chains.
        # Skip the check for whitelisted paths (e.g. ``/api/`` endpoints which
        # legitimately carry verbose DataTables query params).
        path = request.path
        if any(s in path for s in self.URL_LENGTH_WHITELIST_SUBSTRINGS):
            return None
        full_path = request.get_full_path()
        if len(full_path) > self.MAX_FULL_PATH_LENGTH:
            return ("url_too_long", full_path[:100])
        return None

    def _check_nested_next(self, request):
        # Block nested ``?next=`` redirect chains. Django decodes one level of
        # percent-encoding when parsing query string, so a legitimate single
        # redirect target (e.g. ``next=/foo/``) never contains ``?next=`` —
        # but a re-redirected scanner trail does (``next=/login/?next=/foo``).
        next_param = request.GET.get("next", "")
        if next_param and "?next=" in next_param.lower():
            if self._jezyk_z_jednym_zagniezdzeniem(request, next_param):
                return None
            return ("nested_next", next_param[:100])
        return None

    def _jezyk_z_jednym_zagniezdzeniem(self, request, next_param):
        # Przełącznik języka przekazuje w ``next`` pełny adres bieżącej strony,
        # a strona logowania ma w nim już własne ``next`` — jedno zagnieżdżenie
        # jest tam poprawne. Kolejne ogniwa łańcucha są zwykle zakodowane
        # wielokrotnie, więc przed liczeniem dekodujemy wartość do końca.
        if request.path != reverse("set_language"):
            return False
        for _ in range(self.MAX_NEXT_DECODE_ROUNDS):
            zdekodowany = unquote_plus(next_param)
            if zdekodowany == next_param:
                break
            next_param = zdekodowany
        else:
            return False  # zakodowane głębiej, niż robi to przeglądarka
        return len(re.findall(r"[?&]next=", next_param, re.IGNORECASE)) == 1

    def _check_pagination(self, request):
        # Check pagination parameter for SQL injection
        page_param = request.GET.get("page", "")
        if not page_param:
            return None
        # Allow "last" keyword (Django pagination feature)
        if page_param.lower() == "last":
            return None
        # Block if > 5 chars AND contains non-numeric characters
        if len(page_param) > 5 and not page_param.isdigit():
            return ("pagination", page_param[:100])
        return None

    def _check_blocked_extension(self, request):
        # Check for blocked file extensions
        path = request.path
        path_lower = path.lower()
        for ext in self.BLOCKED_EXTENSIONS:
            if path_lower.endswith(ext):
                return ("blocked_extension", path[:100])
        return None

    def _check_blocked_path(self, request):
        # Check for blocked path patterns
        path = request.path
        path_lower = path.lower()
        for blocked_path in self.BLOCKED_PATHS:
            if blocked_path.lower() in path_lower:
                return ("blocked_path", path[:100])
        return None

    def _check_backup_suffix(self, request):
        # Check for vim backup files (ending with ~)
        path = request.path
        for suffix in self.BLOCKED_SUFFIXES:
            if path.endswith(suffix):
                return ("backup_file", path[:100])
        return None

    def _block_request(self, request, block_reason, identifier):
        """Block a malicious request and log the attempt."""
        logger.warning(
            "Blocked malicious request [%s]: %s",
            block_reason,
            identifier,
            extra={
                "status_code": 444,
                "request": request,
                "remote_addr": request.META.get("REMOTE_ADDR"),
                "user_agent": request.META.get("HTTP_USER_AGENT", "")[:200],
                "block_reason": block_reason,
            },
        )
        # HTTP 444 - No Response (nginx convention for blocking malicious requests)
        return HttpResponse("", status=444)


# Backward compatibility alias
PageParameterValidationMiddleware = MaliciousRequestBlockingMiddleware


class NonHtmlDebugToolbarMiddleware(MiddlewareMixin):
    """
    The Django Debug Toolbar usually only works for views that return HTML.
    This middleware wraps any non-HTML response in HTML if the request
    has a 'debug' query parameter (e.g. http://localhost/foo?debug)
    Special handling for json (pretty printing) and
    binary data (only show data length)
    """

    @staticmethod
    def process_response(request, response):
        debug = request.GET.get("debug", "UNSET")

        if debug != "UNSET":
            if response["Content-Type"] == "application/octet-stream":
                new_content = (
                    "<html><body>Binary Data, "
                    f"Length: {len(response.content)}</body></html>"
                )
                response = HttpResponse(new_content)
            elif response["Content-Type"] != "text/html":
                content = response.content
                try:
                    json_ = json.loads(content)
                    content = json.dumps(json_, sort_keys=True, indent=2)
                except ValueError:
                    pass
                response = HttpResponse(
                    format_html("<html><body><pre>{}</pre></body></html>", content)
                )

        return response


class SiteResolutionMiddleware(MiddlewareMixin):
    """Resolve the current Site and Uczelnia from the request hostname.

    Sets ``request.site`` and ``request._uczelnia`` so that downstream code
    (views, context processors, managers) can access the current university
    without additional DB queries.

    Fallback order:
    1. Match hostname against ``Site.domain``
    2. Use ``settings.SITE_ID`` (backward compat for single-site deployments)
    """

    def process_request(self, request):
        from bpp.models.uczelnia import Uczelnia, ustaw_uczelnie_zadania

        # Rozdzielczość Site i Uczelni jest WSPÓLNA z
        # ``Uczelnia.objects.get_for_request`` (jeden resolver, host-first).
        site = Uczelnia.objects._site_dla_requestu(request)
        request.site = site

        # Multi-hosted: uczelnia z Site (domena), a gdy się nie da — jedyna
        # uczelnia w systemie. Brak → None; jedna → ta; wiele bez wskazania
        # z domeny → None (ŻADNA, nie zgadujemy „domyślnej").
        ustaw_uczelnie_zadania(request, Uczelnia.objects.uczelnia_dla_site(site))

    def process_view(self, request, view_func, view_args, view_kwargs):
        """Block admin access for staff users without access to current site.

        Anonymous users and public pages are not affected.
        Superusers always have access to all sites.
        """
        if not getattr(request, "path", "").startswith("/admin/"):
            return None

        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated or user.is_superuser:
            return None

        uczelnia = getattr(request, "_uczelnia", None)
        if uczelnia is None:
            return None

        # If user has any accessible_uczelnie configured, enforce the check.
        # If user has none (backward compat / not yet configured), allow.
        if (
            user.accessible_uczelnie.exists()
            and not user.accessible_uczelnie.filter(pk=uczelnia.pk).exists()
        ):
            from django.http import HttpResponseForbidden

            return HttpResponseForbidden(
                "Nie masz dostępu do tej uczelni. Skontaktuj się z administratorem."
            )

        return None


class CustomRollbarNotifierMiddleware(RollbarNotifierMiddleware):
    def get_extra_data(self, request, exc):
        from django.conf import settings
        from django.core.exceptions import DisallowedHost

        data = {
            # Identyfikacja instalacji (canonical hostname, pierwsza pozycja
            # z DJANGO_BPP_HOSTNAMES). W single-host = pełna informacja.
            "DJANGO_BPP_HOSTNAME": settings.DJANGO_BPP_HOSTNAME,
        }

        if request is not None:
            try:
                data["request_host"] = request.get_host()
            except DisallowedHost:
                # request.get_host() może rzucić DisallowedHost — być może
                # to właśnie ten exception już raportujemy. Nie blokuj
                # wzbogacania payloadu, zaznacz informacją.
                data["request_host"] = "<DisallowedHost>"

            uczelnia = getattr(request, "_uczelnia", None)
            if uczelnia is not None:
                data["uczelnia_skrot"] = getattr(uczelnia, "skrot", None)
                data["uczelnia_pk"] = uczelnia.pk

        return data

    def get_payload_data(self, request, exc):
        payload_data = dict()

        if not request.user.is_anonymous:
            # Adding info about the user affected by this event (optional)
            # The 'id' field is required, anything else is optional
            payload_data = {
                "person": {
                    "id": request.user.id,
                    "username": request.user.username,
                    "email": request.user.email,
                },
                # Login także w `custom`, by był widoczny wprost na evencie
                # (sekcja `person` nie zawsze jest pokazywana na liście itemów).
                "custom": {
                    "login": request.user.username,
                    "zalogowany": True,
                },
            }
        else:
            # Anonim nie ma `person` (brak id), więc oznaczamy go w `custom`.
            payload_data = {
                "custom": {
                    "login": "<użytkownik anonimowy / niezalogowany>",
                    "zalogowany": False,
                },
            }

        return payload_data


class NotificationsMiddleware(MiddlewareMixin):
    """Marks `messages_extends` persistent messages as read when the user
    visits a URL that the message references in its body. Lives here (and not
    in `channels_broadcast`) because it integrates `messages_extends`, not
    Channels — they share only the historical `notifications` app name.
    """

    def process_request(self, request):
        from messages_extends.models import Message

        from bpp.speculation_rules import czy_prefetch

        # Pobranie z wyprzedzeniem (najechanie kursorem na link) to jeszcze
        # nie wejście na stronę — nie oznaczamy powiadomień jako przeczytane.
        if czy_prefetch(request):
            return

        try:
            user_id = request.user.pk
        except AttributeError:
            return

        if user_id is None:
            return

        nieprzeczytane = Message.objects.filter(user_id=user_id, read=False)

        # Dopasowanie treści jest przez ``icontains``, co PostgreSQL realizuje
        # jako ``UPPER(message) LIKE UPPER('%...%')`` — pełny skan tabeli z
        # wywołaniem funkcji na każdym wierszu, w dodatku jako ZAPIS (locki +
        # WAL). Zdecydowana większość zalogowanych userów nie ma żadnej
        # trwałej wiadomości, więc najpierw odsiewamy ich tanim EXISTS-em po
        # zaindeksowanym ``user_id``. Wynik jest identyczny — UPDATE bez
        # pasujących wierszy i tak nie zmieniłby niczego.
        if not nieprzeczytane.exists():
            return

        url = request.get_full_path()
        nieprzeczytane.filter(message__icontains=url).update(read=True)


class RekordUsunietyMiddleware:
    """Render :class:`bpp.rekord_usuniety.RekordUsuniety` as HTTP 410 Gone.

    Sits below ``CustomRollbarNotifierMiddleware`` in ``MIDDLEWARE``, so its
    ``process_exception`` runs first and the expected "record is in the
    trash" signal never reaches Rollbar as an error. The page carries no
    record data and ``noindex``; ``cache_publiczny`` stores only 200s, so a
    410 is never cached under the shared public key.
    """

    TEMPLATE_NAME = "rekord_usuniety.html"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        from django.shortcuts import render

        from bpp.rekord_usuniety import RekordUsuniety

        if not isinstance(exception, RekordUsuniety):
            return None
        response = render(
            request,
            self.TEMPLATE_NAME,
            {"komunikat": exception.komunikat},
            status=410,
        )
        response["X-Robots-Tag"] = "noindex"
        return response


class UzytkownikMonitoringuMiddleware:
    """Zalogowany użytkownik trafia do zgłoszeń błędów w GlitchTipie
    (id i login — ``bpp.zglaszanie_bledow.ustaw_uzytkownika``)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from bpp.zglaszanie_bledow import ustaw_uzytkownika

        ustaw_uzytkownika(getattr(request, "user", None))
        return self.get_response(request)


class UzytkownikHistoriiMiddleware:
    """Zalogowany użytkownik jest autorem wpisów historii (``LogEntry``,
    reversion) dla rekordów, które widoki tworzą poza formularzami admina
    (importy, „Toż", tworzenie autorów z PBN itd.) — patrz
    ``bpp.wersjonowanie.jako_uzytkownik``. Bez zalogowanego użytkownika
    historia trafi do konta systemowego.

    Ustawia też źródło zmiany rewizji (``zrodlo_zmian``, FD#587): moduł
    redagowania, API albo strona."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from bpp.wersjonowanie import jako_uzytkownik
        from bpp.zrodlo_zmian import zrodlo_zmian

        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            user = None
        # FD#587: źródło zmiany dla rewizji zapisanych w tym żądaniu.
        with zrodlo_zmian(self._zrodlo(request)), jako_uzytkownik(user):
            return self.get_response(request)

    @staticmethod
    def _zrodlo(request):
        from django.urls import NoReverseMatch, reverse

        from bpp.zrodlo_zmian import ZRODLO_ADMIN, ZRODLO_API, ZRODLO_STRONA

        try:
            admin_prefix = reverse("admin:index")
        except NoReverseMatch:
            admin_prefix = None  # urlconf bez admina (np. strony błędów w testach)
        if admin_prefix and request.path.startswith(admin_prefix):
            return ZRODLO_ADMIN
        if request.path.startswith("/api/"):
            return ZRODLO_API
        return ZRODLO_STRONA


class PodgladJakoGoscMiddleware:
    """Konfigurator wyglądu: podgląd strony tak, jak widzi ją niezalogowany
    odwiedzający (bez przycisków obsługi, „Otwórz do edycji” itd.).

    Tylko dla obsługi i tylko w trybie podglądu (``?podglad_motywu&podglad_jako=gosc``):
    żądanie dostaje anonimowego użytkownika — wyłącznie zmniejsza
    uprawnienia. ``request.podglad_motywu`` zachowuje informację, że to
    podgląd (procesor kontekstu ``config`` wstawia wtedy miejsce na motyw).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        from bpp.konfigurator_dostep import moze_konfigurowac_wyglad

        if (
            "podglad_motywu" in request.GET
            and request.GET.get("podglad_jako") == "gosc"
            and moze_konfigurowac_wyglad(user)
            # Strona demo („Komunikaty i przyciski”) jest tylko dla obsługi —
            # jako anonim przekierowałaby na logowanie i podgląd by wisiał.
            and request.path != reverse("bpp:konfigurator_wygladu_demo")
        ):
            from django.contrib.auth.models import AnonymousUser

            request.podglad_motywu = True
            request.user = AnonymousUser()
        return self.get_response(request)
