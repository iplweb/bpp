"""Jednostki autora na serwerze z kilkoma uczelniami (federacja) — FD#721.

Autor bywa zatrudniony jednocześnie na dwóch uczelniach jednej instalacji
(np. Uniwersytet VIZJA i UAFM). Jego „aktualna jednostka” wskazuje wtedy
tylko jedną z nich (podstawowe miejsce pracy), więc nie wolno jej brać
w ciemno jako jednostki w pracy drugiej uczelni.
"""

from datetime import date

PREFIKS_JEDNOSTKI_DOMYSLNEJ = "Jednostka Domyślna"


def jest_zaslepka_importu(jednostka):
    """Jednostka, którą import z PBN zakłada dla autorów afiliowanych:
    „Jednostka Domyślna” albo „Jednostka Domyślna <skrót uczelni>”.

    Nie jest nią np. „Jednostka Domyślna - <wydział>” zakładana przez
    ``zaloz_jednostki_domyslne`` — to prawdziwa jednostka z pracownikami.
    """
    if jednostka is None:
        return False
    nazwa = jednostka.nazwa.strip()
    if not nazwa.lower().startswith(PREFIKS_JEDNOSTKI_DOMYSLNEJ.lower()):
        return False
    reszta = nazwa[len(PREFIKS_JEDNOSTKI_DOMYSLNEJ) :].strip()
    if reszta == "":
        return True
    skrot = jednostka.uczelnia.skrot if jednostka.uczelnia_id else ""
    return bool(skrot) and reszta.lower() == skrot.lower()


def jest_jednostka_pracownicza(jednostka):
    """Prawdziwa jednostka uczelni: skupia pracowników, nie jest zaślepką
    importu i przyjmuje afiliacje."""
    return (
        jednostka is not None
        and jednostka.skupia_pracownikow is True
        and not jest_zaslepka_importu(jednostka)
        and jednostka.przyjmuje_afiliacje()
    )


def aktualne_jednostki_pracownicze(autor, dzien=None, tylko_afiliujace=True):
    """Prawdziwe jednostki, w których autor pracuje w dniu ``dzien``
    (domyślnie dziś). ``tylko_afiliujace=False`` zostawia też jednostki,
    które nie przyjmują afiliacji (np. węzeł „Wydział” z #438) — do
    ustalenia, na ilu uczelniach autor pracuje.

    Warunki i kolejność jak w wyzwalaczu aktualnej jednostki
    (``bpp_autor_ustaw_jednostka_aktualna``): zatrudnienie bez daty
    zakończenia albo kończące się później niż ``dzien``; najpierw aktualna
    jednostka autora, potem podstawowe miejsce pracy, potem najpóźniejsza
    data rozpoczęcia, najpóźniejsza data zakończenia i najnowszy wpis.
    """
    from django.db.models import Q

    from bpp.models import Autor_Jednostka

    dzien = dzien or date.today()
    qs = (
        Autor_Jednostka.objects.filter(autor=autor)
        .filter(Q(zakonczyl_prace=None) | Q(zakonczyl_prace__gt=dzien))
        .select_related("jednostka__uczelnia", "jednostka__rodzaj")
    )
    wynik = [
        aj
        for aj in qs
        if aj.jednostka.skupia_pracownikow is True
        and not jest_zaslepka_importu(aj.jednostka)
        and (not tylko_afiliujace or aj.jednostka.przyjmuje_afiliacje())
    ]

    def klucz(aj):
        return (
            aj.jednostka_id != autor.aktualna_jednostka_id,
            aj.podstawowe_miejsce_pracy is not True,
            -(aj.rozpoczal_prace or date.min).toordinal(),
            -(aj.zakonczyl_prace or date.max).toordinal(),
            -aj.pk,
        )

    jednostki = []
    for aj in sorted(wynik, key=klucz):
        if aj.jednostka not in jednostki:
            jednostki.append(aj.jednostka)
    return jednostki


def jednostka_autora_na_uczelni(autor, uczelnia, dzien=None):
    """Jednostka, w której autor pracuje na ``uczelnia``, albo None."""
    if autor is None or uczelnia is None:
        return None
    for jednostka in aktualne_jednostki_pracownicze(autor, dzien):
        if jednostka.uczelnia_id == uczelnia.pk:
            return jednostka
    return None
