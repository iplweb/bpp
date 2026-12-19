from django.urls import path

from . import autocomplete, views

app_name = "osiagniecia_artystyczne"

urlpatterns = [
    path("zglos/", views.ZglosOsiagniecieView.as_view(), name="zglos"),
    path("zglos/<int:pk>/", views.ZglosOsiagniecieView.as_view(), name="edycja"),
    path("moje/", views.MojeZgloszeniaView.as_view(), name="moje"),
    path("<int:pk>/", views.SzczegolyView.as_view(), name="szczegoly"),
    path(
        "rodzaj-autocomplete/",
        autocomplete.RodzajAutocomplete.as_view(),
        name="rodzaj-autocomplete",
    ),
    path(
        "typ-autocomplete/",
        autocomplete.TypAutocomplete.as_view(),
        name="typ-autocomplete",
    ),
    path(
        "kraj-autocomplete/",
        autocomplete.KrajAutocomplete.as_view(),
        name="kraj-autocomplete",
    ),
]
