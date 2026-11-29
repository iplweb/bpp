"""Edycja biogramu autora w edytorze wizualnym (TinyMCE).

Biogram może być zapisany jako Markdown albo HTML; edytor pracuje na HTML-u.
Formularz pokazuje biogram po wyrenderowaniu, a zapisuje go jako HTML dopiero
wtedy, gdy treść faktycznie się zmieniła — samo otwarcie i zapisanie rekordu
nie zamienia Markdownu autora na HTML.
"""

import re

from django import forms
from tinymce.widgets import AdminTinyMCE

from bpp.util.biogram import FORMAT_HTML, renderuj_biogram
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
}


def _do_porownania(html):
    """Postać HTML niewrażliwa na sposób zapisu (encje, ``<br />``, wcięcia)."""
    html = safe_biogram_html(html).replace("\xa0", " ")
    html = re.sub(r"<(/?)b>", r"<\1strong>", html)
    html = re.sub(r"<(/?)i>", r"<\1em>", html)
    html = re.sub(r"\s+", " ", html)
    return re.sub(r"\s*(</?[a-z][^>]*>)\s*", r"\1", html).strip()


class BiogramField(forms.CharField):
    def __init__(self, **kwargs):
        kwargs.setdefault(
            "widget", AdminTinyMCE(mce_attrs=dict(KONFIGURACJA_EDYTORA_BIOGRAMU))
        )
        super().__init__(**kwargs)

    def has_changed(self, initial, data):
        return _do_porownania(initial or "") != _do_porownania(data or "")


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
