from django.urls import path

from . import views

app_name = "import_polon"

urlpatterns = [
    path("dane/", views.PokazImporty.as_view(), name="index"),
    path("dane/nowy/", views.UtworzImportPlikuPolon.as_view(), name="utworz-import"),
    path(
        "dane/<uuid:pk>/regen/",
        views.RestartImportView.as_view(),
        name="importplikupolon-restart",
    ),
    path(
        "dane/<uuid:pk>/zapisz-do-bazy/",
        views.ZapiszDoBazyImportView.as_view(),
        name="importplikupolon-zapisz-do-bazy",
    ),
    path(
        "dane/<uuid:pk>/results/",
        views.ImportPolonResultsView.as_view(),
        name="importplikupolon-results",
    ),
    path(
        "dane/<uuid:pk>/cofnij/",
        views.cofnij_import_polon,
        name="importplikupolon-cofnij",
    ),
    path(
        "dane/<uuid:pk>/zapisz-zaznaczone/",
        views.ZapiszWybraneView.as_view(),
        name="importplikupolon-zapisz-zaznaczone",
    ),
    path(
        "dane/<uuid:pk>/osoby-spoza-polon/",
        views.OsobySpozaPolonView.as_view(),
        name="importplikupolon-osoby-spoza",
    ),
    path(
        "dane/zapis/<uuid:pk>/cofnij/",
        views.cofnij_zapis_wybranych,
        name="zapis-cofnij",
    ),
    path("absencje/", views.PokazImportyAbsencji.as_view(), name="index-absencji"),
    path(
        "absencje/nowy/",
        views.UtworzImportPlikuAbsencji.as_view(),
        name="utworz-import-absencji",
    ),
    path(
        "absencje/<uuid:pk>/regen/",
        views.RestartImportAbsencjiView.as_view(),
        name="importplikuabsencji-restart",
    ),
    path(
        "absencje/<uuid:pk>/zapisz-do-bazy/",
        views.ZapiszDoBazyImportAbsencjiView.as_view(),
        name="importplikuabsencji-zapisz-do-bazy",
    ),
    path(
        "absencje/<uuid:pk>/results/",
        views.ImportAbsencjiResultsView.as_view(),
        name="importplikuabsencji-results",
    ),
    path(
        "absencje/<uuid:pk>/cofnij/",
        views.cofnij_import_absencji,
        name="importplikuabsencji-cofnij",
    ),
]
