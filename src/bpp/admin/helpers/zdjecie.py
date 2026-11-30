"""Zdjęcie autora z wyborem kadru w formularzach modułu redagowania."""

from django import forms

from bpp.util.kadrowanie import ZdjecieZKadremInput


class ZdjecieAutoraAdminInput(ZdjecieZKadremInput):
    """``ZdjecieZKadremInput`` z podglądem i kadrowaniem zapisanego zdjęcia."""

    template_name = "admin/widgets/zdjecie_autora.html"

    class Media:
        css = {"all": ["bpp/css/admin-zdjecie-autora.css"]}
        js = [forms.Script("bpp/js/admin-zdjecie-autora.js", type="module")]
