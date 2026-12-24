"""Wiersze sekcji „Identyfikatory” na stronie autora (FD#708).

ORCID, PBN, numer kadrowy i BPP ID są w polach ``Autor``, pozostałe
identyfikatory w ``Identyfikator_Autora``. Kolejność wszystkich ustala
``typy_w_kolejnosci`` — słownik albo własna kolejność bieżącej uczelni.
"""

from django import template
from django.utils.translation import gettext_lazy

from bpp.models.identyfikator_autora import (
    KLUCZ_BPP_ID,
    KLUCZ_ORCID,
    KLUCZ_PBN,
    KLUCZ_SYSTEM_KADROWY,
    typy_w_kolejnosci,
)

register = template.Library()

OPIS_BPP_ID = gettext_lazy("Unikalny, wewnętrzny identyfikator autora w systemie BPP")


def _wiersz_systemowy(typ, autor, link_do_pbn, zalogowany):
    klucz = typ.klucz_systemowy
    if klucz == KLUCZ_ORCID and getattr(autor, "orcid", None):
        return {
            "wartosc": autor.orcid,
            "url": f"https://orcid.org/{autor.orcid}",
            "tekst": autor.orcid,
        }
    # PBN: jeden wiersz zamiast „PBN UID” + „Naukowiec z POL-on” (prowadziły
    # do tej samej strony). Surowego UID nie pokazujemy — kopiuje się link.
    # Stary, numeryczny PBN ID (legacy) świadomie pominięty.
    if klucz == KLUCZ_PBN and link_do_pbn:
        return {
            "wartosc": link_do_pbn,
            "url": link_do_pbn,
            "tekst": gettext_lazy("Profil w PBN"),
            "strzalka": True,
            "polon": getattr(autor, "jest_w_polon", False),
        }
    # Wewnętrzny numer kadrowy — tylko dla zalogowanych.
    if (
        klucz == KLUCZ_SYSTEM_KADROWY
        and zalogowany
        and getattr(autor, "system_kadrowy_id", None)
    ):
        return {
            "wartosc": autor.system_kadrowy_id,
            "tekst": autor.system_kadrowy_id,
        }
    if klucz == KLUCZ_BPP_ID:
        return {"wartosc": autor.pk, "tekst": autor.pk, "opis": OPIS_BPP_ID}
    return None


def _wiersz_ze_slownika(identyfikator):
    if identyfikator.jest_adresem:
        return {
            "wartosc": identyfikator.url,
            "url": identyfikator.url,
            "tekst": gettext_lazy("Profil"),
            "strzalka": True,
        }
    return {
        "wartosc": identyfikator.wartosc,
        "url": identyfikator.url,
        "tekst": identyfikator.wartosc,
    }


@register.simple_tag(takes_context=True)
def identyfikatory_autora(context, autor):
    """``{"wiersze": [...], "sekcja": bool, "bpp_id": bool}`` w kolejności
    uczelni, bez identyfikatorów, które uczelnia schowała.

    ``sekcja`` — jest coś poza BPP ID (pełna sekcja z nagłówkiem);
    ``bpp_id`` — BPP ID jest widoczne (sam, bez sekcji, to drobny tekst).

    Wiersz: ``etykieta``, ``wartosc`` (do skopiowania), ``url``, ``tekst``,
    opcjonalnie ``strzalka``, ``polon``, ``opis``."""
    request = context.get("request")
    zalogowany = bool(request is not None and request.user.is_authenticated)
    ze_slownika = {
        i.typ_id: i for i in getattr(autor, "identyfikatory_do_wyswietlenia", [])
    }
    wiersze = []
    for typ in typy_w_kolejnosci(context.get("uczelnia")):
        if typ.jest_systemowy:
            wiersz = _wiersz_systemowy(
                typ, autor, context.get("link_do_pbn"), zalogowany
            )
        elif typ.pk in ze_slownika:
            wiersz = _wiersz_ze_slownika(ze_slownika[typ.pk])
        else:
            wiersz = None
        if wiersz is not None:
            wiersze.append(
                {"etykieta": typ.nazwa, "klucz": typ.klucz_systemowy, **wiersz}
            )
    return {
        "wiersze": wiersze,
        "sekcja": any(w["klucz"] != KLUCZ_BPP_ID for w in wiersze),
        "bpp_id": any(w["klucz"] == KLUCZ_BPP_ID for w in wiersze),
    }
