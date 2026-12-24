from django.urls import path

from dwuskladnikowe import views

app_name = "dwuskladnikowe"

urlpatterns = [
    path("", views.panel, name="panel"),
    path("potwierdz/", views.potwierdz, name="potwierdz"),
    path("aplikacja/", views.aplikacja, name="aplikacja"),
    path("aplikacja/usun/", views.aplikacja_usun, name="aplikacja_usun"),
    path("klucz/", views.klucz_dodaj, name="klucz_dodaj"),
    path("klucz/<int:pk>/usun/", views.klucz_usun, name="klucz_usun"),
    path("kody/", views.kody, name="kody"),
    path("kody/nowe/", views.kody_nowe, name="kody_nowe"),
]
