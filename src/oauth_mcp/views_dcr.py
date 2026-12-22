import json
import re

from django.core.cache import cache
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from oauth2_provider.generators import generate_client_id
from oauth2_provider.models import get_application_model

from django_bpp.client_ip import get_client_ip
from oauth_mcp.tasks import DCR_CLIENT_ID_PREFIX

# Allowlista wzorców redirect_uri (spec §5.6): callbacki Claude, ChatGPT
# i lokalne. Dla Claude i ChatGPT — tylko ich callbacki konektorów, nie cała
# domena: dowolna ścieżka na claude.ai/claude.com pozwoliłaby zarejestrować
# klienta z redirect_uri na stronie przekierowującej dalej (kod autoryzacji
# trafiłby do napastnika). Rejestracje sprzed zawężenia zachowują swoje
# redirect_uris — allowlista działa tylko przy nowej rejestracji.
_ALLOWED_REDIRECT_PATTERNS = [
    re.compile(r"^https://claude\.ai/api/mcp/auth_callback\Z"),
    re.compile(r"^https://claude\.com/api/mcp/auth_callback\Z"),
    re.compile(r"^https://chatgpt\.com/connector_platform_oauth_redirect\Z"),
    re.compile(r"^http://localhost(:\d+)?/[^\s]*\Z"),
    re.compile(r"^http://127\.0\.0\.1(:\d+)?/[^\s]*\Z"),
]


#: Limity metadanych klienta z DCR (RFC 7591): rejestracja jest otwarta, więc
#: ograniczamy rozmiar tego, co trafia do bazy i na ekran zgody.
MAX_REDIRECT_URIS = 5
MAX_REDIRECT_URI_LENGTH = 512


def dozwolony_redirect_uri(uri: str) -> bool:
    return any(p.match(uri) for p in _ALLOWED_REDIRECT_PATTERNS)


@method_decorator(csrf_exempt, name="dispatch")
class DynamicClientRegistrationView(View):
    """RFC 7591 — rejestracja publicznego klienta MCP (public + PKCE).

    Otwarta rejestracja z twardymi limitami (spec §5.6/§8/W7): allowlista
    redirect_uri, bez auto-approve dla nieznanych wzorców. Rate-limit ręczny
    przez cache (to nie DRF view, więc bez throttlingu DRF).
    """

    def post(self, request):
        # Realne IP klienta (proxy-aware), NIE REMOTE_ADDR = IP nginxa — inaczej
        # wszyscy klienci za brzegiem dzielą jeden limit 20/h (globalny DoS
        # rejestracji, uwaga reviewera #7). get_client_ip czyta ostatni wpis XFF
        # doklejony przez nginx (niefalsyfikowalny), z fallbackiem na REMOTE_ADDR.
        ip = get_client_ip(request) or "?"
        key = f"dcr-rate:{ip}"
        # Atomowy licznik: `add` inicjuje tylko gdy klucz jeszcze nie
        # istnieje (no-op w przeciwnym razie), `incr` jest atomowy na
        # poziomie backendu cache — usuwa TOCTOU między get+set.
        cache.add(key, 0, timeout=3600)  # okno 1h
        try:
            licznik = cache.incr(key)
        except ValueError:
            # DummyCache (default CACHES w dev/test, zob. settings/local.py)
            # nic nie przechowuje — `add` jest tam no-opem, więc `incr`
            # zawsze zgłasza brak klucza. Traktujemy to jak pierwsze
            # wystąpienie: rate-limit staje się no-op pod DummyCache
            # (tak samo jak w poprzedniej implementacji get()+set()),
            # ale endpoint nie wybucha 500 pod jedynym cache'em, jaki
            # ten projekt realnie ma domyślnie skonfigurowany.
            licznik = 1
        if licznik > 20:  # 20 rejestracji / okno
            return JsonResponse({"error": "rate_limited"}, status=429)

        try:
            payload = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"error": "invalid_client_metadata"}, status=400)

        if not isinstance(payload, dict):
            return JsonResponse({"error": "invalid_client_metadata"}, status=400)

        redirect_uris = payload.get("redirect_uris") or []
        if (
            not isinstance(redirect_uris, list)
            or not redirect_uris
            or len(redirect_uris) > MAX_REDIRECT_URIS
            or not all(isinstance(u, str) for u in redirect_uris)
            or not all(len(u) <= MAX_REDIRECT_URI_LENGTH for u in redirect_uris)
            or not all(dozwolony_redirect_uri(u) for u in redirect_uris)
        ):
            return JsonResponse({"error": "invalid_redirect_uri"}, status=400)

        client_name = payload.get("client_name")
        if not isinstance(client_name, str) or not client_name:
            client_name = "mcp-client"

        Application = get_application_model()
        app = Application.objects.create(
            # Znacznik pochodzenia (#656): retencja osieroconych rejestracji
            # musi odróżnić klienta z DCR od integracji założonej ręcznie w
            # adminie — tej drugiej nie wolno skasować. Prefiks jest
            # rozstrzygalny, a nie probabilistyczny: ClientIdGenerator z DOT
            # losuje z UNICODE_ASCII_CHARACTER_SET (same alfanumeryki, bez
            # myślnika), więc `dcr-` nie może powstać przypadkiem. Znacznik nie
            # idzie w `client_name`, bo tamto pole steruje klient i widzi je
            # ekran zgody.
            client_id=DCR_CLIENT_ID_PREFIX + generate_client_id(),
            name=client_name[:255],
            client_type=Application.CLIENT_PUBLIC,
            authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
            redirect_uris=" ".join(redirect_uris),
        )
        return JsonResponse(
            {
                "client_id": app.client_id,
                "redirect_uris": redirect_uris,
                "token_endpoint_auth_method": "none",
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
            },
            status=201,
        )
