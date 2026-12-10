"""Oryginał zdjęcia autora — tylko dla autora i osób edytujących go w adminie."""

from django.contrib.admin.sites import site
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from django_sendfile import sendfile

from bpp.models import Autor, ProfilAutora
from bpp.models.oryginal_zdjecia import OryginalZdjeciaAutora
from bpp.permissions import potwierdzony_autor_id


def _moze_edytowac_w_adminie(request, autor):
    """Te same uprawnienia i zakres uczelni co formularze modułu redagowania."""
    if not request.user.is_staff:
        return False
    for model in (Autor, ProfilAutora):
        model_admin = site.get_model_admin(model)
        obiekt = model_admin.get_queryset(request).filter(pk=autor.pk).first()
        if obiekt is not None and model_admin.has_change_permission(request, obiekt):
            return True
    return False


@login_required
@never_cache
def oryginal_zdjecia_autora(request, pk):
    """Plik do edytora kadru: oryginał, a bez niego — zapisane zdjęcie."""
    autor = get_object_or_404(Autor, pk=pk)
    jest_autorem = potwierdzony_autor_id(request.user, request) == autor.pk
    if not jest_autorem and not _moze_edytowac_w_adminie(request, autor):
        raise Http404
    oryginal = OryginalZdjeciaAutora.objects.dla_autora(autor)
    plik = oryginal.plik if oryginal else autor.zdjecie
    if not plik:
        raise Http404
    return sendfile(request, plik.path, mimetype="image/webp")
