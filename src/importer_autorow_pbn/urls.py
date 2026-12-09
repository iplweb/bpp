from django.urls import path

from bpp.permissions import wymagaj_indeksu_autorow_dla_urlpatterns

from .views import (
    CacheRebuildProgressView,
    CacheRebuildStatusView,
    CacheRebuildView,
    ImporterAutorowPBNView,
    StartCacheRebuildView,
    create_all_unmatched_scientists,
    ignore_scientist,
    link_all_scientists,
    link_scientist,
)

app_name = "importer_autorow_pbn"

# Cały importer (lista, powiązywanie, tworzenie autorów, ignorowanie,
# przebudowa cache) zmienia indeks autorów — tylko dla grup „wprowadzanie
# danych” / „indeks autorów” i superużytkownika.
urlpatterns = wymagaj_indeksu_autorow_dla_urlpatterns(
    [
        path("", ImporterAutorowPBNView.as_view(), name="main"),
        path("ignore/<str:scientist_id>/", ignore_scientist, name="ignore_scientist"),
        path("link/<str:scientist_id>/", link_scientist, name="link_scientist"),
        path("link-all/", link_all_scientists, name="link_all_scientists"),
        path(
            "create-all-unmatched/",
            create_all_unmatched_scientists,
            name="create_all_unmatched",
        ),
        # Cache rebuild URLs
        path("rebuild/", CacheRebuildView.as_view(), name="rebuild"),
        path("rebuild/start/", StartCacheRebuildView.as_view(), name="rebuild_start"),
        path(
            "rebuild/status/<uuid:pk>/",
            CacheRebuildStatusView.as_view(),
            name="rebuild_status",
        ),
        path(
            "rebuild/progress/<uuid:pk>/",
            CacheRebuildProgressView.as_view(),
            name="rebuild_progress",
        ),
    ]
)
