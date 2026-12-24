from crispy_forms.helper import FormHelper
from crispy_forms.layout import ButtonHolder, Submit
from crispy_forms_foundation.layout import Column, Fieldset, Layout, Row
from django import forms
from django.utils.translation import gettext_lazy

from bpp.util import formdefaults_html_after, formdefaults_html_before
from import_list_if.models import ImportListIf


class NowyImportForm(forms.ModelForm):
    class Meta:
        model = ImportListIf
        fields = ["plik_xls", "rok"]

    def __init__(self, *args, **kwargs):
        self.helper = FormHelper()
        self.helper.form_class = "custom"
        self.helper.form_action = "."
        self.helper.layout = Layout(
            Fieldset(
                gettext_lazy("Wybierz parametry"),
                formdefaults_html_before(self),
                Row(
                    Column("plik_xls", css_class="large-12 small-12"),
                    Column("rok", css_class="large-12 small-12"),
                ),
                formdefaults_html_after(self),
            ),
            ButtonHolder(
                Submit(
                    "submit",
                    gettext_lazy("Utwórz import"),
                    css_id="id_submit",
                    css_class="submit button",
                ),
            ),
        )

        super().__init__(*args, **kwargs)
