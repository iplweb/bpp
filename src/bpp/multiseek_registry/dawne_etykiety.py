"""Dawne etykiety pól wyszukiwarki (FD#527).

Multiseek rozpoznaje pola po ETYKIECIE: bieżący formularz siedzi w sesji
użytkownika (``multiseek_json``), a zapisane formularze w bazie
(``multiseek_searchform``). Po zmianie etykiety formularz z dawną nazwą
przestaje się wczytywać. Migracje SQL (bpp 0346, 0533) poprawiają tylko
formularze zapisane w bazie — sesji nie dosięgają (na produkcji sesje są
w cache), więc dawne etykiety tłumaczymy także tutaj, przy odczycie.

Sortowanie jest w formularzu zapisane NUMEREM pozycji na liście, nie
etykietą, więc zmiana nazw kryteriów sortowania niczego nie psuje.

FD 669 (wersja angielska): multiseek zapisuje w formularzu także OPERATOR
— jako tekst w języku, w którym formularz zbudowano („równy” albo
„equals”). Po przełączeniu języka strony operator z formularza przestaje
pasować do listy operatorów pola i warunek przepada. Dlatego przy odczycie
operator zapisany w innym języku interfejsu zamieniamy na ten sam operator
w języku bieżącym (``_przetlumacz_warunek``); tak samo wartości „tak”/„nie”.

Tak samo ETYKIETY PÓL: są tłumaczone, a multiseek rozpoznaje pole po
etykiecie w bieżącym języku. ``pole_po_etykiecie`` znajduje pole po
etykiecie w dowolnym języku interfejsu (także dawnej, z ``DAWNE_ETYKIETY``),
a ``popraw_formularz`` przepisuje formularz na etykiety bieżącego języka —
dzięki temu zapisane formularze i linki z polskimi etykietami działają
w wersji angielskiej i odwrotnie.
"""

import json

from django.conf import settings
from django.utils import translation

#: ``dawna etykieta: obecna etykieta``. „Punkty PK” i „Typ KBN” to nazwy
#: sprzed migracji 0346; „…MNiSW/MEiN” — sprzed FD#527.
DAWNE_ETYKIETY = {
    "Punkty PK": "Punkty MNiSW",
    "Punkty KBN": "Punkty MNiSW",
    "Punkty MNiSW/MEiN": "Punkty MNiSW",
    "Typ KBN": "Typ MNiSW",
    "Typ MNiSW/MEiN": "Typ MNiSW",
}


def aktualna_etykieta(nazwa):
    """Obecna etykieta pola dla ``nazwa`` (dawnej albo już aktualnej)."""
    return DAWNE_ETYKIETY.get(nazwa, nazwa)


def pole_po_etykiecie(nazwa, registry=None):
    """Pole rejestru po etykiecie w DOWOLNYM języku interfejsu (także dawnej
    etykiecie polskiej), najpierw w bieżącym. ``None``, gdy nie ma takiego.
    Domyślnie rejestr wyszukiwarki BPP."""
    if registry is None:
        # Import leniwy: rejestr importuje ten moduł.
        from bpp.multiseek_registry import registry

    if not isinstance(nazwa, str):
        return None
    szukana = aktualna_etykieta(nazwa)
    if not hasattr(registry, "fields"):
        # Rejestr z samym słownikiem ``field_by_name`` (API multiseeka).
        return registry.field_by_name.get(szukana)
    for pole in registry.fields:
        if str(pole.label) == szukana:
            return pole
    for kod, _nazwa in settings.LANGUAGES:
        with translation.override(kod):
            for pole in registry.fields:
                if str(pole.label) == szukana:
                    return pole
    return None


def _tekst_w_biezacym_jezyku(teksty, tekst):
    """``tekst`` z listy tłumaczonych ``teksty`` w bieżącym języku albo ``None``.

    ``None``, gdy tekst już pasuje do bieżącego języka albo nie pasuje do
    żadnego języka interfejsu (wtedy o błędzie decyduje dalszy kod
    wyszukiwarki).
    """
    biezace = [str(t) for t in teksty]
    if tekst in biezace:
        return None
    for kod, _nazwa in settings.LANGUAGES:
        with translation.override(kod):
            w_jezyku = [str(t) for t in teksty]
        if tekst in w_jezyku:
            return biezace[w_jezyku.index(tekst)]
    return None


def _przetlumacz_warunek(element, registry=None):
    """Etykieta pola, operator i stała wartość (np. tak/nie) zapisane w innym
    języku interfejsu → bieżący język. Operatory porównujemy w obrębie
    JEDNEGO pola: różne pola mogą mieć operatory o tym samym tekście.
    Zwraca ``True``, gdy coś zmieniono."""
    pole = pole_po_etykiecie(element.get("field"), registry)
    if pole is None:
        return False
    zmieniono = False
    etykieta = getattr(pole, "label", None)
    if etykieta is not None and element.get("field") != str(etykieta):
        element["field"] = str(etykieta)
        zmieniono = True
    operator = element.get("operator")
    if getattr(pole, "ops", None) and isinstance(operator, str):
        nowy = _tekst_w_biezacym_jezyku(pole.ops, operator)
        if nowy is not None:
            element["operator"] = nowy
            zmieniono = True
    # Stała lista wartości (np. „tak”/„nie” pól logicznych) też jest
    # tłumaczona; listy z bazy (querysety, funkcje) zostawiamy w spokoju.
    wartosci = getattr(pole, "values", None)
    wartosc = element.get("value")
    if isinstance(wartosci, (list, tuple)) and isinstance(wartosc, str):
        nowa = _tekst_w_biezacym_jezyku(wartosci, wartosc)
        if nowa is not None:
            element["value"] = nowa
            zmieniono = True
    return zmieniono


#: Publiczna nazwa dla innych modułów (eksport do DjangoQL).
przetlumacz_warunek = _przetlumacz_warunek


def _popraw_galaz(galaz):
    """Podmienia dawne etykiety (i operatory z innego języka interfejsu) w
    (zagnieżdżonej) liście warunków formularza. Zwraca ``True``, gdy coś
    zmieniono."""
    zmieniono = False
    for element in galaz:
        if isinstance(element, list):
            zmieniono = _popraw_galaz(element) or zmieniono
        elif isinstance(element, dict):
            if isinstance(element.get("field"), str):
                zmieniono = _przetlumacz_warunek(element) or zmieniono
    return zmieniono


def popraw_formularz(dane_json):
    """Formularz multiseek (tekst JSON) z dawnymi etykietami pól zamienionymi
    na obecne. Zwraca ``None``, gdy nie było nic do poprawienia albo tekst nie
    jest formularzem (wtedy o błędzie decyduje dalszy kod wyszukiwarki)."""
    if not isinstance(dane_json, str):
        return None
    try:
        dane = json.loads(dane_json)
    except ValueError:
        return None
    if not isinstance(dane, dict):
        return None
    warunki = dane.get("form_data")
    if not isinstance(warunki, list) or not _popraw_galaz(warunki):
        return None
    return json.dumps(dane)
