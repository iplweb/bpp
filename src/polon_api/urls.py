from django.urls import path

from . import views

app_name = "polon_api"

urlpatterns = [
    path("", views.glowna, name="glowna"),
    path("polaczenie/", views.polaczenie, name="polaczenie"),
    path("postep/", views.postep, name="postep"),
    path("zaloguj/", views.zaloguj, name="zaloguj"),
    path("instytucja/", views.instytucja, name="instytucja"),
    path(
        "przepnij-instytucje/",
        views.przepnij_instytucje,
        name="przepnij_instytucje",
    ),
    path("pobierz/", views.pobierz, name="pobierz"),
    path("anuluj/", views.anuluj, name="anuluj"),
    path("wyloguj/", views.wyloguj, name="wyloguj"),
    path("import-dyscyplin/", views.import_dyscyplin, name="import_dyscyplin"),
    path(
        "import-nieobecnosci/",
        views.import_nieobecnosci,
        name="import_nieobecnosci",
    ),
    path("import-autorow/", views.import_autorow, name="import_autorow"),
    path("struktura/", views.struktura, name="struktura"),
    path("struktura/podglad/", views.struktura_podglad, name="struktura_podglad"),
    path("struktura/zapisz/", views.struktura_zapisz, name="struktura_zapisz"),
    path(
        "import-autorow/<uuid:pk>/wyniki/",
        views.wyniki_importu_autorow,
        name="import_autorow_wyniki",
    ),
    path(
        "import-autorow/<uuid:pk>/wyniki.xlsx",
        views.wyniki_importu_autorow_xlsx,
        name="import_autorow_wyniki_xlsx",
    ),
    path(
        "import-autorow/<uuid:pk>/zapisz/",
        views.zastosuj_import_autorow,
        name="import_autorow_zastosuj",
    ),
    path(
        "import-autorow/<uuid:pk>/cofnij/",
        views.cofnij_import_autorow,
        name="import_autorow_cofnij",
    ),
]
