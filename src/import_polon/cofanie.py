"""Cofanie zapisanego importu (dyscypliny, absencje, autorzy z POL-on).

Każdy import zapisujący do bazy rejestruje swoje zmiany w
:class:`import_polon.models.ZmianaZImportu` — stan pól „przed” i „po”
(:func:`zarejestruj`). Cofnięcie (:func:`cofnij`) przechodzi te zmiany od
ostatniej do pierwszej i dla każdej:

* sprawdza, czy rekord w BPP ma DOKŁADNIE stan „po” w polach, które zmienił
  import — jeśli ktoś je zmienił po imporcie (ręcznie, innym importem),
  zmiana jest **konfliktem** i zostaje pominięta (nic nie nadpisujemy),
* w przeciwnym razie przywraca stan „przed”: pola zmienione — poprzednie
  wartości, rekord utworzony — usuwa, rekord usunięty — odtwarza.

:func:`plan` robi to samo bez zapisu — dla ekranu potwierdzenia.

Dlaczego nie django-reversion: dyscypliny, absencje i zatrudnienia autorów
nie są wersjonowane (powody w :mod:`bpp.wersjonowanie`), a przywrócenie
wersji autora przywróciłoby cały rekord, łącznie z polami zmienionymi po
imporcie ręcznie.
"""

import json
from dataclasses import dataclass, field
from datetime import datetime, time

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from django.db.models.fields.files import FieldFile
from django.utils import timezone

from bpp.models import (
    Autor,
    Autor_Dyscyplina,
    przebuduj_prace_autora_po_udanej_transakcji,
)

from .models import ZmianaZImportu

#: Pola pomijane w migawkach: liczone przez bazę (trigger, denormalizacja)
#: albo znaczniki czasu — nie są danymi, które zmienia import, a ich zmiana
#: po imporcie nie jest „ręczną zmianą”.
POMIJANE = frozenset({"search", "ostatnio_zmieniony", "utworzono"})


#: Pola nie pokazywane na ekranie cofnięcia (autor jest w osobnej kolumnie).
NIE_POKAZUJ = frozenset({"autor_id"})


def _pola(model):
    return {
        f.attname: f
        for f in model._meta.concrete_fields
        if f.attname not in POMIJANE and not f.primary_key
    }


def _do_json(wartosc):
    if isinstance(wartosc, FieldFile):
        wartosc = wartosc.name or None
    return json.loads(json.dumps(wartosc, cls=DjangoJSONEncoder))


def migawka(obj, pola=None) -> dict:
    """Wartości pól rekordu w postaci JSON (bez klucza głównego). ``pola`` —
    tylko te (``attname``), np. gdy import zmienia wybrane pola autora, a
    ``save()`` mógłby przeliczyć inne."""
    nazwy = pola if pola is not None else _pola(type(obj))
    return {nazwa: _do_json(getattr(obj, nazwa)) for nazwa in nazwy}


def _wartosc(model, nazwa, wartosc):
    """Wartość z migawki jako obiekt Pythona — do porównań i zapisu."""
    pole = _pola(model)[nazwa]
    if wartosc is None:
        return None
    return pole.to_python(wartosc)


def zarejestruj(imp, obj, przed, po, *, opis, autor=None, pk=None):
    """Zapisz zmianę rekordu ``obj`` wykonaną przez import ``imp``.

    ``przed``/``po`` to :func:`migawka` (``None``: rekordu nie było / już nie
    ma). Przy zmianie zapamiętujemy tylko pola, które się zmieniły; brak
    różnic — nic nie zapisujemy. ``pk`` — gdy ``obj`` już usunięto (Django
    zeruje wtedy ``obj.pk``)."""
    if przed is not None and po is not None:
        model = type(obj)
        zmienione = [
            k
            for k in po
            if _wartosc(model, k, przed.get(k)) != _wartosc(model, k, po[k])
        ]
        if not zmienione:
            return None
        przed = {k: przed.get(k) for k in zmienione}
        po = {k: po[k] for k in zmienione}
        operacja = ZmianaZImportu.Operacja.ZMIENIONO
    elif przed is None:
        operacja = ZmianaZImportu.Operacja.UTWORZONO
    else:
        operacja = ZmianaZImportu.Operacja.USUNIETO
    return ZmianaZImportu.objects.create(
        import_typ=ContentType.objects.get_for_model(imp),
        import_id=imp.pk,
        obiekt_typ=ContentType.objects.get_for_model(obj),
        obiekt_id=pk if pk is not None else obj.pk,
        autor=autor,
        opis=opis[:255],
        operacja=operacja,
        przed=przed,
        po=po,
    )


