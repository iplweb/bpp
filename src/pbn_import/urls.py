"""URL configuration for PBN import"""

from django.urls import path

from . import views

app_name = "pbn_import"

urlpatterns = [
    # Main dashboard
    path("", views.ImportDashboardView.as_view(), name="dashboard"),
    # Import control
    path("start/", views.StartImportView.as_view(), name="start"),
    path(
        "obca-jednostka/",
        views.UtworzObcaJednostkeView.as_view(),
        name="utworz_obca_jednostke",
    ),
    path(
        "session/<int:pk>/",
        views.ImportSessionDetailView.as_view(),
        name="session_detail",
    ),
    path("session/<int:pk>/cancel/", views.CancelImportView.as_view(), name="cancel"),
    # HTMX endpoints
    path(
        "session/<int:pk>/progress/",
        views.ImportProgressView.as_view(),
        name="progress",
    ),
    path("session/<int:pk>/logs/", views.ImportLogStreamView.as_view(), name="logs"),
    path(
        "session/<int:pk>/all-logs/",
        views.ImportAllLogsView.as_view(),
        name="all_logs",
    ),
    path(
        "session/<int:pk>/error-logs/",
        views.ImportErrorLogsView.as_view(),
        name="error_logs",
    ),
    path(
        "session/<int:pk>/log.txt/",
        views.ImportLogDownloadView.as_view(),
        name="log_download",
    ),
    path(
        "session/<int:pk>/inconsistencies/",
        views.ImportInconsistenciesView.as_view(),
        name="inconsistencies",
    ),
    path(
        "sessions/active/", views.ActiveSessionsView.as_view(), name="active_sessions"
    ),
    # Configuration presets
    path("presets/", views.ImportPresetsView.as_view(), name="presets"),
]
