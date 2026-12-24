"""Zapis wybranych osób z podglądu importu dyscyplin z API POL-on.

Zapisujemy dokładnie to, co pokazał podgląd: wiersz przechodzi jeszcze raz tę
samą ścieżkę co w podglądzie (na danych POL-on zapamiętanych w wierszu) i gdy
wynik różni się od pokazanego — bo dane w BPP zmieniły się w międzyczasie —
osoba jest pomijana.
"""

from django.db import IntegrityError, transaction

from bpp.models import Autor
from bpp.wersjonowanie import jako_uzytkownik

from .core.import_polon import (
    _dane_wiersza,
    _klasyfikuj,
    _zmien_autora,
    autor_z_innej_uczelni,
)
from .models import ImportPlikuPolon, ZapisWybranychOsob


class _Pominieta(Exception):
    """Osoby nie zapisujemy; tekst wyjątku to powód dla użytkownika."""


ZMIENIONO_W_BPP = (
    "dane w BPP zmieniły się od przygotowania podglądu — przygotuj nowy podgląd"
)


def _zapisz_wiersz(wiersz, imp, zapis):
    # Blokady: nikt nie zmieni autora ani wpisu między porównaniem a zapisem.
    autor = (
        Autor.objects.select_for_update(of=("self",)).filter(pk=wiersz.autor_id).first()
    )
    if autor is None:
        # ``Autor.objects`` nie widzi kosza, a wiersz dalej wskazuje autora.
        raise _Pominieta("autora usunięto z BPP po przygotowaniu podglądu")
    list(autor.autor_dyscyplina_set.select_for_update().filter(rok=imp.rok))
    if autor_z_innej_uczelni(autor, imp.uczelnia):
        raise _Pominieta("autor jest teraz zatrudniony w innej uczelni")
    row = wiersz.dane_z_xls
    bledy, dane = _dane_wiersza(row, autor)
    if bledy:
        raise _Pominieta(". ".join(bledy))
    ops, _ = _zmien_autora(
        zapis, autor, row, wiersz.nr_wiersza, dane, nr_importu=imp.pk
    )
    _, zmiany, rodzaje = _klasyfikuj(ops)
    pokazane = (wiersz.rezultat, wiersz.zmiany, wiersz.rodzaje_zmian)
    if (", ".join(ops), zmiany, rodzaje) != pokazane:
        raise _Pominieta(ZMIENIONO_W_BPP)


def zapisz_wybrane(imp, user, pks):
    """Zapisz osoby z wierszy ``pks``. Zwraca ``(zapis, pominiete)``: partię
    (``None``, gdy nikogo nie zapisano) i wiersze pominięte z powodem."""
    with transaction.atomic(), jako_uzytkownik(user):
        # Blokada importu: drugi równoległy POST poczeka i zobaczy wiersze
        # już oznaczone jako zapisane.
        imp = ImportPlikuPolon.objects.select_for_update(of=("self",)).get(pk=imp.pk)
        if not imp.zapis_przez_zaznaczanie:
            return None, []
        # Blokada wierszy: ponowny przebieg podglądu, który je kasuje, poczeka.
        wiersze = [
            w
            for w in imp.get_details_set()
            .filter(pk__in=pks)
            .select_for_update(of=("self",))
            if w.mozna_zapisac
        ]
        zapis = ZapisWybranychOsob.objects.create(parent=imp)
        pominiete = []
        for wiersz in wiersze:
            try:
                # Savepoint: przy pominięciu wycofuje też wpisy historii
                # i zlecone przeliczenia prac tej osoby.
                with transaction.atomic():
                    _zapisz_wiersz(wiersz, imp, zapis)
            except _Pominieta as e:
                wiersz.powod_pominiecia = str(e)
            except IntegrityError:
                wiersz.powod_pominiecia = (
                    "baza odrzuciła zmianę (np. inny autor ma już ten ORCID)"
                )
            else:
                wiersz.powod_pominiecia = ""
                wiersz.zapis = zapis
                zapis.liczba_osob += 1
            if wiersz.powod_pominiecia:
                pominiete.append(wiersz)
            wiersz.save(update_fields=["zapis", "powod_pominiecia"])
        if zapis.liczba_osob:
            zapis.save(update_fields=["liczba_osob"])
        else:
            zapis.delete()
            zapis = None
        return zapis, pominiete