# --- plan i wykonanie cofnięcia -------------------------------------------


@dataclass
class Pozycja:
    """Jedna zmiana importu i to, co z nią zrobi cofnięcie."""

    zmiana: ZmianaZImportu
    konflikt: str = ""
    #: ``[(pole, teraz, po cofnięciu)]`` — do pokazania na ekranie.
    pola: list = field(default_factory=list)

    @property
    def do_przywrocenia(self):
        return not self.konflikt


def _etykieta(model, nazwa):
    pole = _pola(model)[nazwa]
    return str(pole.verbose_name)


def _pokaz(model, nazwa, wartosc):
    """Wartość pola czytelna dla człowieka (FK → nazwa rekordu)."""
    if wartosc is None or wartosc == "":
        return "—"
    pole = _pola(model)[nazwa]
    wartosc = _wartosc(model, nazwa, wartosc)
    if pole.is_relation:
        cel = pole.related_model._base_manager.filter(pk=wartosc).first()
        return str(cel) if cel is not None else f"#{wartosc}"
    if pole.choices:
        return str(dict(pole.flatchoices).get(wartosc, wartosc))
    if isinstance(wartosc, datetime):
        wartosc = timezone.localtime(wartosc) if timezone.is_aware(wartosc) else wartosc
        if wartosc.time() == time(0, 0):
            return f"{wartosc:%Y-%m-%d}"
        return f"{wartosc:%Y-%m-%d %H:%M}"
    return str(wartosc)


class _Stan:
    """Bieżący stan rekordów BPP z uwzględnieniem cofnięć już „wykonanych”
    w planie — kilka zmian tego samego rekordu (np. ponowny przebieg
    zapisanego importu) sprawdzamy po kolei, jak przy prawdziwym cofaniu."""

    def __init__(self, blokuj=False):
        self.blokuj = blokuj
        self._stan = {}

    def pobierz(self, model, pk):
        klucz = (model, pk)
        if klucz not in self._stan:
            qs = model._default_manager.filter(pk=pk)
            if self.blokuj:
                qs = qs.select_for_update()
            obj = qs.first()
            self._stan[klucz] = migawka(obj) if obj is not None else None
        return self._stan[klucz]

    def ustaw(self, model, pk, wartosci):
        self._stan[(model, pk)] = wartosci


def _sprawdz_pola(model, teraz, oczekiwane):
    """Nazwy pól, w których ``teraz`` różni się od ``oczekiwane``."""
    return [
        k
        for k, v in oczekiwane.items()
        if _wartosc(model, k, teraz.get(k)) != _wartosc(model, k, v)
    ]


def _opis_konfliktu(model, teraz, rozne):
    return "zmieniono po imporcie: " + "; ".join(
        f"{_etykieta(model, k)} — teraz „{_pokaz(model, k, teraz.get(k))}”"
        for k in rozne
    )


def _ocen(zmiana, stan):
    model = zmiana.obiekt_typ.model_class()
    pk = zmiana.obiekt_id
    teraz = stan.pobierz(model, pk)
    Op = ZmianaZImportu.Operacja
    pozycja = Pozycja(zmiana)

    if zmiana.operacja == Op.USUNIETO:
        if teraz is not None:
            pozycja.konflikt = "rekord został odtworzony po imporcie"
            return pozycja
        obj = model(pk=pk, **_z_migawki(model, zmiana.przed))
        try:
            obj.validate_unique()
        except ValidationError:
            pozycja.konflikt = (
                "po imporcie dodano w BPP nowy wpis w tym miejscu — "
                "usuniętego nie odtwarzam"
            )
            return pozycja
        pozycja.pola = [
            (_etykieta(model, k), "—", _pokaz(model, k, v))
            for k, v in zmiana.przed.items()
            if v not in (None, "") and k not in NIE_POKAZUJ
        ]
        stan.ustaw(model, pk, dict(zmiana.przed))
        return pozycja

    if teraz is None:
        pozycja.konflikt = "rekord usunięto po imporcie"
        return pozycja
    rozne = _sprawdz_pola(model, teraz, zmiana.po)
    if rozne:
        pozycja.konflikt = _opis_konfliktu(model, teraz, rozne)
        return pozycja

    if zmiana.operacja == Op.UTWORZONO:
        pozycja.pola = [
            (_etykieta(model, k), _pokaz(model, k, v), "—")
            for k, v in zmiana.po.items()
            if v not in (None, "") and k not in NIE_POKAZUJ
        ]
        stan.ustaw(model, pk, None)
        return pozycja

    pozycja.pola = [
        (
            _etykieta(model, k),
            _pokaz(model, k, zmiana.po[k]),
            _pokaz(model, k, zmiana.przed.get(k)),
        )
        for k in zmiana.po
    ]
    stan.ustaw(model, pk, {**teraz, **zmiana.przed})
    return pozycja


