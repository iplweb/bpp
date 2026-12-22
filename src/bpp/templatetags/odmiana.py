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
from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe
from django.utils.translation import get_language, gettext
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
    # Rzeczowniki liczone przez ``odmiana_liczebnikowa`` w szablonach.
    "publikacja": ("publication", "publications"),
    "praca": ("work", "works"),
    "rekord": ("record", "records"),
    "tytuł": ("title", "titles"),
    "wydawca": ("publisher", "publishers"),
    "źródło": ("source", "sources"),
    "autor": ("author", "authors"),
    "cytowanie": ("citation", "citations"),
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


@register.simple_tag(name="odmiana_liczebnikowa")
def odmiana_liczebnikowa_tag(wyraz, count, przypadek="mianownik"):
    """Po angielsku: l.poj. dla 1, l.mn. dla pozostałych liczb."""
    if po_angielsku():
        return angielska_nazwa(wyraz, None if count == 1 else "mnoga")
    return _pi.odmiana_liczebnikowa_tag(wyraz, count, przypadek)


#: Domyślne tytuły stron admina z Django; ``%s`` to nazwa modelu.
TYTULY_ADMINA = (
    "Add %s",
    "Change %s",
    "View %s",
    "Select %s",
    "Select %s to change",
    "Select %s to view",
)


@register.filter
def tytul_w_bierniku(tytul, opts):
    """Tytuł strony admina: „Zmień wydawcę”, nie „Zmień wydawca”.

    Tytuł ustawiony przez dany ModelAdmin (inny niż domyślne z Django)
    zostaje bez zmian.
    """
    nazwa = str(opts.verbose_name)
    for msgid in TYTULY_ADMINA:
        if str(tytul) == gettext(msgid) % nazwa:
            return gettext(msgid) % odmien_fraze_filter(nazwa, "biernik")
    return tytul


@register.filter
def dodaj_w_bierniku(html, nazwa):
    """„Dodaj kolejne(go)(-ną)(-ny) nagroda” → „Dodaj nagrodę” w gotowym HTML-u.

    Napis siedzi w środku dużych bloków szablonów Grappelli, więc podmieniamy go
    po wyrenderowaniu zamiast kopiować całe szablony. Po angielsku bez zmian.
    Tekst, który nie jest gotowym HTML-em (``SafeString``), też zostaje bez zmian.
    """
    if po_angielsku() or not isinstance(html, SafeString):
        return html
    nazwa = str(nazwa)
    biernik = escape(odmien_fraze_filter(nazwa, "biernik"))
    nowy = gettext("Add %s") % biernik
    for msgid, klucz in (
        ("Add another %(verbose_name)s", "verbose_name"),
        ("Add another %(model)s", "model"),
    ):
        html = html.replace(gettext(msgid) % {klucz: escape(nazwa)}, nowy)
    # xss-ok: wejście to SafeString, a wstawiana nazwa przeszła przez escape()
    return mark_safe(html)  # noqa: S308
