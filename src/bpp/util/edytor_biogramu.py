"""Edycja biogramu autora w edytorze wizualnym (TinyMCE).

Wspólne dla modułu redagowania i strony „Mój profil”. Biogram jest HTML-em.
Wyjątek: dawne biogramy w Markdownie przywrócone z historii zmian albo
z kosza — formularz pokazuje je po wyrenderowaniu i zapisuje jako HTML, gdy
treść faktycznie się zmieniła.
"""

import re

from django import forms
from django.utils.html import format_html, format_html_join
from tinymce.widgets import AdminTinyMCE, TinyMCE

from bpp.util.biogram import (
    FORMAT_HTML,
    PODPOWIEDZI_TYTULU_BIOGRAMU,
    renderuj_biogram,
)
from bpp.util.text import safe_biogram_html

#: Pasek narzędzi daje tylko to, co przepuszcza ``safe_biogram_html`` —
#: formatowanie usuwane przy wyświetlaniu nie może być w edytorze dostępne.
KONFIGURACJA_EDYTORA_BIOGRAMU = {
    "height": "420px",
    # Formularz autora bywa szerszy od okna (tabele powiązań) — edytor nie może
    # się do niego rozciągać.
    "width": "min(100%, 900px)",
    "language": "pl",
    "menubar": False,
    "plugins": "autolink lists link charmap searchreplace code table "
    "fullscreen wordcount",
    "toolbar": "undo redo | blocks | bold italic underline strikethrough | "
    "bullist numlist blockquote | link table charmap | subscript superscript | "
    "removeformat | searchreplace code fullscreen",
    "block_formats": "Akapit=p; Nagłówek 2=h2; Nagłówek 3=h3; Nagłówek 4=h4",
    # TinyMCE domyślnie zapisuje podkreślenie jako <span style>, a oczyszczanie
    # biogramu usuwa ``style``.
    "formats": {
        "underline": {"inline": "u", "remove": "all"},
        "strikethrough": {"inline": "strike", "remove": "all"},
    },
    "valid_elements": "p,br,hr,strong/b,em/i,u,strike/s/del,sub,sup,"
    "a[href|title],ul,ol,li,blockquote,h2/h1,h3,h4,h5,h6,code,pre,"
    "table,thead,tbody,tr,td,th,dl,dt,dd",
    "link_target_list": False,
    "table_advtab": False,
    "table_cell_advtab": False,
    "table_row_advtab": False,
    "table_toolbar": "tabledelete | tableinsertrowbefore tableinsertrowafter "
    "tabledeleterow | tableinsertcolbefore tableinsertcolafter tabledeletecol",
    "object_resizing": False,
    # Bez przerabiania adresów na względne — biogram jest pokazywany pod
    # innym adresem niż formularz.
    "convert_urls": False,
    "entity_encoding": "raw",
    # Edytor pokazuje akapity tak jak strona autora: wyjustowane (FD 659).
    "content_style": "p, li, blockquote, dd { text-align: justify; }",
}

#: Podpowiedź pod edytorem. Skróty to wbudowane wzorce tekstowe TinyMCE
#: (``text_patterns``): działają przy pisaniu, nie przy wklejaniu.
PODPOWIEDZ_EDYTORA_BIOGRAMU = (
    "Formatowanie: przyciski na pasku albo skróty jak w Markdownie, wpisywane "
    "w edytorze — **tekst** pogrubia, *tekst* pochyla, ## i spacja na początku "
    "wiersza robi nagłówek, ### i spacja mniejszy nagłówek, - i spacja listę. "
    "Na stronie autora tekst biogramu jest wyjustowany."
)


def _do_porownania(html):
    """Postać HTML niewrażliwa na sposób zapisu (encje, ``<br />``, wcięcia)."""
    html = safe_biogram_html(html).replace("\xa0", " ")
    html = re.sub(r"<(/?)b>", r"<\1strong>", html)
    html = re.sub(r"<(/?)i>", r"<\1em>", html)
    html = re.sub(r"\s+", " ", html)
    return re.sub(r"\s*(</?[a-z][^>]*>)\s*", r"\1", html).strip()


#: Funkcja JS strony „Mój profil” (bpp/profil_edycja.html) wołana przez edytor.
FUNKCJA_PO_UTWORZENIU = "bppEdytorBiogramu"


class BiogramField(forms.CharField):
    """Pole biogramu na stronie publicznej."""

    def __init__(self, **kwargs):
        kwargs.setdefault("label", "Biogram")
        kwargs.setdefault("required", False)
        kwargs.setdefault("help_text", PODPOWIEDZ_EDYTORA_BIOGRAMU)
        kwargs.setdefault("widget", self.utworz_widget())
        super().__init__(**kwargs)

    def utworz_widget(self):
        return TinyMCE(
            mce_attrs={**KONFIGURACJA_EDYTORA_BIOGRAMU, "setup": FUNKCJA_PO_UTWORZENIU}
        )

    def has_changed(self, initial, data):
        return _do_porownania(initial or "") != _do_porownania(data or "")


class BiogramAdminField(BiogramField):
    """Pole biogramu w module redagowania."""

    def utworz_widget(self):
        return AdminTinyMCE(mce_attrs=dict(KONFIGURACJA_EDYTORA_BIOGRAMU))


class BiogramFormMixin:
    """Dla ``ModelForm`` autora z polem ``biogram`` (bez ``biogram_format``)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Bez prawa zmiany admin nie umieszcza pola w formularzu.
        if "biogram" in self.fields and self.instance.pk:
            self.initial["biogram"] = renderuj_biogram(
                self.instance.biogram, self.instance.biogram_format
            )

    def clean_biogram(self):
        if "biogram" not in self.changed_data:
            return self.instance.biogram
        return safe_biogram_html(self.cleaned_data["biogram"]).strip()

    def _post_clean(self):
        super()._post_clean()
        if "biogram" in self.cleaned_data and "biogram" in self.changed_data:
            self.instance.biogram_format = FORMAT_HTML


class TytulBiogramuInput(forms.TextInput):
    """Tytuł sekcji biogramu: pole tekstowe z listą gotowych nagłówków.

    Przeglądarka podpowiada nagłówki z ``<datalist>``, ale można wpisać
    dowolny własny (FD#664).
    """

    def __init__(self, attrs=None, podpowiedzi=PODPOWIEDZI_TYTULU_BIOGRAMU):
        super().__init__(attrs)
        self.podpowiedzi = podpowiedzi

    def render(self, name, value, attrs=None, renderer=None):
        attrs = dict(attrs or {})
        id_listy = f"{attrs.get('id') or 'id_' + name}_podpowiedzi"
        attrs["list"] = id_listy
        pole = super().render(name, value, attrs, renderer)
        opcje = format_html_join(
            "", '<option value="{}"></option>', ((p,) for p in self.podpowiedzi)
        )
        return pole + format_html('<datalist id="{}">{}</datalist>', id_listy, opcje)
