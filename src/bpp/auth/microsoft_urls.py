"""Trasy logowania Microsoft — zamiennik ``microsoft_auth.urls``.

Te same ścieżki i nazwy co w bibliotece, ale widoki z
``bpp.auth.microsoft_views``: ``state`` jest związany z przeglądarką ciasteczkiem
z losowym ``nonce``.
"""

from django.urls import path
from microsoft_auth.conf import config

from bpp.auth import microsoft_views

app_name = "microsoft_auth"

urlpatterns = []

if config.MICROSOFT_AUTH_LOGIN_ENABLED:
    urlpatterns = [
        path(
            "auth-callback/",
            microsoft_views.AuthenticateCallbackView.as_view(),
            name="auth-callback",
        ),
        path(
            "from-auth-redirect/",
            microsoft_views.AuthenticateCallbackRedirect.as_view(),
            name="from-auth-redirect",
        ),
        path(
            "to-auth-redirect/",
            microsoft_views.to_ms_redirect,
            name="to-auth-redirect",
        ),
    ]
