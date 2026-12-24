from django.urls import path
from django_altcha import AltchaChallengeView

from . import views
from .autocomplete import (
    PublicWydawcaAutocomplete,
    PublicWydawnictwoNadrzedneAutocomplete,
)
from .pdf_metadane import PdfMetadaneView, PdfStartView

urlpatterns = [
    path(
        "nowe_zgloszenie/",
        views.Zgloszenie_PublikacjiWizard.as_view(),
        name="nowe_zgloszenie",
    ),
    path(
        "edycja_zgloszenia/<uuid:kod_do_edycji>/",
        views.Zgloszenie_PublikacjiWizard.as_view(),
        name="edycja_zgloszenia",
    ),
    path("sukces/", views.Sukces.as_view()),
    # Dane z pliku PDF (GROBID) do kroku „Dane o publikacji”.
    path("pdf-metadane/", PdfMetadaneView.as_view(), name="pdf-metadane"),
    # Zgłoszenie zaczęte od pliku PDF (pierwszy ekran kreatora zalogowanego).
    path("pdf-start/", PdfStartView.as_view(), name="pdf-start"),
    # Endpoint wyzwania ALTCHA (self-host); montowany bezwarunkowo — przy
    # captcha OFF pole nie powstaje, więc nikt go nie woła (patrz spec C).
    path(
        "altcha-challenge/",
        AltchaChallengeView.as_view(),
        name="altcha-challenge",
    ),
    # Autocomplete
    path(
        "public-wydawca-autocomplete/",
        PublicWydawcaAutocomplete.as_view(),
        name="public-wydawca-autocomplete",
    ),
    path(
        "public-wydawnictwo-nadrzedne-autocomplete/",
        PublicWydawnictwoNadrzedneAutocomplete.as_view(),
        name="public-wydawnictwo-nadrzedne-autocomplete",
    ),
]
