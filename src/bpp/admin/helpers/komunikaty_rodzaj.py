"""Komunikaty admina uzgodnione z rodzajem nazwy modelu.

Polskie tłumaczenie Django nie zna rodzaju, więc pokazuje wszystkie końcówki
naraz: „wydawca „X” został(a)(-ło) dodany(-na)(-ne) pomyślnie”. Tu wybieramy
właściwą: „wydawca „X” został dodany pomyślnie”.
"""

from functools import wraps

from django.utils.functional import Promise
from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe
from polish_inflection import MĘSKI, NIJAKI, ŻEŃSKI, rodzaj_frazy

from bpp.templatetags.odmiana import odmien_fraze_filter, po_angielsku

_RODZAJE = (MĘSKI, ŻEŃSKI, NIJAKI)

#: Zapis z tłumaczenia Django → forma męska, żeńska, nijaka.
_KONCOWKI = {
    "został(a)(-ło)": ("został", "została", "zostało"),
    "dodany(-na)(-ne)": ("dodany", "dodana", "dodane"),
    "zmieniony(-na)(-ne)": ("zmieniony", "zmieniona", "zmienione"),
    "usunięty(-ta)(-te)": ("usunięty", "usunięta", "usunięte"),
    "go/ją/je": ("go", "ją", "je"),
    # Edycja na liście, 2–4 obiekty.
    "zostały(-ło)": ("zostały",) * 3,
    "zmienione(-nych)": ("zmienione",) * 3,
}

#: „Można dodać kolejne(go)(-ną)(-ny) wydawca” → „… kolejnego wydawcę”.
_KOLEJNY = ("kolejne(go)(-ną)(-ny)", "kolejny(-nego)(-ną)(-ne)")
_KOLEJNY_MIANOWNIK = ("kolejny", "kolejna", "kolejne")


def uzgodnij_rodzaj(komunikat, nazwa):
    """Komunikat z końcówkami dobranymi do rodzaju ``nazwy`` modelu.

    Bez zmian po angielsku i gdy rodzaju nie da się ustalić (np. „task result”).
    """
    if po_angielsku() or not isinstance(komunikat, (str, Promise)):
        return komunikat
    nazwa = str(nazwa)
    rodzaj = rodzaj_frazy(nazwa)
    if rodzaj is None:
        return komunikat

    nr = _RODZAJE.index(rodzaj)
    tekst = str(komunikat)
    html = isinstance(tekst, SafeString)
    w_html = escape if html else str

    kolejny = odmien_fraze_filter(f"{_KOLEJNY_MIANOWNIK[nr]} {nazwa}", "biernik")
    zamiany = {f"{zapis} {w_html(nazwa)}": w_html(kolejny) for zapis in _KOLEJNY}
    zamiany |= {zapis: formy[nr] for zapis, formy in _KONCOWKI.items()}

    for stary, nowy in zamiany.items():
        tekst = tekst.replace(stary, nowy)
    # xss-ok: wejście to SafeString, a wstawiana nazwa przeszła przez escape()
    return mark_safe(tekst) if html else tekst  # noqa: S308


def zainstaluj():
    """Podepnij ``uzgodnij_rodzaj`` pod ``ModelAdmin.message_user``.

    Przez tę jedną metodę idą komunikaty wszystkich adminów, także z zewnętrznych
    pakietów, po których BPP nie dziedziczy.
    """
    from django.contrib.admin import ModelAdmin

    oryginal = ModelAdmin.message_user
    if getattr(oryginal, "_uzgadnia_rodzaj", False):
        return

    @wraps(oryginal)
    def message_user(self, request, message, *args, **kwargs):
        message = uzgodnij_rodzaj(message, self.opts.verbose_name)
        return oryginal(self, request, message, *args, **kwargs)

    message_user._uzgadnia_rodzaj = True
    ModelAdmin.message_user = message_user
