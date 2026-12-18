"""Wybór wersji językowej DANYCH rekordu wg języka interfejsu (FD 669).

Dane z bazy (tytuły, nazwy) zostają w brzmieniu z bazy. Gdy rekord ma
wersję angielską (np. streszczenie w języku angielskim), na stronie
angielskiej pokazujemy ją jako pierwszą; po polsku kolejność bez zmian.
"""

from django import template
from django.utils.translation import get_language

register = template.Library()


#: Słowniki dostępne w filtrze ``nazwa_slownika``.
_SLOWNIKI = {
    "charakter_formalny": "Charakter_Formalny",
    "dyscyplina": "Dyscyplina_Naukowa",
    "jezyk": "Jezyk",
    "typ_kbn": "Typ_KBN",
}


@register.filter
def nazwa_slownika(nazwa, slownik):
    """``{{ nazwa|nazwa_slownika:"charakter_formalny" }}`` — nazwa polska
    z ``.values()`` zamieniona w wersji EN na angielską (gdy wpisana)."""
    if not nazwa or get_language() != "en":
        return nazwa
    from django.apps import apps

    from bpp.models.abstract.naming import slownik_nazw_en

    model = apps.get_model("bpp", _SLOWNIKI[slownik])
    return slownik_nazw_en(model).get(nazwa, nazwa)


@register.filter
def etykieta_typu(typ):
    """``{{ typ|etykieta_typu }}`` — etykieta typu prac („publikacje”,
    „streszczenia”, „inne”) w języku strony; wartość pola zostaje polska."""
    from bpp.views.browse import ETYKIETY_TYPOW

    return ETYKIETY_TYPOW.get(typ, typ)


@register.filter
def tytul_serwisu(skrot):
    """``{{ uczelnia.skrot|tytul_serwisu }}`` — patrz django_bpp.jezyk."""
    from django_bpp.jezyk import tytul_serwisu as _tytul

    return _tytul(skrot)


def jezyk_angielski(jezyk):
    """Czy obiekt ``bpp.Jezyk`` to angielski (kod BCP 47, CrossRef, skrót)."""
    if jezyk is None:
        return False
    for kod in (jezyk.kod_bcp47, jezyk.skrot_crossref):
        if kod and kod.lower().startswith("en"):
            return True
    return (jezyk.skrot or "").strip().lower() == "ang."


@register.filter
def streszczenia_wg_jezyka(streszczenia):
    """Lista streszczeń; po angielsku angielskie na początku (sort stabilny)."""
    lista = list(streszczenia)
    if not (get_language() or "").startswith("en"):
        return lista
    return sorted(lista, key=lambda s: not jezyk_angielski(s.jezyk_streszczenia))
