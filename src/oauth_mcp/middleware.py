from django.http import JsonResponse

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})

#: Jedyny fragment ``/api/v1/``, w którym token OAuth może zapisywać — i to
#: tylko z zakresem ``write`` (``api_v1.redakcja``). Uprawnienia redaktora,
#: przełącznik uczelni i zakres rekordów sprawdzają już widoki.
PREFIKS_ZAPISU = "/api/v1/redakcja/"
ZAKRES_ZAPISU = "write"


class ApiReadOnlyForBearerMiddleware:
    """Blokuje mutacje `/api/v1/` wykonane tokenem OAuth.

    Auth DRF biegnie w widoku (po middleware), więc tu wykrywamy bearer po
    nagłówku i sami weryfikujemy token, zamiast polegać na `request.auth`
    (jeszcze nieustawionym). To warstwa nieobchodzona przez per-view
    `permission_classes` (spec §5.4b / B-2).

    Wyjątek: ``/api/v1/redakcja/`` z tokenem o zakresie ``write`` (spec
    ``docs/deweloper/spec-redakcja-przez-api-i-mcp.md``). Cała reszta API
    zostaje tylko do odczytu także dla takiego tokenu.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/api/v1/") and request.method not in SAFE_METHODS:
            token = self._wazny_bearer(request)
            if token is not None:
                if not request.path.startswith(PREFIKS_ZAPISU):
                    return JsonResponse(
                        {"detail": "Zapis przez token MCP jest wyłączony (read-only)."},
                        status=403,
                    )
                if not token.allow_scopes([ZAKRES_ZAPISU]):
                    return JsonResponse(
                        {
                            "detail": "Token nie ma zgody na zapis (zakres "
                            "'write'). Połącz aplikację z BPP ponownie i na "
                            "ekranie zgody zezwól na zapis.",
                            "powod": "brak_zakresu_write",
                        },
                        status=403,
                    )
        return self.get_response(request)

    @staticmethod
    def _wazny_bearer(request):
        """Ważny token OAuth z nagłówka albo ``None``."""
        header = request.META.get("HTTP_AUTHORIZATION", "")
        if not header.lower().startswith("bearer "):
            return None
        raw = header.split(" ", 1)[1].strip()
        if not raw:
            return None
        from oauth2_provider.settings import oauth2_settings

        # Ten sam lookup co DRF i bramka MCP (``mcp_server.auth``): walidator
        # DOT szuka po indeksowanym ``token_checksum`` i obsługuje tryb
        # hashowania tokenów (COMPLIANT_BCP_RFC9700_TOKEN_STORAGE), w którym
        # kolumna ``token`` jest pusta.
        tok = oauth2_settings.OAUTH2_VALIDATOR_CLASS()._load_access_token(raw)
        return tok if tok and tok.is_valid() else None
