"""Adresy map strony (dołączane tylko przy ``ENABLE_SITEMAPS``)."""

from django.urls import include, path

from django_bpp.mapy_strony import IndeksMapyView

urlpatterns = [
    path("sitemap.xml", IndeksMapyView.as_view(), name="sitemap_index"),
    path("", include("static_sitemaps.urls")),
]
