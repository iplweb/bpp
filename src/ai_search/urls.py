from django.urls import path

from ai_search.views import ZapytanieAIView
from ai_search.views_czat import CzatView
from ai_search.views_ocena import OcenaView

app_name = "ai_search"

urlpatterns = [
    path("", ZapytanieAIView.as_view(), name="index"),
    path("czat/", CzatView.as_view(), name="czat"),
    path("czat/<uuid:pk>/", CzatView.as_view(), name="czat"),
    path("czat/<uuid:pk>/ocena/", OcenaView.as_view(), name="czat_ocena"),
]
