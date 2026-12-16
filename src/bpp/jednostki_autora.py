"""Jednostki autora na serwerze z kilkoma uczelniami (federacja) — FD#721.

Autor bywa zatrudniony jednocześnie na dwóch uczelniach jednej instalacji
(np. Uniwersytet VIZJA i UAFM). Jego „aktualna jednostka” wskazuje wtedy
tylko jedną z nich (podstawowe miejsce pracy), więc nie wolno jej brać
w ciemno jako jednostki w pracy drugiej uczelni.
"""

from datetime import date

PREFIKS_JEDNOSTKI_DOMYSLNEJ = "Jednostka Domyślna"


def jest_jednostka_domyslna(jednostka):
    """Zaślepka „Jednostka Domyślna …” zakładana przy imporcie z PBN."""
    return jednostka is not None and jednostka.nazwa.lower().startswith(
        PREFIKS_JEDNOSTKI_DOMYSLNEJ.lower()
    )


def jest_jednostka_pracownicza(jednostka):
    """Prawdziwa jednostka uczelni: skupia pracowników i nie jest zaślepką."""
    return (
        jednostka is not None
        and jednostka.skupia_pracownikow is True
        and not jest_jednostka_domyslna(jednostka)
    )


def aktualne_jednostki_pracownicze(autor, dzien=None):
    """Prawdziwe jednostki, w których autor jest zatrudniony w dniu ``dzien``
    (domyślnie dziś).

    Kolejność: najpierw aktualna jednostka autora, potem podstawowe miejsce
    pracy, potem najpóźniej rozpoczęte zatrudnienie.
    """
    from django.db.models import Q

    from bpp.models import Autor_Jednostka

    dzien = dzien or date.today()
    qs = (
        Autor_Jednostka.objects.filter(autor=autor)
        .filter(Q(rozpoczal_prace=None) | Q(rozpoczal_prace__lte=dzien))
        .filter(Q(zakonczyl_prace=None) | Q(zakonczyl_prace__gte=dzien))
        .select_related("jednostka")
    )
    wynik = [aj for aj in qs if jest_jednostka_pracownicza(aj.jednostka)]

    def klucz(aj):
        return (
            aj.jednostka_id != autor.aktualna_jednostka_id,
            aj.podstawowe_miejsce_pracy is not True,
            -(aj.rozpoczal_prace or date.min).toordinal(),
        )

    jednostki = []
    for aj in sorted(wynik, key=klucz):
        if aj.jednostka not in jednostki:
            jednostki.append(aj.jednostka)
    return jednostki


def jednostka_autora_na_uczelni(autor, uczelnia, dzien=None):
    """Jednostka, w której autor jest zatrudniony na ``uczelnia``, albo None."""
    if autor is None or uczelnia is None:
        return None
    for jednostka in aktualne_jednostki_pracownicze(autor, dzien):
        if jednostka.uczelnia_id == uczelnia.pk:
            return jednostka
    return None