def _z_migawki(model, wartosci):
    return {k: _wartosc(model, k, v) for k, v in wartosci.items()}


def zmiany_importu(imp):
    return (
        imp.zmiany_z_importu.filter(wynik_cofniecia="")
        .select_related("obiekt_typ", "autor")
        .order_by("-pk")
    )


def plan(imp) -> list[Pozycja]:
    """Co zrobi cofnięcie importu ``imp`` — bez zapisu, od ostatniej zmiany."""
    stan = _Stan()
    return [_ocen(z, stan) for z in zmiany_importu(imp)]


def _wykonaj(pozycja):
    zmiana = pozycja.zmiana
    model = zmiana.obiekt_typ.model_class()
    Op = ZmianaZImportu.Operacja
    if zmiana.operacja == Op.UTWORZONO:
        model._default_manager.filter(pk=zmiana.obiekt_id).delete()
    elif zmiana.operacja == Op.USUNIETO:
        model._default_manager.create(
            pk=zmiana.obiekt_id, **_z_migawki(model, zmiana.przed)
        )
    else:
        obj = model._default_manager.get(pk=zmiana.obiekt_id)
        for k, v in _z_migawki(model, zmiana.przed).items():
            setattr(obj, k, v)
        obj.save(update_fields=list(zmiana.przed))


def _po_cofnieciu(model, zmiana):
    """Przeliczenia zależne od zmienionego rekordu (jak przy imporcie)."""
    if model is Autor_Dyscyplina:
        dane = zmiana.przed or zmiana.po or {}
        autor_id = dane.get("autor_id") or (zmiana.autor_id)
        rok = dane.get("rok")
        if rok is None:
            rok = (
                Autor_Dyscyplina.objects.filter(pk=zmiana.obiekt_id)
                .values_list("rok", flat=True)
                .first()
            )
        if autor_id and rok:
            przebuduj_prace_autora_po_udanej_transakcji(autor_id=autor_id, rok=rok)


def cofnij(imp, user, opis_importu) -> list[Pozycja]:
    """Cofnij zmiany importu ``imp`` (konflikty pomija i oznacza).

    Wszystko w jednej transakcji, rekordy BPP czytane z blokadą. Każdy autor,
    którego dotyczyło cofnięcie, dostaje wpis w historii zmian."""
    from bpp.wersjonowanie import zmiana_rekordu

    teraz = timezone.now()
    with transaction.atomic():
        zmiany = list(zmiany_importu(imp).select_for_update(of=("self",)))
        stan = _Stan(blokuj=True)
        pozycje = [_ocen(z, stan) for z in zmiany]
        przywrocone_autorow = {}
        for pozycja in pozycje:
            zmiana = pozycja.zmiana
            if pozycja.do_przywrocenia:
                try:
                    with transaction.atomic():
                        _wykonaj(pozycja)
                except IntegrityError:
                    pozycja.konflikt = (
                        "baza odrzuciła przywrócenie (rekord powiązany "
                        "z danymi zmienionymi po imporcie)"
                    )
            zmiana.cofnieto = teraz
            zmiana.cofnal = user
            if pozycja.konflikt:
                zmiana.wynik_cofniecia = ZmianaZImportu.Wynik.KONFLIKT
                zmiana.uwagi_cofniecia = pozycja.konflikt
            else:
                zmiana.wynik_cofniecia = ZmianaZImportu.Wynik.PRZYWROCONO
                _po_cofnieciu(zmiana.obiekt_typ.model_class(), zmiana)
                if zmiana.autor_id:
                    przywrocone_autorow.setdefault(zmiana.autor_id, []).append(
                        zmiana.opis
                    )
            zmiana.save(
                update_fields=[
                    "cofnieto",
                    "cofnal",
                    "wynik_cofniecia",
                    "uwagi_cofniecia",
                ]
            )
        for autor in Autor.objects.filter(pk__in=przywrocone_autorow):
            komentarz = f"Cofnięcie importu ({opis_importu}): " + ", ".join(
                przywrocone_autorow[autor.pk]
            )
            with zmiana_rekordu(user, autor, komentarz[:2000]):
                pass
    return pozycje
