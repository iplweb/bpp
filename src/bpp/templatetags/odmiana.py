"""Odmiana nazw struktury zależna od języka interfejsu (FD 669).

Biblioteka ``{% load odmiana %}`` udostępnia te same tagi i filtry co
``{% load polish_inflection %}``. Po polsku działają bez zmian. Po
angielsku:

* ``odmien`` zwraca angielski odpowiednik lematu (``jednostka`` → ``unit``,
  l.mn. ``units``); przypadek gramatyczny nie ma znaczenia. Lemat spoza
  słownika (np. własna nazwa wpisana przez uczelnię) zostaje bez zmian,
* ``odmien_fraze`` (nazwy własne instytucji) zwraca frazę bez zmian.
"""

from django import template
from django.utils.translation import get_language
from django_polish_inflection.templatetags import polish_inflection as _pi

register = template.Library()
register.tags.update(_pi.register.tags)
register.filters.update(_pi.register.filters)

#: Lemat (mianownik l.poj., małe litery) → (l.poj., l.mn.) po angielsku.
ANGIELSKIE_NAZWY = {
    "uczelnia": ("university", "universities"),
    "uniwersytet": ("university", "universities"),
    "akademia": ("academy", "academies"),
    "politechnika": ("university of technology", "universities of technology"),
    "szkoła": ("school", "schools"),
    "kolegium": ("college", "colleges"),
    "wydział": ("faculty", "faculties"),
    "instytut": ("institute", "institutes"),
    "jednostka": ("unit", "units"),
    "katedra": ("department", "departments"),
    "zakład": ("department", "departments"),
    "klinika": ("clinic", "clinics"),
    "pracownia": ("laboratory", "laboratories"),
    "centrum": ("centre", "centres"),
}


def po_angielsku():
    return (get_language() or "").startswith("en")


def angielska_nazwa(wyraz, liczba=None):
    """Angielski odpowiednik lematu; nieznany wyraz bez zmian."""
    nazwy = ANGIELSKIE_NAZWY.get(str(wyraz).strip().lower())
    if nazwy is None:
        return wyraz
    return nazwy[1] if liczba == "mnoga" else nazwy[0]


@register.filter(name="odmien")
def odmien_filter(wyraz, przypadek):
    if po_angielsku():
        return angielska_nazwa(wyraz)
    return _pi.odmien_filter(wyraz, przypadek)


@register.simple_tag(name="odmien")
def odmien_tag(wyraz, przypadek, *, liczba=None):
    if po_angielsku():
        return angielska_nazwa(wyraz, liczba)
    return _pi.odmien_tag(wyraz, przypadek, liczba=liczba)


@register.filter(name="odmien_fraze")
def odmien_fraze_filter(fraza, przypadek):
    if po_angielsku():
        return fraza
    return _pi.odmien_fraze_filter(fraza, przypadek)


@register.simple_tag(name="odmien_fraze")
def odmien_fraze_tag(fraza, przypadek, *, liczba=None):
    if po_angielsku():
        return fraza
    return _pi.odmien_fraze_tag(fraza, przypadek, liczba=liczba)
