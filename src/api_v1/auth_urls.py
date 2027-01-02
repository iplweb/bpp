"""Logowanie przeglądarki DRF z takim samym drugim krokiem jak w BPP."""

from django.contrib.auth.views import LogoutView
from django.urls import path

from django_bpp.views import HTMXAwareLoginView

app_name = "rest_framework"

urlpatterns = [
    path(
        "login/",
        HTMXAwareLoginView.as_view(template_name="rest_framework/login.html"),
        name="login",
    ),
    path("logout/", LogoutView.as_view(), name="logout"),
]
