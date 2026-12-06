from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.http import Http404, HttpResponseRedirect
from django.urls import path

User = get_user_model()


class BppAdminSite(admin.AdminSite):
    site_title = "Moduł redagowania BPP"
    site_header = "Moduł redagowania"
    index_title = "Panel Sterowania"

    def index(self, request, extra_context=None):
        """
        Override index to add dashboard statistics to context
        """
        from bpp.models import Autor, Jednostka, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte

        extra_context = extra_context or {}
        extra_context["stats"] = {
            "total_publications": Wydawnictwo_Ciagle.objects.count()
            + Wydawnictwo_Zwarte.objects.count(),
            "total_authors": Autor.objects.count(),
            "total_units": Jednostka.objects.count(),
            "total_users": User.objects.filter(is_active=True).count(),
        }

        return super().index(request, extra_context=extra_context)

    def get_urls(self):
        # „Pokaż na stronie” (``view_on_site``) przekierowuje na ścieżkę
        # względną na bieżącym hoście. Widok Django dokleja domenę z tabeli
        # Sites — na serwerze testowym z kopią bazy produkcyjnej prowadziło
        # to na produkcję. Nasza trasa stoi przed trasą Django o tej nazwie.
        return [
            path(
                "r/<int:content_type_id>/<path:object_id>/",
                self.admin_view(pokaz_na_stronie),
                name="view_on_site",
            ),
            *super().get_urls(),
        ]


def pokaz_na_stronie(request, content_type_id, object_id):
    """Przekierowanie na ``get_absolute_url()`` obiektu, bez domeny."""
    try:
        content_type = ContentType.objects.get_for_id(content_type_id)
        model = content_type.model_class()
        if model is None or not hasattr(model, "get_absolute_url"):
            raise Http404("Ten obiekt nie ma strony publicznej.")
        obj = content_type.get_object_for_this_type(pk=object_id)
    except (ObjectDoesNotExist, ValueError, ValidationError) as e:
        raise Http404("Nie znaleziono obiektu.") from e
    url = obj.get_absolute_url()
    if not url:
        raise Http404("Ten obiekt nie ma strony publicznej.")
    return HttpResponseRedirect(url)
