"""Pola rekordu ustawiane przez API: opis, konwersja wartości, migawka.

Lista pól to wszystkie edytowalne pola modelu POZA wyliczanymi (opis
bibliograficzny, indeks wyszukiwania, punkty dyscyplin — liczy je baza),
polami kosza i powiązaniami z PBN (te ustawia integracja z PBN, nie ręka).
Dodatkowo ``slowa_kluczowe`` — lista słów (taggit).
"""

from decimal import Decimal

from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.db import models

from bpp.models import Status_Korekty
from bpp.wersjonowanie import POLA_KOSZA, POLA_WYLICZANE_PUBLIKACJI

POLA_NIEEDYTOWALNE = frozenset(
    {
        "id",
        *POLA_KOSZA,
        *POLA_WYLICZANE_PUBLIKACJI,
        "legacy_data",
        "slug",
        "ostatnio_zmieniony",
        "utworzono",
        "pbn_uid",
        "pbn_id",
        "wydawnictwo_nadrzedne_w_pbn",
    }
)

SLOWA_KLUCZOWE = "slowa_kluczowe"

#: Słownik (tabela powiązana) do tylu wierszy jest wypisywany w opisie pól
#: w całości — asystent wybiera wartość bez dodatkowych zapytań.
MAKS_WARTOSCI_W_OPISIE = 80

#: Pola tekstowe, po których da się wskazać wiersz słownika napisem
#: (np. ``"charakter_formalny": "AC"`` zamiast ID).
POLA_NAZWY_SLOWNIKA = ("skrot", "nazwa")


def pola_edytowalne(model):
    """``{nazwa: pole}`` pól, które API pozwala ustawiać."""
    return {
        f.name: f
        for f in model._meta.concrete_fields
        if f.editable and f.name not in POLA_NIEEDYTOWALNE
    }


def _wymagane(pole):
    return not pole.blank and not pole.has_default() and not pole.null


def _rodzaj(pole):
    if isinstance(pole, models.ForeignKey):
        return "slownik"
    if isinstance(pole, ArrayField):
        return "lista_tekstow"
    if isinstance(pole, models.BooleanField):
        return "logiczne"
    if isinstance(pole, models.DecimalField):
        return "dziesietna"
    if isinstance(pole, (models.IntegerField, models.BigIntegerField)):
        return "liczba"
    if isinstance(pole, models.DateField):
        return "data"
    return "tekst"


def _wiersz_slownika(obj):
    wynik = {"id": obj.pk}
    for nazwa in POLA_NAZWY_SLOWNIKA:
        if hasattr(obj, nazwa):
            wynik[nazwa] = getattr(obj, nazwa)
    if len(wynik) == 1:
        wynik["nazwa"] = str(obj)
    return wynik


def opis_pol(model):
    """Opis pól dla klienta (``GET pola/<typ>/``)."""
    wynik = []
    for nazwa, pole in pola_edytowalne(model).items():
        opis = {
            "pole": nazwa,
            "etykieta": str(pole.verbose_name),
            "rodzaj": _rodzaj(pole),
            "wymagane": _wymagane(pole),
        }
        if pole.help_text:
            opis["pomoc"] = str(pole.help_text)
        if pole.choices:
            opis["wartosci"] = [
                {"wartosc": w, "nazwa": str(n)} for w, n in pole.flatchoices
            ]
        if isinstance(pole, models.ForeignKey):
            powiazany = pole.related_model
            opis["model"] = powiazany._meta.model_name
            qs = powiazany._default_manager.all()
            if qs.count() <= MAKS_WARTOSCI_W_OPISIE:
                opis["wartosci"] = [_wiersz_slownika(o) for o in qs]
            else:
                opis["uwaga"] = (
                    "Duży słownik — podaj ID (znajdziesz je narzędziami "
                    "wyszukiwania albo przez redakcja/dopasuj/)."
                )
        wynik.append(opis)
    wynik.append(
        {
            "pole": SLOWA_KLUCZOWE,
            "etykieta": "słowa kluczowe",
            "rodzaj": "lista_tekstow",
            "wymagane": False,
        }
    )
    return wynik


