"""Pole modelu i formularza dla listy angielskich słów kluczowych.

W bazie to zwykły ``ArrayField`` — tu dochodzi dzielenie wklejonej listy także
po średniku oraz lookupy szukające w pojedynczych słowach.
"""

import re

from django import forms
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.forms import SimpleArrayField
from django.db.models import Lookup
from django.urls import reverse_lazy


class PoleSlowZPodpowiedziami(forms.TextInput):
    """Zwykłe pole tekstowe; w module redagowania skrypt podpowiada słowa użyte
    już w innych rekordach. Bez skryptu działa jak dotąd."""

    def __init__(self, attrs=None):
        super().__init__(
            {
                "class": "vTextField",
                "autocomplete": "off",
                "data-podpowiedzi-slow": reverse_lazy(
                    "bpp:slowa-kluczowe-eng-podpowiedzi"
                ),
                **(attrs or {}),
            }
        )

    class Media:
        js = ("bpp/js/admin-podpowiedzi-slow.js",)


class ListaSlowFormField(SimpleArrayField):
    """Lista słów w jednym polu tekstowym, rozdzielona średnikami albo
    przecinkami.

    Jeżeli w tekście jest średnik (albo nowy wiersz), dzielimy tylko po nim —
    przecinek należy wtedy do słowa (``2,4-D; glyphosate``). Bez średnika
    dzielimy po przecinkach.
    """

    widget = PoleSlowZPodpowiedziami

    def prepare_value(self, value):
        if not isinstance(value, list):
            return value
        slowa = [str(self.base_field.prepare_value(v)) for v in value]
        if any("," in s for s in slowa):
            # Końcowy średnik: inaczej jedyne słowo z przecinkiem rozpadłoby
            # się przy następnym zapisie formularza.
            return "; ".join(slowa) + ";"
        return ", ".join(slowa)

    def to_python(self, value):
        if isinstance(value, str):
            wzorzec = r"[;\r\n]" if re.search(r"[;\r\n]", value) else ","
            slowa = (s.strip() for s in re.split(wzorzec, value))
            # dict.fromkeys: bez powtórzeń, z zachowaniem kolejności
            value = list(dict.fromkeys(s for s in slowa if s))
        return super().to_python(value)


class ListaSlowField(ArrayField):
    """``ArrayField`` z formularzem :class:`ListaSlowFormField`.

    W migracjach występuje jako zwykły ``ArrayField`` — kolumna jest ta sama,
    więc podmiana klasy nie wymaga migracji.
    """

    def deconstruct(self):
        name, _path, args, kwargs = super().deconstruct()
        return name, "django.contrib.postgres.fields.ArrayField", args, kwargs

    def formfield(self, **kwargs):
        return super().formfield(
            **{
                "form_class": ListaSlowFormField,
                "help_text": f"{self.help_text}, rozdzielonych średnikami "
                "albo przecinkami",
                **kwargs,
            }
        )


class _ElementLookup(Lookup):
    """Prawda, gdy choć jeden element listy pasuje do wzorca (bez względu na
    wielkość liter)."""

    prepare_rhs = False
    wzorzec = None

    def as_sql(self, compiler, connection):
        lhs, lhs_params = self.process_lhs(compiler, connection)
        szukane = connection.ops.prep_for_like_query(self.rhs)
        return (
            f"EXISTS (SELECT 1 FROM unnest({lhs}) AS element_listy "
            "WHERE UPPER(element_listy) LIKE UPPER(%s))",
            (*lhs_params, self.wzorzec.format(szukane)),
        )


@ListaSlowField.register_lookup
class ElementZawiera(_ElementLookup):
    lookup_name = "element_icontains"
    wzorzec = "%{}%"


@ListaSlowField.register_lookup
class ElementZaczynaSie(_ElementLookup):
    lookup_name = "element_istartswith"
    wzorzec = "{}%"


@ListaSlowField.register_lookup
class ElementKonczySie(_ElementLookup):
    lookup_name = "element_iendswith"
    wzorzec = "%{}"
