import logging

from django.http import HttpResponseRedirect, JsonResponse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

logger = logging.getLogger(__name__)


def _safe_next(request, next_url):
    """Zwróć ``next_url`` tylko gdy wskazuje na TEN host (albo jest względny).

    Podpisanie stanu (``dumps(..., salt="microsoft_auth")``) dowodzi jedynie,
    że to BPP podpisało wartość — NIE że cel przekierowania jest bezpieczny.
    Bez tej walidacji ``?next=https://evil.example/`` przechodzi przez podpis,
    a callback biblioteki ``microsoft_auth`` przekierowuje tam po zalogowaniu
    (open redirect / phishing z zaufanej domeny — uwaga reviewera #2).
    """
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return None


class MicrosoftAuthRedirectView(View):
    """
    View that generates Microsoft authentication redirect URL.

    This view replaces the direct usage of microsoft_auth context processor
    to avoid making network requests on every page load. It generates the
    Microsoft OAuth2 authorization URL only when actually needed.
    """

    def get(self, request):
        """
        Generate Microsoft auth URL and return as JSON or redirect.

        Query parameters:
        - format: 'json' to return URL as JSON, otherwise redirect directly
        - next: URL to redirect to after successful authentication
        """
        try:
            # Import here to avoid import errors if microsoft_auth is not installed
            from microsoft_auth.conf import config

            from bpp.auth.microsoft_views import (
                MicrosoftClient,
                podpisany_state,
                ustaw_ciasteczko_nonce,
            )

            if not config.MICROSOFT_AUTH_LOGIN_ENABLED:
                return JsonResponse(
                    {"error": "Microsoft authentication is not enabled"}, status=400
                )

            # Podpisany state niesie token, nonce i opcjonalnie next.
            # `next` jest walidowane pod kątem hosta ZANIM trafi do podpisanego
            # stanu — inaczej podpis „uwiarygodnia" obcy cel (uwaga #2).
            # Nonce trafia też do ciasteczka: callback sprawdza, że odpowiedź
            # Microsoftu wraca do tej samej przeglądarki.
            next_url = _safe_next(request, request.GET.get("next"))
            signed_state, nonce = podpisany_state(request, next_url)

            # Create Microsoft client and get authorization URL
            microsoft = MicrosoftClient(state=signed_state, request=request)
            auth_url = microsoft.authorization_url()[0]

            # Return format based on request
            if request.GET.get("format") == "json":
                response = JsonResponse({"auth_url": auth_url, "success": True})
            else:
                # Direct redirect to Microsoft
                response = HttpResponseRedirect(auth_url)
            return ustaw_ciasteczko_nonce(response, nonce)

        except ImportError:
            logger.error("microsoft_auth package is not installed")
            return JsonResponse(
                {"error": "Microsoft authentication is not configured"}, status=500
            )
        except Exception as e:
            logger.error(f"Error generating Microsoft auth URL: {str(e)}")
            return JsonResponse(
                {"error": "Failed to generate authentication URL"}, status=500
            )
