"""Tłumaczenie przy wyświetlaniu danych zapisanych w sesji importu.

Wpisy ``normalized_data["zrodla_dodatkowe"]`` (nazwy źródeł, nazwy
uzupełnionych pól, komunikaty) i osie wyszukiwania w PBN są zapisywane
i porównywane po polsku. Te filtry tłumaczą je dopiero w szablonie, na
język oglądającego; tekst spoza katalogu tłumaczeń zostaje bez zmian.
"""

from django import template
from django.utils.translation import gettext

register = template.Library()


def _przetlumacz(wartosc):
    # ``gettext("")`` zwraca nagłówek katalogu — pustego nie tłumaczymy.
    if not isinstance(wartosc, str) or not wartosc:
        return wartosc
    return gettext(wartosc)


@register.filter
def tlumacz(wartosc):
    """Przetłumacz pojedynczą wartość zapisaną po polsku (np. nazwę źródła)."""
    return _przetlumacz(wartosc)


@register.filter
def tlumacz_liste(wartosci, separator=", "):
    """Przetłumacz i połącz listę wartości (np. nazwy uzupełnionych pól)."""
    if not wartosci:
        return ""
    return separator.join(str(_przetlumacz(w)) for w in wartosci)


@register.filter
def komunikat_zrodla(wpis):
    """Komunikat wpisu źródła w języku oglądającego.

    Wpis z ``komunikat_i18n`` (szablon + dane) składamy od nowa; starszy
    wpis z samym ``komunikat`` tłumaczymy, gdy to stały tekst z katalogu.
    """
    if not isinstance(wpis, dict):
        return ""
    i18n = wpis.get("komunikat_i18n")
    if isinstance(i18n, dict) and isinstance(i18n.get("msgid"), str):
        args = i18n.get("args") or {}
        try:
            return gettext(i18n["msgid"]) % args if args else gettext(i18n["msgid"])
        except (KeyError, TypeError, ValueError):
            # Uszkodzone dane albo tłumaczenie z innymi polami — tekst zapisany.
            return wpis.get("komunikat") or ""
    return _przetlumacz(wpis.get("komunikat") or "")
