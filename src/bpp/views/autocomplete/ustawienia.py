"""Szybkie wyszukiwanie w module redagowania: ustawienia obiektu Uczelnia.

Wpisanie np. „pokazuj raport autora” pokazuje w podpowiedziach pasujące
pola formularza Uczelni. Wybór prowadzi na stronę edycji uczelni
z kotwicą ``#ustawienie-<pole>`` — skrypt ``admin-ustawienie-z-wyszukiwarki.js``
rozwija zwiniętą sekcję, przewija do pola i je podświetla.

Lista pól pochodzi z ``UczelniaAdmin.get_fieldsets(request, obj)``, więc
podpowiedź pokazuje dokładnie te pola, które użytkownik zobaczy na stronie
(sekcje integracji tylko dla superużytkownika, pola ukryte przez
ustawienia punktacji — wcale).
"""

import re
import unicodedata

from django.contrib import admin
from django.contrib.admin.utils import flatten_fieldsets, label_for_field
from django.core.exceptions import FieldDoesNotExist
from django.urls import reverse

from bpp.models import Uczelnia

PREFIKS = "ustawienie:"

#: Nazwa pola trafia do URL-a i do kotwicy — tylko bezpieczne znaki.
NAZWA_POLA_RE = re.compile(r"^[a-z0-9_]+$")

#: Ile podpowiedzi „ustawień” pokazać najwyżej.
LIMIT_WYNIKOW = 15

#: Polskie litery bez rozkładu w NFKD (ł nie ma znaku łączącego).
_ZAMIANY = str.maketrans({"ł": "l", "Ł": "l"})


def normalizuj(tekst):
    """Małe litery, bez polskich znaków i cudzysłowów — żeby „pokazuj raport
    autora” trafiało niezależnie od ogonków i wielkości liter."""
    tekst = str(tekst).translate(_ZAMIANY)
    tekst = unicodedata.normalize("NFKD", tekst)
    tekst = "".join(z for z in tekst if not unicodedata.combining(z))
    return tekst.lower().replace("_", " ")


class UstawienieUczelni:
    """Pseudo-obiekt wyniku: jedno pole formularza Uczelni."""

    def __init__(self, uczelnia, pole, etykieta, sekcja, pokaz_uczelnie=False):
        self.pk = f"{PREFIKS}uczelnia:{uczelnia.pk}:{pole}"
        self.pole = pole
        self.etykieta = etykieta
        self.sekcja = sekcja
        self.uczelnia = uczelnia
        self.pokaz_uczelnie = pokaz_uczelnie

    def __str__(self):
        tekst = self.etykieta
        if self.sekcja:
            tekst = f"{tekst} ({self.sekcja})"
        if self.pokaz_uczelnie:
            tekst = f"{tekst} — {self.uczelnia.skrot or self.uczelnia.nazwa}"
        return tekst


def _etykieta_i_pomoc(pole, model_admin):
    try:
        pole_modelu = Uczelnia._meta.get_field(pole)
    except FieldDoesNotExist:
        try:
            return str(label_for_field(pole, Uczelnia, model_admin)), ""
        except AttributeError:
            # Pole tylko z formularza (bez odpowiednika w modelu i adminie).
            return pole.replace("_", " ").capitalize(), ""
    etykieta = str(getattr(pole_modelu, "verbose_name", pole))
    pomoc = str(getattr(pole_modelu, "help_text", "") or "")
    return etykieta[:1].upper() + etykieta[1:], pomoc


def _pasuje(slowa, tekst):
    tekst = normalizuj(tekst)
    return all(slowo in tekst for slowo in slowa)


def _dopasuj(request, model_admin, slowa, uczelnia):
    """Pola z formularza ``uczelnia`` (albo pustego, gdy ``None``) pasujące
    do ``slowa``: krotki (pole, etykieta, sekcja, czy_tylko_po_pomocy)."""
    wyniki = []
    for sekcja, opcje in model_admin.get_fieldsets(request, uczelnia):
        nazwa_sekcji = str(sekcja) if sekcja else ""
        for pole in flatten_fieldsets([(sekcja, opcje)]):
            if not NAZWA_POLA_RE.match(pole):
                continue
            etykieta, pomoc = _etykieta_i_pomoc(pole, model_admin)
            if _pasuje(slowa, f"{etykieta} {nazwa_sekcji} {pole}"):
                wyniki.append((pole, etykieta, nazwa_sekcji, False))
            elif pomoc and _pasuje(slowa, f"{etykieta} {nazwa_sekcji} {pomoc}"):
                wyniki.append((pole, etykieta, nazwa_sekcji, True))
    return wyniki


def wyszukaj_ustawienia_uczelni(request, q):
    """Pola formularza Uczelni pasujące do frazy ``q``.

    Każde słowo frazy musi wystąpić w etykiecie pola, nazwie sekcji albo
    nazwie technicznej pola. Pola trafione dopiero po tekście pomocy idą
    na koniec listy.
    """
    slowa = normalizuj(q).split()
    if not slowa or request is None:
        return []

    model_admin = admin.site._registry.get(Uczelnia)
    if model_admin is None:
        return []

    # Najpierw bez obiektu: fraza w rodzaju nazwiska czy tytułu nie trafi
    # w żadne pole, więc nie ma po co pytać bazy o uczelnie.
    if not _dopasuj(request, model_admin, slowa, None):
        return []

    uczelnie = [
        u
        for u in model_admin.get_queryset(request)
        if model_admin.has_view_or_change_permission(request, u)
    ]
    wiele = len(uczelnie) > 1

    trafione, trafione_po_pomocy = [], []
    for uczelnia in uczelnie:
        for pole, etykieta, sekcja, po_pomocy in _dopasuj(
            request, model_admin, slowa, uczelnia
        ):
            wynik = UstawienieUczelni(
                uczelnia, pole, etykieta, sekcja, pokaz_uczelnie=wiele
            )
            (trafione_po_pomocy if po_pomocy else trafione).append(wynik)

    return (trafione + trafione_po_pomocy)[:LIMIT_WYNIKOW]


def url_ustawienia(param):
    """URL strony edycji uczelni z kotwicą pola dla ``ustawienie:…``.

    ``None``, gdy parametr jest niepoprawny.
    """
    czesci = param.split(":")
    if len(czesci) != 4 or czesci[1] != "uczelnia":
        return None
    _, _, pk, pole = czesci
    if not pk.isdigit() or not NAZWA_POLA_RE.match(pole):
        return None
    url = reverse("admin:bpp_uczelnia_change", args=(int(pk),))
    return f"{url}#ustawienie-{pole}"
