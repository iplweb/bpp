"""Constants used across multiseek query objects."""

from django.utils.translation import gettext_lazy as _

# FD 669: operatory i napisy są tłumaczone (msgid polskie). Formularz zapisuje
# operator jako tekst w języku, w którym go zbudowano; ``dawne_etykiety``
# zamienia go przy odczycie na bieżący język, a porównania w kodzie
# (``operation == UNION``, ``operation in UNION_OPS_ALL``) działają na
# leniwych napisach w bieżącym języku.
NULL_VALUE = _("(brak wpisanej wartości)")

UNION = _("równy+wspólny")
UNION_FEMALE = _("równa+wspólna")
UNION_NONE = _("równe+wspólne")
UNION_OPS_ALL = [UNION, UNION_FEMALE, UNION_NONE]

EQUAL_PLUS_SUB_FEMALE = _("równa+podrzędne")
EQUAL_PLUS_SUB_UNION_FEMALE = _("równa+podrzędne+wspólna")