def _znajdz_w_slowniku(pole, wartosc):
    powiazany = pole.related_model
    menedzer = powiazany._default_manager
    if isinstance(wartosc, bool):
        raise ValidationError("oczekiwano ID albo nazwy, a nie wartości logicznej")
    if isinstance(wartosc, int) or (isinstance(wartosc, str) and wartosc.isdigit()):
        try:
            return menedzer.get(pk=int(wartosc))
        except powiazany.DoesNotExist as e:
            raise ValidationError(f"brak pozycji o ID {wartosc}") from e
    if isinstance(wartosc, str):
        for nazwa in POLA_NAZWY_SLOWNIKA:
            if not any(f.name == nazwa for f in powiazany._meta.concrete_fields):
                continue
            pasujace = list(menedzer.filter(**{f"{nazwa}__iexact": wartosc})[:2])
            if len(pasujace) == 1:
                return pasujace[0]
            if len(pasujace) > 1:
                raise ValidationError(f"„{wartosc}” pasuje do kilku pozycji — podaj ID")
        raise ValidationError(f"brak pozycji „{wartosc}” — podaj ID")
    raise ValidationError("oczekiwano ID albo nazwy")


def konwertuj(pole, wartosc):
    """Wartość z JSON-a → wartość pola modelu (``ValidationError``, gdy się
    nie da)."""
    if wartosc is None or wartosc == "":
        if isinstance(pole, models.ForeignKey) or pole.null:
            return None
        if isinstance(pole, (models.CharField, models.TextField)):
            return ""
        raise ValidationError("pole nie może być puste")
    if isinstance(pole, models.ForeignKey):
        return _znajdz_w_slowniku(pole, wartosc)
    if isinstance(pole, ArrayField):
        if not isinstance(wartosc, list):
            raise ValidationError("oczekiwano listy napisów")
        return [str(x) for x in wartosc]
    if isinstance(pole, models.BooleanField) and not isinstance(wartosc, bool):
        raise ValidationError("oczekiwano true/false")
    if isinstance(pole, models.DecimalField) and isinstance(wartosc, float):
        wartosc = str(wartosc)
    return pole.to_python(wartosc)


def ustaw_pola(obj, dane, bledy):
    """Ustaw ``obj`` wartości z ``dane`` (bez zapisu). Błędy dopisuje do
    ``bledy``; zwraca nazwy ustawionych pól (bez słów kluczowych)."""
    pola = pola_edytowalne(type(obj))
    ustawione = []
    for nazwa, wartosc in dane.items():
        if nazwa == SLOWA_KLUCZOWE:
            if not isinstance(wartosc, list):
                bledy.append(f"{SLOWA_KLUCZOWE}: oczekiwano listy napisów")
            continue
        pole = pola.get(nazwa)
        if pole is None:
            bledy.append(
                f"{nazwa}: nieznane albo niedostępne pole (lista pól: "
                "redakcja/pola/<typ>/)"
            )
            continue
        try:
            setattr(obj, pole.name, konwertuj(pole, wartosc))
        except ValidationError as e:
            bledy.append(f"{nazwa}: {'; '.join(e.messages)}")
            continue
        ustawione.append(nazwa)
    return ustawione


def uzupelnij_domyslne(obj):
    """Wartości domyślne nowego rekordu — jak w importerze publikacji."""
    if obj.status_korekty_id is None:
        obj.status_korekty = Status_Korekty.objects.first()


def _wartosc_do_json(pole, obj):
    if isinstance(pole, models.ForeignKey):
        powiazany = getattr(obj, pole.name)
        return (
            None if powiazany is None else {"id": powiazany.pk, "nazwa": str(powiazany)}
        )
    wartosc = getattr(obj, pole.name)
    if isinstance(wartosc, Decimal):
        return str(wartosc)
    if hasattr(wartosc, "isoformat"):
        return wartosc.isoformat()
    return wartosc


def migawka(obj):
    """Stan pól rekordu jako JSON (bez pustych wartości)."""
    wynik = {}
    for nazwa, pole in pola_edytowalne(type(obj)).items():
        wartosc = _wartosc_do_json(pole, obj)
        if wartosc in (None, "", [], False) and not isinstance(
            pole, models.BooleanField
        ):
            continue
        wynik[nazwa] = wartosc
    if obj.pk:
        slowa = sorted(obj.slowa_kluczowe.names())
        if slowa:
            wynik[SLOWA_KLUCZOWE] = slowa
    return wynik


def roznice(przed, po, model):
    """Lista zmian pól między dwiema migawkami."""
    etykiety = {n: str(p.verbose_name) for n, p in pola_edytowalne(model).items()}
    etykiety[SLOWA_KLUCZOWE] = "słowa kluczowe"
    wynik = []
    for nazwa in list(etykiety):
        bylo, bedzie = przed.get(nazwa), po.get(nazwa)
        if bylo != bedzie:
            wynik.append(
                {
                    "pole": nazwa,
                    "etykieta": etykiety[nazwa],
                    "bylo": bylo,
                    "bedzie": bedzie,
                }
            )
    return wynik
